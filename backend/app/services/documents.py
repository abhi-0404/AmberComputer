"""Document storage and text extraction.

One public function per job:
    save_upload(...)  -> stores a file safely on disk
    extract(path)     -> (text, meta) for PDF / DOCX / XLSX / CSV / TXT

Each format has its own small reader behind `extract` (the *adapter* pattern):
callers never need to know how a PDF differs from a spreadsheet.
"""
import csv
import io
import logging
import re
import uuid
from pathlib import Path

from app.config import DATA_DIR

UPLOAD_DIR = DATA_DIR / "uploads"
# pypdf logs a warning for every broken file it sees; we already turn those into
# a friendly DocumentError, so keep the server log clean.
logging.getLogger("pypdf").setLevel(logging.ERROR)
ALLOWED = {"pdf", "docx", "xlsx", "csv", "txt"}
MAX_BYTES = 20 * 1024 * 1024  # 20 MB
MAX_TEXT = 400_000  # characters kept for search (very large files are truncated, and we say so)


class DocumentError(ValueError):
    """A file we refuse or cannot read - the message is shown to the user."""


def file_format(filename: str) -> str:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED:
        raise DocumentError(f"'.{ext or '?'}' files are not supported. Use PDF, DOCX, XLSX, CSV or TXT.")
    return ext


def safe_name(filename: str) -> str:
    """Strip folders and odd characters, so a name like '../../secret' can't escape the upload folder."""
    name = Path(filename).name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .") or "file"
    return name[:120]


def save_upload(project_id: str, filename: str, data: bytes) -> Path:
    if len(data) > MAX_BYTES:
        raise DocumentError(f"File is too large ({len(data) / 1e6:.1f} MB). The limit is {MAX_BYTES // 2**20} MB.")
    if not data:
        raise DocumentError("The file is empty.")
    folder = UPLOAD_DIR / re.sub(r"[^A-Za-z0-9_]", "_", project_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex[:8]}_{safe_name(filename)}"
    path.write_bytes(data)
    return path


# ---------------------------------------------------------------- readers
def _pdf(path: Path) -> tuple[str, dict]:
    # pypdf is pure Python - no DLL for Windows Smart App Control to block.
    from pypdf import PdfReader

    try:
        # Read from BYTES, not the path: no file handle is left open if reading
        # fails (on Windows an open handle stops us deleting the bad file).
        reader = PdfReader(io.BytesIO(path.read_bytes()))
        if reader.is_encrypted:
            try:
                unlocked = reader.decrypt("")  # some PDFs are "encrypted" with an empty password
            except Exception:  # noqa: BLE001 - e.g. an encryption type we can't open
                unlocked = 0
            if not unlocked:
                raise DocumentError("This PDF is password-protected. Remove the password and upload it again.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except DocumentError:
        raise
    except Exception as e:  # noqa: BLE001 - corrupt PDFs; never echo internal paths to the user
        raise DocumentError("Could not read this PDF - the file may be damaged or not really a PDF.") from e
    text = "\n\n".join(f"[Page {i}]\n{t.strip()}" for i, t in enumerate(pages, 1) if t.strip())
    meta = {"pages": len(pages)}
    if pages and not text:
        meta["warning"] = "No text found - this may be a scanned image. OCR is not supported yet."
    return text, meta


def _docx(path: Path) -> tuple[str, dict]:
    import docx

    try:
        d = docx.Document(str(path))
    except Exception as e:  # noqa: BLE001
        raise DocumentError("Could not read this Word document - the file may be damaged or not a .docx.") from e
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:  # tables are common in construction docs - keep them
        for row in t.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts), {"paragraphs": len(d.paragraphs), "tables": len(d.tables)}


def _xlsx(path: Path) -> tuple[str, dict]:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)  # data_only: formula RESULTS
    except Exception as e:  # noqa: BLE001
        raise DocumentError("Could not read this Excel workbook - the file may be damaged or not a .xlsx.") from e
    parts, sheets = [], {}
    for ws in wb.worksheets:
        rows = 0
        parts.append(f"[Sheet {ws.title}]")
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                parts.append(" | ".join("" if v is None else str(v) for v in row))
                rows += 1
        sheets[ws.title] = rows
    wb.close()
    return "\n".join(parts), {"sheets": sheets}


def _csv(path: Path) -> tuple[str, dict]:
    raw = path.read_bytes()
    text = _decode(raw)
    rows = list(csv.reader(io.StringIO(text)))
    return "\n".join(" | ".join(r) for r in rows), {"rows": len(rows)}


def _txt(path: Path) -> tuple[str, dict]:
    text = _decode(path.read_bytes())
    return text, {"lines": text.count("\n") + 1}


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):  # latin-1 always succeeds
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


READERS = {"pdf": _pdf, "docx": _docx, "xlsx": _xlsx, "csv": _csv, "txt": _txt}


def extract(path: Path) -> tuple[str, dict]:
    fmt = file_format(path.name)
    text, meta = READERS[fmt](path)
    text = re.sub(r"[ \t]+\n", "\n", text).strip()
    if len(text) > MAX_TEXT:
        meta["truncated"] = True
        text = text[:MAX_TEXT]
    meta["characters"] = len(text)
    return text, meta


def guess_doc_type(filename: str, text: str) -> str:
    n = f"{filename} {text[:400]}".lower()
    for key, words in (("specification", ("spec", "section ")), ("quotation", ("quote", "quotation", "offer")),
                       ("schedule", ("schedule", "programme")), ("tracker", ("tracker", "register", "log")),
                       ("submittal", ("submittal", "shop drawing", "product data")),
                       ("drawing", ("drawing", "dwg")), ("report", ("report", "minutes"))):
        if any(w in n for w in words):
            return key
    return "other"
