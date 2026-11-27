"""Document tools: search, read and extract information from project documents."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProjectDocument
from app.tools.runner import tool

STOPWORDS = {"the", "and", "for", "all", "any", "with", "that", "this", "from", "our", "are", "which",
             "review", "find", "check", "identify", "prepare", "every", "project", "alpha"}


def _doc_ref(d: ProjectDocument) -> dict:
    return {"id": d.id, "title": d.title, "filename": d.filename, "doc_type": d.doc_type}


@tool("search_documents", "Search project files by keywords", "document")
def search_documents(db: Session, project_id: str, query: str, doc_type: str | None = None, limit: int = 5) -> dict:
    terms = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2 and t not in STOPWORDS]
    stmt = select(ProjectDocument).where(ProjectDocument.project_id == project_id)
    if doc_type:
        stmt = stmt.where(ProjectDocument.doc_type == doc_type)
    scored = []
    for d in db.scalars(stmt):
        hay = f"{d.title} {d.filename} {' '.join(d.tags or [])} {d.content_text}".lower()
        score = sum(hay.count(t) for t in terms)
        if score:
            idx = min((hay.find(t) for t in terms if t in hay), default=0)
            snippet = d.content_text[max(0, idx - 40): idx + 160]
            scored.append((score, {**_doc_ref(d), "score": score, "snippet": snippet}))
    scored.sort(key=lambda x: -x[0])
    results = [r for _, r in scored[:limit]]
    return {
        "results": results,
        "_summary": f"{len(results)} matching document(s) for '{query}'",
        "_message": f"Searched project documents for '{query}' - {len(results)} found",
    }


@tool("read_document", "Read the text of a project document", "document")
def read_document(db: Session, project_id: str, document_id: str) -> dict:
    d = db.get(ProjectDocument, document_id)
    if not d or d.project_id != project_id:
        raise ValueError(f"Document {document_id} not found in this project")
    return {**_doc_ref(d), "text": d.content_text,
            "_summary": f"Read {d.filename} ({len(d.content_text)} characters)",
            "_message": f"Read document '{d.title}'"}


# Patterns that pull measurable requirements out of specification text.
_SPEC_PATTERNS = {
    "busbar_a": (r"busbar\s+(\d{3,5})\s*a", int, "Main busbar rating (A)", "min"),
    "short_circuit_ka": (r"(\d{2,3})\s*ka", int, "Short-circuit withstand (kA)", "min"),
    "form": (r"form of separation\s+(\d[a-z])", str, "Form of separation", "min_form"),
    "ip": (r"\b(ip\d{2})\b", str, "Enclosure protection", "min_ip"),
    "iec_61439_type_tested": (r"(type-tested to iec 61439)", lambda _: True, "Type-tested to IEC 61439-2", "true"),
    "warranty_months": (r"warranty:?\s*(\d{1,2})\s*months", int, "Warranty (months)", "min"),
    "delivery_weeks": (r"no later than\s+(\d{1,2})\s*weeks", int, "Delivery after PO (weeks)", "max"),
    "budget": (r"budget:?\s*usd\s*([\d,]+)", lambda s: int(s.replace(",", "")), "Budget (USD)", "max"),
}


@tool("extract_spec_requirements", "Extract measurable requirements from a specification", "document")
def extract_spec_requirements(db: Session, project_id: str, document_id: str) -> dict:
    d = db.get(ProjectDocument, document_id)
    if not d or d.project_id != project_id:
        raise ValueError(f"Document {document_id} not found in this project")
    text = d.content_text.lower()
    reqs = []
    for key, (pattern, cast, label, rule) in _SPEC_PATTERNS.items():
        m = re.search(pattern, text)
        if m:
            reqs.append({"key": key, "label": label, "value": cast(m.group(1)), "rule": rule,
                         "quote": d.content_text[max(0, m.start() - 10): m.end() + 10].strip()})
    return {"document": _doc_ref(d), "requirements": reqs,
            "_summary": f"Extracted {len(reqs)} requirements from {d.filename}",
            "_message": f"Extracted {len(reqs)} measurable requirements from '{d.title}'"}
