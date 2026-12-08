"""Citations: every claim about a document points at a PAGE and a QUOTE, and the
quote is checked against the real text.

Why: "the evidence exists" (the file is in the database) is a much weaker claim
than "this sentence on page 3 says it". A judge clicking a citation expects to
land on the exact words. So:

  EvidenceRef      the one shape for evidence. Document evidence without page and
                   quote is REJECTED when it is built (T3-01).
  pages(text)      splits extracted text into {page number: page text}, using the
                   "[Page N]" markers our PDF reader writes. Other formats = page 1.
  locate(...)      finds which page a quote is on.
  grounded(...)    True only if the quote really is on the cited page.

Matching ignores case and runs of whitespace, because PDF text extraction breaks
lines in different places than the author typed them.
"""
import re
from typing import Any

from pydantic import BaseModel, ValidationError, model_validator

PAGE_MARK = re.compile(r"^\[Page (\d+)\]\s*$", re.M)
MIN_QUOTE = 4  # characters; shorter "quotes" (e.g. "A") prove nothing


class EvidenceRef(BaseModel):
    """One piece of evidence. `type` is a record kind (document, email, submittal, ...)."""

    type: str
    id: str
    label: str
    source: str = ""
    page: int | None = None  # documents: 1-based page number
    row: str | None = None  # spreadsheets: row or cell, e.g. "Submittals!5"
    quote: str | None = None  # the exact words relied on
    grounded: bool | None = None  # set by the grounding check

    @model_validator(mode="after")
    def _document_needs_page_and_quote(self) -> "EvidenceRef":
        if self.type == "document":
            if self.page is None or self.page < 1:
                raise ValueError("document evidence must give the page it relies on")
            if not self.quote or len(self.quote.strip()) < MIN_QUOTE:
                raise ValueError("document evidence must quote the words it relies on")
        return self

    def as_dict(self) -> dict:
        return self.model_dump(exclude_none=True)


def evidence(type_: str, id_: str, label: str, source: str = "", **extra: Any) -> dict:
    """Build and validate one evidence reference (raises ValueError if it is incomplete)."""
    try:
        return EvidenceRef(type=type_, id=id_, label=label, source=source, **extra).as_dict()
    except ValidationError as e:
        raise ValueError(e.errors()[0]["msg"].removeprefix("Value error, ")) from None


# ---------------------------------------------------------------- text helpers
def normalise(text: str) -> str:
    """Lower case, one space between words, unified dashes and quotes."""
    text = text.replace("–", "-").replace("—", "-").replace("’", "'").replace(" ", " ")
    return re.sub(r"\s+", " ", text).strip().lower()


def pages(text: str) -> dict[int, str]:
    """{1: 'text of page 1', 2: ...}. Text without page markers is one page."""
    marks = list(PAGE_MARK.finditer(text or ""))
    if not marks:
        return {1: text or ""}
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out[int(m.group(1))] = text[m.end():end].strip()
    return out


def locate(text: str, quote: str) -> int | None:
    """The first page that contains the quote, or None."""
    q = normalise(quote)
    if len(q) < MIN_QUOTE:
        return None
    for number, body in pages(text).items():
        if q in normalise(body):
            return number
    return None


def grounded(text: str, page: int | None, quote: str | None) -> bool:
    """Is the quote really on that page? (The core of the citation check.)"""
    if not quote or page is None:
        return False
    q = normalise(quote)
    body = pages(text).get(int(page))
    return len(q) >= MIN_QUOTE and body is not None and q in normalise(body)


def doc_evidence(doc: Any, quote: str, label: str | None = None, page: int | None = None) -> dict | None:
    """Evidence for a passage of a document (a model row or a dict with id/title/filename/text).
    The page is found automatically when not given. Returns None if the quote is not in the document,
    so a caller can never cite words that are not there."""
    get = (lambda k: doc.get(k)) if isinstance(doc, dict) else (lambda k: getattr(doc, k, None))
    text = get("content_text") or get("text") or ""
    quote = re.sub(r"\s+", " ", quote).strip()
    page = page if page is not None and grounded(text, page, quote) else locate(text, quote)
    if page is None:
        return None
    return evidence("document", get("id"), label or get("title") or get("filename"), get("filename") or "",
                    page=page, quote=quote, grounded=True)


def cite_document(db: Any, doc_id: str, label: str | None = None, passage: str | None = None,
                  source: str | None = None) -> dict | None:
    """Evidence for a document by id. Cites `passage` (e.g. the search snippet the agent saw) if it is
    really in the document, else the document's opening line - never words that are not there."""
    from app.models import ProjectDocument  # local import: keeps this module free of DB imports

    d = db.get(ProjectDocument, doc_id)
    if d is None:
        return None
    for candidate in (passage, first_lines(d.content_text)):
        if candidate:
            e = doc_evidence(d, _trim_passage(candidate), label=label or d.title)
            if e:
                if source:
                    e["source"] = source
                return e
    return None


def _trim_passage(text: str) -> str:
    """A search snippet may start or end mid-word; keep whole words only, and at most ~200 characters."""
    text = re.sub(r"\s+", " ", text).strip()
    words = text.split(" ")
    if len(words) > 3:
        words = words[1:-1]  # drop possibly cut first/last words
    return " ".join(words)[:200].rsplit(" ", 1)[0] if len(" ".join(words)) > 200 else " ".join(words)


def first_lines(text: str, n: int = 1, min_len: int = 12) -> str:
    """A short real passage from the start of a document - for citing a whole file."""
    lines = [ln.strip() for ln in (text or "").splitlines() if len(ln.strip()) >= min_len and not PAGE_MARK.match(ln)]
    return " ".join(lines[:n])[:200]
