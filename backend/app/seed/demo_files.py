"""Turn PROJECT ALPHA's demo documents into REAL files (PDF / XLSX / DOCX / CSV).

The searchable text is then produced by the same `extract()` used for uploads,
so the demo genuinely exercises the PDF, Word and Excel readers.
"""
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.models import ProjectDocument, ScheduleActivity, Submittal, Vendor
from app.services.documents import UPLOAD_DIR, extract

DEMO_DIR = UPLOAD_DIR / "demo"
BANNER = "DEMO DATA - PROJECT ALPHA (sample document, not a real project)"


def _pdf(path: Path, title: str, body: str) -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()  # A4-ish default (595 x 842 pt)
    page.insert_text((50, 40), BANNER, fontsize=7, color=(0.5, 0.5, 0.5))
    page.insert_textbox(pymupdf.Rect(50, 60, 545, 110), title, fontsize=15, fontname="helv")
    # paragraphs separated by blank lines; each paragraph wraps inside the box
    page.insert_textbox(pymupdf.Rect(50, 115, 545, 800), body.replace(". ", ".\n"), fontsize=10.5, fontname="helv",
                        lineheight=1.4)
    doc.save(path)
    doc.close()


def _xlsx(path: Path, sheet: str, header: list[str], rows: list[list]) -> None:
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append([BANNER])
    ws.append(header)
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="F59E0B")
    for r in rows:
        ws.append(r)
    for col in ws.columns:  # rough auto-width
        ws.column_dimensions[col[1].column_letter].width = min(48, max(10, *(len(str(c.value or "")) for c in col[1:])))
    wb.save(path)


def _docx(path: Path, title: str, paragraphs: list[str], table: list[list[str]]) -> None:
    import docx

    d = docx.Document()
    d.add_paragraph(BANNER).runs[0].italic = True
    d.add_heading(title, level=1)
    for p in paragraphs:
        d.add_paragraph(p)
    t = d.add_table(rows=0, cols=len(table[0]))
    t.style = "Table Grid"
    for row in table:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = v
    d.save(path)


def _store(db: Session, doc: ProjectDocument, path: Path) -> None:
    text, meta = extract(path)  # same reader as user uploads
    doc.file_path = path.relative_to(DATA_DIR).as_posix()
    doc.content_text, doc.meta, doc.size_bytes, doc.source = text, meta, path.stat().st_size, "demo"


def materialize_demo_files(db: Session, project_id: str) -> int:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    made = 0
    docs = {d.id: d for d in db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == project_id))}

    # PDFs: their existing description text becomes the PDF body
    for d in docs.values():
        if d.file_format == "pdf":
            path = DEMO_DIR / d.filename
            _pdf(path, d.title, d.content_text)
            _store(db, d, path)
            made += 1

    # Submittal tracker (xlsx) - generated from the live submittal rows
    vendors = {v.id: v.name for v in db.scalars(select(Vendor).where(Vendor.project_id == project_id))}
    subs = db.scalars(select(Submittal).where(Submittal.project_id == project_id).order_by(Submittal.number)).all()
    tracker = docs["doc_submittal_tracker"]
    path = DEMO_DIR / tracker.filename
    _xlsx(path, "Submittals", ["No.", "Title", "Spec", "Vendor", "Status", "Required by", "Submitted", "File on record"],
          [[s.number, s.title, s.spec_section, vendors.get(s.vendor_id, ""), s.status.replace("_", " "),
            s.required_by.isoformat(), s.submitted_on.isoformat() if s.submitted_on else "",
            "yes" if s.document_id else "no"] for s in subs])
    _store(db, tracker, path)

    # Master schedule (xlsx)
    acts = db.scalars(select(ScheduleActivity).where(ScheduleActivity.project_id == project_id)
                      .order_by(ScheduleActivity.start_date)).all()
    sched = docs["doc_schedule"]
    path = DEMO_DIR / sched.filename
    _xlsx(path, "Programme", ["Activity", "Name", "Start", "Finish", "Predecessors", "Critical", "Float (d)", "% done"],
          [[a.activity_code, a.name, a.start_date.isoformat(), a.finish_date.isoformat(), ", ".join(a.predecessors),
            "yes" if a.is_critical else "no", a.total_float_days, a.percent_complete] for a in acts])
    _store(db, sched, path)
    made += 2

    # Extra documents in the other formats
    minutes = ProjectDocument(
        id="doc_minutes_14", project_id=project_id, filename="Site_Meeting_Minutes_14.docx",
        title="Site meeting minutes No. 14", doc_type="report", file_format="docx", tags=["meeting"], is_demo=True)
    db.add(minutes)
    path = DEMO_DIR / minutes.filename
    _docx(path, "Site meeting No. 14 - Project Alpha", [
        "Attendees: project manager, site manager, MEP coordinator, Voltline, ClearAir.",
        "1. LV switchgear: award decision still pending. Voltline and Meridian offers under technical review. "
        "Switchgear must be on site 14 weeks after the purchase order.",
        "2. AHUs: ClearAir reported a fan motor shortage. Revised delivery to be confirmed in writing.",
        "3. Busway: Voltline confirmed copper allocation delay at the mill.",
        "4. Fire pumps: Sentinel to provide test certificates (SUB-008).",
    ], [["Action", "Owner", "Due"],
        ["Confirm AHU delivery date in writing", "ClearAir", "this week"],
        ["Issue switchgear recommendation", "Project manager", "next meeting"],
        ["Submit fire pump test certificates", "Sentinel", "next week"]])
    _store(db, minutes, path)

    contacts = ProjectDocument(
        id="doc_vendor_contacts", project_id=project_id, filename="Alpha_Vendor_Contacts.csv",
        title="Vendor contact list", doc_type="other", file_format="csv", tags=["vendors"], is_demo=True)
    db.add(contacts)
    path = DEMO_DIR / contacts.filename
    rows = db.scalars(select(Vendor).where(Vendor.project_id == project_id)).all()
    path.write_text("Vendor,Trade,Contact,Email,Phone\n" + "\n".join(
        f'"{v.name}","{v.trade}","{v.contact_name}",{v.contact_email},{v.phone}' for v in rows), encoding="utf-8")
    _store(db, contacts, path)
    made += 2

    db.commit()
    return made
