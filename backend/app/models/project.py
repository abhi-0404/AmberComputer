"""Construction project data: projects, documents, vendors and the records
Amber works with (submittals, purchase orders, deliveries, schedule, quotes, emails).

`is_demo=True` marks sample data so the UI can label it clearly.
"""
from datetime import date, datetime

from sqlalchemy import JSON, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import new_id, utcnow


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("prj"))
    name: Mapped[str]
    code: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="active")  # planning|active|on_hold|completed
    start_date: Mapped[date | None]
    target_completion_date: Mapped[date | None]
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    documents: Mapped[list["ProjectDocument"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    vendors: Mapped[list["Vendor"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    submittals: Mapped[list["Submittal"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    purchase_orders: Mapped[list["PurchaseOrder"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    deliveries: Mapped[list["DeliveryRecord"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    schedule: Mapped[list["ScheduleActivity"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    quotations: Mapped[list["Quotation"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    emails: Mapped[list["EmailMessage"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class ProjectDocument(Base):
    __tablename__ = "project_documents"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("doc"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    filename: Mapped[str]
    title: Mapped[str]
    doc_type: Mapped[str] = mapped_column(default="other")  # specification|submittal|quotation|schedule|tracker|drawing|report|other
    file_format: Mapped[str] = mapped_column(default="txt")  # pdf|docx|xlsx|csv|txt
    file_path: Mapped[str | None]  # where the uploaded file is stored on disk
    size_bytes: Mapped[int] = mapped_column(default=0)
    content_text: Mapped[str] = mapped_column(Text, default="")  # extracted text for search
    tags: Mapped[list] = mapped_column(JSON, default=list)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # pages, sheets, rows, extraction warnings
    source: Mapped[str] = mapped_column(default="upload")  # upload | demo | job_attachment
    is_demo: Mapped[bool] = mapped_column(default=False)
    uploaded_at: Mapped[datetime] = mapped_column(default=utcnow)

    project: Mapped[Project] = relationship(back_populates="documents")


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("ven"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    trade: Mapped[str]
    contact_name: Mapped[str] = mapped_column(default="")
    contact_email: Mapped[str] = mapped_column(default="")
    phone: Mapped[str] = mapped_column(default="")
    is_demo: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="vendors")


class Submittal(Base):
    __tablename__ = "submittals"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("sub"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"))
    number: Mapped[str]  # e.g. SUB-004
    title: Mapped[str]
    spec_section: Mapped[str] = mapped_column(default="")
    # not_submitted | submitted | under_review | approved | revise_resubmit
    status: Mapped[str] = mapped_column(default="not_submitted")
    required_by: Mapped[date]
    submitted_on: Mapped[date | None]
    committed_date: Mapped[date | None]  # date the vendor promised (recorded after approval)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("project_documents.id"))
    notes: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="submittals")
    vendor: Mapped[Vendor | None] = relationship()


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("po"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"))
    po_number: Mapped[str]
    description: Mapped[str]
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(default="USD")
    status: Mapped[str] = mapped_column(default="issued")  # issued|acknowledged|in_production|shipped|delivered
    issued_on: Mapped[date]
    is_demo: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="purchase_orders")
    vendor: Mapped[Vendor] = relationship()


class DeliveryRecord(Base):
    __tablename__ = "delivery_records"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("dlv"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    purchase_order_id: Mapped[str] = mapped_column(ForeignKey("purchase_orders.id"))
    item: Mapped[str]
    planned_date: Mapped[date]
    revised_date: Mapped[date | None]
    actual_date: Mapped[date | None]
    status: Mapped[str] = mapped_column(default="on_track")  # on_track|delayed|delivered
    notes: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="deliveries")
    purchase_order: Mapped[PurchaseOrder] = relationship()


class ScheduleActivity(Base):
    __tablename__ = "schedule_activities"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("act"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    activity_code: Mapped[str]  # e.g. A1040
    name: Mapped[str]
    start_date: Mapped[date]
    finish_date: Mapped[date]
    predecessors: Mapped[list] = mapped_column(JSON, default=list)  # list of activity_codes
    depends_on_delivery_id: Mapped[str | None] = mapped_column(ForeignKey("delivery_records.id"))
    is_critical: Mapped[bool] = mapped_column(default=False)
    total_float_days: Mapped[int] = mapped_column(default=0)
    percent_complete: Mapped[int] = mapped_column(default=0)
    is_demo: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="schedule")


class Quotation(Base):
    __tablename__ = "quotations"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("quo"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"))
    package: Mapped[str]  # e.g. "Main LV Switchgear"
    reference: Mapped[str]
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(default="USD")
    lead_time_weeks: Mapped[int]
    valid_until: Mapped[date]
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # technical data offered
    document_id: Mapped[str | None] = mapped_column(ForeignKey("project_documents.id"))
    is_demo: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="quotations")
    vendor: Mapped[Vendor] = relationship()


class EmailMessage(Base):
    """Mock mailbox. `is_simulated=True` means no real email server was used."""

    __tablename__ = "email_messages"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("eml"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"))
    thread_id: Mapped[str]
    direction: Mapped[str]  # inbound|outbound
    from_addr: Mapped[str]
    to_addr: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime]
    is_simulated: Mapped[bool] = mapped_column(default=True)
    is_demo: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="emails")
    vendor: Mapped[Vendor | None] = relationship()


class VendorDeliveryHistory(Base):
    """Phase 6: how a vendor delivered on past orders (promised vs delivered). Feeds the P50/P80 forecast.
    The demo rows are SYNTHETIC (generated with a fixed seed) and are labelled so everywhere."""

    __tablename__ = "vendor_delivery_history"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("vdh"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), index=True)
    item: Mapped[str]
    promised_date: Mapped[date]
    delivered_date: Mapped[date]
    slip_days: Mapped[int]
    is_synthetic: Mapped[bool] = mapped_column(default=True)
