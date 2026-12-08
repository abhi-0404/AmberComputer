"""Phase 6 demo data: the delegate approver and each vendor's (SYNTHETIC) delivery track record.

The history is generated with a fixed seed so every demo shows the same numbers, and every row is
marked is_synthetic=True: it illustrates the forecasting method, it is not real supplier data.
`ensure_world_data` also adds them to an older demo database that was seeded before Phase 6.
"""
import random
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import calendar_today
from app.models import Project, User, Vendor, VendorDeliveryHistory

DELEGATE = {"id": "usr_deputy", "name": "Sam Patel", "email": "deputy@demo.ambercomputer.local",
            "role": "Deputy Project Manager"}

# vendor -> (typical slip days, spread, chance of a big slip). Northbeam is reliable, Voltline is not.
PROFILES = {"ven_northbeam": (1, 2, 0.0), "ven_sentinel": (2, 3, 0.05), "ven_clearair": (4, 4, 0.1),
            "ven_voltline": (8, 6, 0.25), "ven_meridian": (3, 5, 0.1)}
ITEMS = ("Batch", "Panel set", "Equipment lot", "Spares", "Main unit", "Accessories", "Second lot", "Final lot")


def _history(project_id: str, vendor_id: str) -> list[VendorDeliveryHistory]:
    typical, spread, big = PROFILES.get(vendor_id, (3, 5, 0.1))
    r = random.Random(f"history|{vendor_id}")
    today = calendar_today()
    rows = []
    for i, item in enumerate(ITEMS):
        slip = round(r.gauss(typical, spread)) + (r.randint(10, 30) if r.random() < big else 0)
        promised = today - timedelta(days=400 - 45 * i)
        rows.append(VendorDeliveryHistory(project_id=project_id, vendor_id=vendor_id, item=f"{item} (past order)",
                                          promised_date=promised, delivered_date=promised + timedelta(days=slip),
                                          slip_days=slip, is_synthetic=True))
    return rows


def ensure_world_data(db: Session) -> None:
    if db.get(User, DELEGATE["id"]) is None:
        db.add(User(**DELEGATE))
    for project in db.scalars(select(Project)):
        if db.scalar(select(VendorDeliveryHistory).where(VendorDeliveryHistory.project_id == project.id)):
            continue
        for v in db.scalars(select(Vendor).where(Vendor.project_id == project.id)):
            db.add_all(_history(project.id, v.id))
    db.commit()
