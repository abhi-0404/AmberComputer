"""PROJECT ALPHA - demonstration data.

Every record here has is_demo=True (used e.g. to protect demo documents from deletion).
Dates are relative to the day the database is first created, so "overdue"
items are always overdue and "upcoming" items are always in the future.
"""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import calendar_today
from app.models import (
    DeliveryRecord, EmailMessage, Project, ProjectDocument, PurchaseOrder,
    Quotation, ScheduleActivity, Submittal, User, Vendor,
)

DEMO = {"is_demo": True}


def _d(today: date, offset: int) -> date:
    return today + timedelta(days=offset)


def _dt(today: date, offset: int, hour: int = 9) -> datetime:
    return datetime.combine(_d(today, offset), time(hour, 0), tzinfo=timezone.utc)


def seed_demo_data(db: Session) -> bool:
    """Insert Project Alpha if it does not exist yet. Returns True if seeded."""
    if db.scalar(select(Project).where(Project.code == "ALPHA")):
        return False

    today = calendar_today()

    db.add(User(id="usr_demo", name="Alex Morgan", email="pm@demo.ambercomputer.local", role="Project Manager"))

    project = Project(
        id="prj_alpha",
        name="Project Alpha",
        code="ALPHA",
        description=(
            "Demo project: 3-storey Tier III data centre shell & core with a 2.4 MW "
            "electrical plant, chilled-water cooling and full fire protection."
        ),
        location="Pune, India (demo)",
        status="active",
        start_date=_d(today, -120),
        target_completion_date=_d(today, 240),
        **DEMO,
    )
    db.add(project)
    db.flush()

    # ---- Vendors (5) ---------------------------------------------------
    v = {
        "voltline": Vendor(id="ven_voltline", project_id=project.id, name="Voltline Electrical Systems",
                           trade="Electrical / LV Switchgear", contact_name="Arjun Mehta",
                           contact_email="arjun.mehta@voltline.demo", phone="+91 20 5550 1101", **DEMO),
        "meridian": Vendor(id="ven_meridian", project_id=project.id, name="Meridian Power Systems",
                           trade="Electrical / Switchgear & Generators", contact_name="Sara Kapoor",
                           contact_email="sara.kapoor@meridianpower.demo", phone="+91 20 5550 2202", **DEMO),
        "northbeam": Vendor(id="ven_northbeam", project_id=project.id, name="Northbeam Structural Steel",
                            trade="Structural Steel", contact_name="Daniel Fernandes",
                            contact_email="d.fernandes@northbeam.demo", phone="+91 20 5550 3303", **DEMO),
        "clearair": Vendor(id="ven_clearair", project_id=project.id, name="ClearAir Mechanical",
                           trade="HVAC / Chilled Water", contact_name="Meera Iyer",
                           contact_email="meera.iyer@clearair.demo", phone="+91 20 5550 4404", **DEMO),
        "sentinel": Vendor(id="ven_sentinel", project_id=project.id, name="Sentinel Fire Protection",
                           trade="Fire Protection", contact_name="Rahul Desai",
                           contact_email="rahul.desai@sentinelfire.demo", phone="+91 20 5550 5505", **DEMO),
    }
    db.add_all(v.values())
    db.flush()  # write vendors now so later rows can point at them

    # ---- Documents -----------------------------------------------------
    docs = {
        "spec_swgr": ProjectDocument(
            id="doc_spec_262300", project_id=project.id, filename="Spec_26-23-00_LV_Switchgear.pdf",
            title="Specification 26 23 00 - Low-Voltage Switchgear", doc_type="specification", file_format="pdf",
            content_text=(
                "SECTION 26 23 00 LOW-VOLTAGE SWITCHGEAR. PART 2 PRODUCTS. 2.1 Ratings: 415 V, 3-phase, 50 Hz. "
                "Main busbar 4000 A minimum. Short-circuit withstand 65 kA for 1 s. Form of separation 4b. "
                "Enclosure IP54 minimum. Type-tested to IEC 61439-2. Incomers: ACB with ground-fault protection. "
                "Metering: class 0.5S multifunction meters on all incomers."
                "\f"
                "PART 3 COMMERCIAL. Warranty: 24 months minimum. "
                "Delivery: required on site no later than 14 weeks after purchase order. Budget: USD 420,000."
            ), tags=["electrical", "switchgear"], size_bytes=184_220, **DEMO),
        "quote_voltline": ProjectDocument(
            id="doc_quote_voltline", project_id=project.id, filename="Voltline_Quote_VQ-2291.pdf",
            title="Voltline quotation VQ-2291 - LV Switchgear", doc_type="quotation", file_format="pdf",
            content_text=(
                # the compliant bid states every rating the spec asks for - incl. 3-phase (AmberBench found it missing)
                "Quotation VQ-2291. Main LV switchgear 415 V, 3-phase, 50 Hz, busbar 4000 A, 65 kA/1 s, Form 4b, IP54, "
                "IEC 61439-2 type tested. Metering class 0.5S on all incomers. Price USD 398,500. "
                "Lead time 12 weeks after approval of general arrangement drawings. "
                "Warranty 24 months. Valid 45 days."
            ), tags=["quotation", "switchgear"], size_bytes=96_410, **DEMO),
        "quote_meridian": ProjectDocument(
            id="doc_quote_meridian", project_id=project.id, filename="Meridian_Offer_MPS-7781.pdf",
            title="Meridian offer MPS-7781 - LV Switchgear", doc_type="quotation", file_format="pdf",
            content_text=(
                "Offer MPS-7781. LV switchgear 415 V, busbar 3200 A, 50 kA/1 s, Form 3b, IP42. "
                "Price USD 352,000. Lead time 10 weeks. Warranty 12 months. Type-test certificate: to follow."
            ), tags=["quotation", "switchgear"], size_bytes=71_880, **DEMO),
        "tracker": ProjectDocument(
            id="doc_submittal_tracker", project_id=project.id, filename="Alpha_Submittal_Tracker.xlsx",
            title="Submittal Tracker", doc_type="tracker", file_format="xlsx",
            content_text="Submittal register for Project Alpha (10 submittals). Live data is held in the Submittals table.",
            tags=["submittals"], size_bytes=48_300, **DEMO),
        "schedule": ProjectDocument(
            id="doc_schedule", project_id=project.id, filename="Alpha_Master_Schedule_Rev4.xlsx",
            title="Master Construction Schedule - Rev 4", doc_type="schedule", file_format="xlsx",
            content_text="Master schedule Rev 4 with 12 activities, predecessors and critical path flags.",
            tags=["schedule"], size_bytes=63_910, **DEMO),
        "steel_sd": ProjectDocument(
            id="doc_steel_shop", project_id=project.id, filename="Northbeam_Shop_Drawings_L2.pdf",
            title="Structural steel shop drawings - Level 2", doc_type="submittal", file_format="pdf",
            content_text="Shop drawings for level 2 steel framing, connection details, grade E350.",
            tags=["steel", "submittal"], size_bytes=2_410_000, **DEMO),
        "ahu_data": ProjectDocument(
            id="doc_ahu_data", project_id=project.id, filename="ClearAir_AHU_Product_Data.pdf",
            title="AHU product data sheets", doc_type="submittal", file_format="pdf",
            content_text="Air handling unit product data: 25,000 CFM, EC fans, MERV 13 filtration.",
            tags=["hvac", "submittal"], size_bytes=1_120_000, **DEMO),
        "fire_calc": ProjectDocument(
            id="doc_fire_hydraulic", project_id=project.id, filename="Sentinel_Hydraulic_Calcs.pdf",
            title="Sprinkler hydraulic calculations", doc_type="submittal", file_format="pdf",
            content_text="Hydraulic calculations for wet-pipe sprinkler zones 1-6 per NFPA 13.",
            tags=["fire", "submittal"], size_bytes=640_000, **DEMO),
        # Two specs from OTHER trades: the same reader must handle them (no switchgear-only rules).
        "spec_chiller": ProjectDocument(
            id="doc_spec_236426", project_id=project.id, filename="Spec_23-64-26_Centrifugal_Chillers.pdf",
            title="Specification 23 64 26 - Water-Cooled Centrifugal Chillers", doc_type="specification",
            file_format="pdf",
            content_text=(
                "SECTION 23 64 26 WATER-COOLED CENTRIFUGAL CHILLERS. PART 1 GENERAL. 1.1 Scope: two water-cooled "
                "centrifugal chillers for the central plant. 1.2 Submittals: product data, certified ratings and "
                "sound data. 1.3 Warranty: 5 years parts and labour on the compressor, minimum."
                "\f"
                "PART 2 PRODUCTS. 2.1 Capacity: each chiller shall deliver not less than 1,200 kW of cooling at "
                "design conditions. 2.2 Full-load efficiency: COP not less than 6.1. 2.3 Electrical supply: "
                "400 V, 3-phase, 50 Hz. 2.4 Sound pressure level shall not exceed 85 dBA at 1 m. "
                "2.5 Performance rated in accordance with AHRI 550/590."
                "\f"
                "PART 3 EXECUTION. 3.1 Delivery to site within 20 weeks of order. "
                "3.2 Evaporator water pressure drop: maximum 60 kPa. 3.3 Budget: USD 610,000 per chiller."
            ), tags=["hvac", "chiller"], size_bytes=212_400, **DEMO),
        "tx_datasheet": ProjectDocument(
            id="doc_tx_datasheet", project_id=project.id, filename="TX-01_Transformer_Datasheet.pdf",
            title="Transformer TX-01 datasheet - 2500 kVA cast resin", doc_type="specification", file_format="pdf",
            content_text=(
                "TRANSFORMER DATASHEET TX-01. Cast-resin dry-type distribution transformer. "
                "Rated power: 2500 kVA. Primary voltage: 11 kV. Secondary voltage: 415 V. Frequency: 50 Hz. "
                "Vector group: Dyn11. Impedance: 6 %."
                "\f"
                "Losses and noise. No-load losses: not more than 4.3 kW. Load losses at 120 °C: not more than 21 kW. "
                "Sound level: maximum 70 dBA. Enclosure IP31 minimum. Tested to IEC 60076-11. "
                "Delivery within 16 weeks of order. Warranty: 36 months minimum."
            ), tags=["electrical", "transformer"], size_bytes=98_700, **DEMO),
    }
    db.add_all(docs.values())
    db.flush()

    # ---- Submittals (10) - several overdue, two missing documents -------
    subs = [
        # number, title, spec, vendor, status, required_by offset, submitted offset, doc, notes
        ("SUB-001", "Structural steel shop drawings - Level 2", "05 12 00", "northbeam", "approved", -40, -45, "steel_sd", ""),
        ("SUB-002", "Steel connection design calculations", "05 12 00", "northbeam", "not_submitted", -12, None, None,
         "Required before Level 3 erection."),
        ("SUB-003", "AHU product data", "23 73 00", "clearair", "under_review", -5, -8, "ahu_data", ""),
        ("SUB-004", "Chiller selection & performance curves", "23 64 00", "clearair", "not_submitted", -15, None, None,
         "Needed to release chilled-water pipework."),
        ("SUB-005", "LV switchgear general arrangement drawings", "26 23 00", "voltline", "not_submitted", -9, None, None,
         "Depends on switchgear supplier selection."),
        ("SUB-006", "Busway layout & ratings", "26 25 00", "voltline", "submitted", -2, -3, None,
         "Submitted by email - PDF attachment not yet filed in the document register."),
        ("SUB-007", "Sprinkler hydraulic calculations", "21 13 00", "sentinel", "approved", -20, -24, "fire_calc", ""),
        ("SUB-008", "Fire pump test certificates", "21 30 00", "sentinel", "not_submitted", -3, None, None, ""),
        ("SUB-009", "Generator set product data", "26 32 00", "meridian", "revise_resubmit", -8, -18, None,
         "Returned: missing emissions certificate. Resubmission outstanding."),
        ("SUB-010", "Cable tray & containment samples", "26 05 36", "voltline", "not_submitted", 10, None, None, ""),
    ]
    for num, title, spec, ven, status, req, subm, doc, notes in subs:
        db.add(Submittal(
            project_id=project.id, vendor_id=v[ven].id, number=num, title=title, spec_section=spec,
            status=status, required_by=_d(today, req), submitted_on=_d(today, subm) if subm is not None else None,
            document_id=docs[doc].id if doc else None, notes=notes, **DEMO,
        ))

    # ---- Purchase orders (5) & deliveries --------------------------------
    pos = {
        "steel": PurchaseOrder(id="po_1001", project_id=project.id, vendor_id=v["northbeam"].id, po_number="PO-1001",
                               description="Structural steel - Levels 2 & 3", amount=612_000, status="in_production",
                               issued_on=_d(today, -95), **DEMO),
        "ahu": PurchaseOrder(id="po_1002", project_id=project.id, vendor_id=v["clearair"].id, po_number="PO-1002",
                             description="Air handling units (6 nos.)", amount=284_500, status="in_production",
                             issued_on=_d(today, -80), **DEMO),
        "pumps": PurchaseOrder(id="po_1003", project_id=project.id, vendor_id=v["sentinel"].id, po_number="PO-1003",
                               description="Fire pump set (electric + diesel + jockey)", amount=96_200, status="shipped",
                               issued_on=_d(today, -70), **DEMO),
        "busway": PurchaseOrder(id="po_1004", project_id=project.id, vendor_id=v["voltline"].id, po_number="PO-1004",
                                description="LV busway & cabling", amount=178_900, status="in_production",
                                issued_on=_d(today, -60), **DEMO),
        "genset": PurchaseOrder(id="po_1005", project_id=project.id, vendor_id=v["meridian"].id, po_number="PO-1005",
                                description="2 x 1250 kVA diesel generator sets", amount=455_000, status="acknowledged",
                                issued_on=_d(today, -50), **DEMO),
    }
    db.add_all(pos.values())
    db.flush()

    dl = {
        "steel_l2": DeliveryRecord(id="dlv_steel_l2", project_id=project.id, purchase_order_id=pos["steel"].id,
                                   item="Steel batch 1 - Level 2", planned_date=_d(today, -30),
                                   actual_date=_d(today, -28), status="delivered", **DEMO),
        "steel_l3": DeliveryRecord(id="dlv_steel_l3", project_id=project.id, purchase_order_id=pos["steel"].id,
                                   item="Steel batch 2 - Level 3", planned_date=_d(today, 6), status="on_track", **DEMO),
        "ahu": DeliveryRecord(id="dlv_ahu", project_id=project.id, purchase_order_id=pos["ahu"].id,
                              item="AHU-01 to AHU-06", planned_date=_d(today, 4), revised_date=_d(today, 22),
                              status="delayed", notes="Vendor reports fan motor shortage at factory.", **DEMO),
        "pumps": DeliveryRecord(id="dlv_pumps", project_id=project.id, purchase_order_id=pos["pumps"].id,
                                item="Fire pump set", planned_date=_d(today, 3), status="on_track", **DEMO),
        "busway": DeliveryRecord(id="dlv_busway", project_id=project.id, purchase_order_id=pos["busway"].id,
                                 item="LV busway sections", planned_date=_d(today, 9), revised_date=_d(today, 19),
                                 status="delayed", notes="Copper allocation delayed by mill.", **DEMO),
        "genset": DeliveryRecord(id="dlv_genset", project_id=project.id, purchase_order_id=pos["genset"].id,
                                 item="Generator sets", planned_date=_d(today, 45), status="on_track", **DEMO),
    }
    db.add_all(dl.values())
    db.flush()  # deliveries must exist before schedule activities reference them

    # ---- Schedule (12 activities) ---------------------------------------
    acts = [
        # code, name, start, finish, preds, delivery, critical, float, pct
        ("A1000", "Foundations & ground slab", -110, -60, [], None, True, 0, 100),
        ("A1010", "Steel erection - Level 2", -26, 2, ["A1000"], "steel_l2", True, 0, 85),
        ("A1020", "Steel erection - Level 3", 8, 30, ["A1010"], "steel_l3", True, 0, 0),
        ("A1030", "Roof deck & waterproofing", 31, 50, ["A1020"], None, True, 0, 0),
        # Dates are internally consistent: float = days an activity can slip
        # before it delays its successor.
        ("A1040", "AHU installation", 6, 20, ["A1010"], "ahu", False, 12, 0),
        ("A1050", "Chilled-water pipework", 21, 50, ["A1040"], None, False, 12, 0),
        ("A1060", "Busway installation", 11, 25, ["A1010"], "busway", False, 4, 0),
        ("A1070", "LV distribution boards & cabling", 26, 58, ["A1060"], None, False, 4, 0),
        ("A1080", "Fire pump room fit-out", 5, 18, ["A1010"], "pumps", False, 62, 0),
        ("A1090", "Generator installation", 51, 62, ["A1030"], "genset", True, 0, 0),
        ("A1100", "Energisation & testing", 63, 80, ["A1070", "A1090", "A1050"], None, True, 0, 0),
        ("A1110", "Integrated systems commissioning", 81, 115, ["A1100", "A1080"], None, True, 0, 0),
    ]
    for code, name, s, f, preds, dlv, crit, flt, pct in acts:
        db.add(ScheduleActivity(
            project_id=project.id, activity_code=code, name=name, start_date=_d(today, s), finish_date=_d(today, f),
            predecessors=preds, depends_on_delivery_id=dl[dlv].id if dlv else None, is_critical=crit,
            total_float_days=flt, percent_complete=pct, **DEMO,
        ))

    # ---- Switchgear quotations (2) ----------------------------------------
    db.add_all([
        Quotation(project_id=project.id, vendor_id=v["voltline"].id, package="Main LV Switchgear", reference="VQ-2291",
                  amount=398_500, lead_time_weeks=12, valid_until=_d(today, 30), document_id=docs["quote_voltline"].id,
                  details={"busbar_a": 4000, "short_circuit_ka": 65, "form": "4b", "ip": "IP54",
                           "iec_61439_type_tested": True, "warranty_months": 24}, **DEMO),
        Quotation(project_id=project.id, vendor_id=v["meridian"].id, package="Main LV Switchgear", reference="MPS-7781",
                  amount=352_000, lead_time_weeks=10, valid_until=_d(today, 21), document_id=docs["quote_meridian"].id,
                  details={"busbar_a": 3200, "short_circuit_ka": 50, "form": "3b", "ip": "IP42",
                           "iec_61439_type_tested": None, "warranty_months": 12}, **DEMO),
    ])

    # ---- Mock mailbox ------------------------------------------------------
    pm = "pm@demo.ambercomputer.local"
    emails = [
        ("thr_ahu", "clearair", "inbound", v["clearair"].contact_email, pm, "RE: PO-1002 AHU delivery update",
         "Hi Alex, due to a fan motor shortage at our factory the AHUs will now ship about 18 days later than planned. "
         "We will confirm a firm date next week. Regards, Meera", -2),
        ("thr_busway", "voltline", "inbound", v["voltline"].contact_email, pm, "PO-1004 busway - revised dispatch",
         "Our copper allocation from the mill has slipped. Revised dispatch is approximately 10 days later. "
         "Busway layout submittal was sent on the same thread. - Arjun", -3),
        ("thr_sub002", "northbeam", "outbound", pm, v["northbeam"].contact_email, "SUB-002 connection calcs - reminder",
         "Hi Daniel, please send the steel connection design calculations (SUB-002). Thanks, Alex", -6),
        ("thr_gen", "meridian", "inbound", v["meridian"].contact_email, pm, "Generator submittal - emissions cert",
         "We are waiting on the emissions certificate from the engine OEM. Expect it within two weeks. - Sara", -5),
        ("thr_swgr", "voltline", "inbound", v["voltline"].contact_email, pm, "Quotation VQ-2291 LV switchgear",
         "Please find attached our quotation VQ-2291 for the main LV switchgear. Lead time 12 weeks.", -14),
        ("thr_swgr2", "meridian", "inbound", v["meridian"].contact_email, pm, "Offer MPS-7781 switchgear",
         "Attached is our offer MPS-7781. Type-test certificate will follow separately.", -12),
    ]
    for thread, ven, direction, frm, to, subj, body, days in emails:
        db.add(EmailMessage(project_id=project.id, vendor_id=v[ven].id, thread_id=thread, direction=direction,
                            from_addr=frm, to_addr=to, subject=subj, body=body, sent_at=_dt(today, days),
                            is_simulated=True, **DEMO))

    db.commit()

    # Turn the demo documents into real files read by the real parsers.
    from app.seed.demo_files import materialize_demo_files
    materialize_demo_files(db, project.id)
    from app.seed.history import ensure_world_data  # Phase 6: delegate approver + synthetic delivery history
    ensure_world_data(db)
    return True
