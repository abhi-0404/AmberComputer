"""Procurement & project-record tools: vendors, quotations, purchase orders, deliveries."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DeliveryRecord, PurchaseOrder, Quotation, Vendor
from app.tools.runner import tool


@tool("get_vendors", "Retrieve vendor records and contacts", "project")
def get_vendors(db: Session, project_id: str, vendor_ids: list[str] | None = None) -> dict:
    stmt = select(Vendor).where(Vendor.project_id == project_id)
    if vendor_ids:
        stmt = stmt.where(Vendor.id.in_(vendor_ids))
    vendors = [{"id": v.id, "name": v.name, "trade": v.trade, "contact_name": v.contact_name,
                "contact_email": v.contact_email, "phone": v.phone} for v in db.scalars(stmt)]
    return {"vendors": vendors, "_summary": f"{len(vendors)} vendor record(s)",
            "_message": f"Looked up {len(vendors)} vendor record(s)"}


@tool("list_quotations", "List supplier quotations for a package", "project")
def list_quotations(db: Session, project_id: str, package_keyword: str | None = None) -> dict:
    stmt = select(Quotation).where(Quotation.project_id == project_id)
    if package_keyword:
        stmt = stmt.where(Quotation.package.ilike(f"%{package_keyword}%"))
    quotes = [{"id": q.id, "vendor_id": q.vendor_id, "vendor": q.vendor.name, "package": q.package,
               "reference": q.reference, "amount": q.amount, "currency": q.currency,
               "lead_time_weeks": q.lead_time_weeks, "valid_until": q.valid_until.isoformat(),
               "details": q.details, "document_id": q.document_id} for q in db.scalars(stmt)]
    return {"quotations": quotes, "_summary": f"{len(quotes)} quotation(s)",
            "_message": f"Retrieved {len(quotes)} supplier quotation(s)"
                        + (f" for '{package_keyword}'" if package_keyword else "")}


@tool("read_purchase_orders", "Read purchase orders", "project")
def read_purchase_orders(db: Session, project_id: str) -> dict:
    pos = [{"id": p.id, "po_number": p.po_number, "description": p.description, "vendor_id": p.vendor_id,
            "vendor": p.vendor.name, "amount": p.amount, "status": p.status, "issued_on": p.issued_on.isoformat()}
           for p in db.scalars(select(PurchaseOrder).where(PurchaseOrder.project_id == project_id))]
    return {"purchase_orders": pos, "_summary": f"{len(pos)} purchase orders",
            "_message": f"Read {len(pos)} purchase orders"}


@tool("read_delivery_records", "Read delivery records and compare planned vs revised dates", "project")
def read_delivery_records(db: Session, project_id: str) -> dict:
    rows = []
    for d in db.scalars(select(DeliveryRecord).where(DeliveryRecord.project_id == project_id)):
        slip = (d.revised_date - d.planned_date).days if d.revised_date else 0
        rows.append({"id": d.id, "item": d.item, "po_number": d.purchase_order.po_number,
                     "vendor_id": d.purchase_order.vendor_id, "vendor": d.purchase_order.vendor.name,
                     "planned_date": d.planned_date.isoformat(),
                     "revised_date": d.revised_date.isoformat() if d.revised_date else None,
                     "actual_date": d.actual_date.isoformat() if d.actual_date else None,
                     "status": d.status, "slip_days": slip, "notes": d.notes})
    delayed = sum(1 for r in rows if r["slip_days"] > 0 and r["status"] != "delivered")
    return {"deliveries": rows, "_summary": f"{len(rows)} deliveries, {delayed} delayed",
            "_message": f"Read {len(rows)} delivery records ({delayed} delayed)"}
