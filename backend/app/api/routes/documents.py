"""Document browser: list, upload, preview, download, delete - plus where each document was used."""
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.database import get_db
from app.models import Job, JobStep, Project, ProjectDocument
from app.services.documents import DocumentError, extract, file_format, guess_doc_type, save_upload
from app.services.journal import log_activity

router = APIRouter(tags=["documents"])
DOC_TYPES = {"specification", "submittal", "quotation", "schedule", "tracker", "drawing", "report", "other",
             "job_attachment"}
MEDIA = {"pdf": "application/pdf", "csv": "text/csv", "txt": "text/plain",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def _view(d: ProjectDocument, preview: bool = False) -> dict:
    out = {"id": d.id, "project_id": d.project_id, "title": d.title, "filename": d.filename, "doc_type": d.doc_type,
           "file_format": d.file_format, "size_bytes": d.size_bytes, "tags": d.tags, "meta": d.meta or {},
           "source": d.source, "is_demo": d.is_demo, "uploaded_at": d.uploaded_at, "has_file": bool(d.file_path)}
    if preview:
        out["text"] = d.content_text[:20_000]
        out["text_truncated"] = len(d.content_text) > 20_000
    return out


def _resolve(d: ProjectDocument) -> Path | None:
    """Turn the stored relative path into a real path - and refuse anything outside data/."""
    if not d.file_path:
        return None
    path = (DATA_DIR / d.file_path).resolve()
    if DATA_DIR.resolve() not in path.parents or not path.exists():
        return None
    return path


def create_document(db: Session, project: Project, filename: str, data: bytes, *, title: str | None = None,
                    doc_type: str | None = None, source: str = "upload") -> ProjectDocument:
    fmt = file_format(filename)
    path = save_upload(project.id, filename, data)
    try:
        text, meta = extract(path)
    except DocumentError:
        try:
            path.unlink(missing_ok=True)  # don't leave unreadable files lying around
        except OSError:  # cleanup must never turn a clear error into a crash
            pass
        raise
    doc = ProjectDocument(project_id=project.id, filename=path.name.split("_", 1)[1], title=title or Path(filename).stem,
                          doc_type=doc_type or guess_doc_type(filename, text), file_format=fmt,
                          file_path=path.relative_to(DATA_DIR).as_posix(), size_bytes=len(data), content_text=text,
                          meta=meta, source=source, is_demo=False)
    db.add(doc)
    db.flush()
    log_activity(db, job_id=None, action_id=doc.id, action=f"Document uploaded and read: {doc.filename}",
                 category="read", tool_name="read_document",
                 output_summary=f"{fmt.upper()}, {meta.get('characters', 0)} characters extracted"
                                + (f" - {meta['warning']}" if meta.get("warning") else ""))
    return doc


@router.get("/projects/{project_id}/documents")
def list_documents(project_id: str, q: str | None = None, doc_type: str | None = None,
                   file_format_: str | None = Query(None, alias="file_format"),
                   db: Session = Depends(get_db)) -> list[dict]:
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")
    stmt = select(ProjectDocument).where(ProjectDocument.project_id == project_id)
    if doc_type:
        stmt = stmt.where(ProjectDocument.doc_type == doc_type)
    if file_format_:
        stmt = stmt.where(ProjectDocument.file_format == file_format_)
    docs = db.scalars(stmt.order_by(ProjectDocument.uploaded_at.desc())).all()
    if q:
        terms = q.lower().split()
        docs = [d for d in docs if all(t in f"{d.title} {d.filename} {d.content_text}".lower() for t in terms)]
    return [_view(d) for d in docs]


@router.post("/projects/{project_id}/documents", status_code=201)
async def upload_document(project_id: str, file: UploadFile = File(...), title: str | None = Form(None),
                          doc_type: str | None = Form(None), purpose: str = Form("library"),
                          db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    if doc_type and doc_type not in DOC_TYPES:
        raise HTTPException(422, f"Unknown document type '{doc_type}'")
    data = await file.read()
    try:
        doc = create_document(db, project, file.filename or "upload", data, title=title, doc_type=doc_type,
                              source="job_attachment" if purpose == "job_attachment" else "upload")
    except DocumentError as e:
        raise HTTPException(422, str(e)) from e
    db.commit()
    return _view(doc, preview=True)


@router.get("/documents/{doc_id}")
def get_document(doc_id: str, db: Session = Depends(get_db)) -> dict:
    d = db.get(ProjectDocument, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    # Source references: which job steps cited this document as evidence?
    refs = []
    for step in db.scalars(select(JobStep).join(Job).where(Job.project_id == d.project_id)):
        if any(e.get("type") == "document" and e.get("id") == d.id for e in (step.evidence or [])):
            job = db.get(Job, step.job_id)
            refs.append({"job_id": job.id, "job_title": job.title, "step_title": step.title,
                         "at": step.completed_at or step.started_at})
    attached = [{"job_id": j.id, "job_title": j.title} for j in db.scalars(select(Job).where(Job.project_id == d.project_id))
                if d.id in (j.attachment_ids or [])]
    return {**_view(d, preview=True), "used_in": refs, "attached_to": attached}


@router.get("/documents/{doc_id}/file")
def download_document(doc_id: str, db: Session = Depends(get_db)):
    d = db.get(ProjectDocument, doc_id)
    path = _resolve(d) if d else None
    if not path:
        raise HTTPException(404, "No file is stored for this document")
    # PDFs and text open in the browser; Word/Excel download
    inline = d.file_format in ("pdf", "txt", "csv")
    return FileResponse(path, media_type=MEDIA[d.file_format], filename=d.filename,
                        content_disposition_type="inline" if inline else "attachment")


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, db: Session = Depends(get_db)) -> dict:
    d = db.get(ProjectDocument, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    if d.is_demo:
        raise HTTPException(409, "Demo documents can't be deleted (use Settings → Reset demo data instead)")
    from app.models import Submittal  # local import: only needed here
    if db.scalar(select(Submittal).where(Submittal.document_id == d.id)):
        raise HTTPException(409, "This document is linked to a submittal and can't be deleted")
    path = _resolve(d)
    name = d.filename
    db.delete(d)
    log_activity(db, job_id=None, action=f"Document deleted: {name}", category="system")
    db.commit()
    if path:
        path.unlink(missing_ok=True)
    return {"deleted": doc_id}
