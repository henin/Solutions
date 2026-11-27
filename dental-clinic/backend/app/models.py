"""SQLAlchemy models. Mirrors docs/schema.sql.

JSON columns map to JSONB on PostgreSQL (flexible medical history / derma forms)."""
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")
Money = Numeric(10, 2)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Consultant(Base):
    __tablename__ = "consultants"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    specialty: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(120))
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False)
    payout_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    gateway_account_id: Mapped[str | None] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str | None] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(120))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(10))
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(80))
    medical_history: Mapped[dict] = mapped_column(JSONType, default=dict)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")
    marketing_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    appointments: Mapped[list["Appointment"]] = relationship(back_populates="patient")


class Service(Base):
    __tablename__ = "services"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    category: Mapped[str] = mapped_column(String(40))  # dental|aesthetic|omfs|derma|imaging
    base_price: Mapped[Decimal] = mapped_column(Money, default=0)
    gst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    duration_min: Mapped[int] = mapped_column(Integer, default=30)
    recall_days: Mapped[int | None] = mapped_column(Integer)


class Appointment(Base):
    __tablename__ = "appointments"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    consultant_id: Mapped[int | None] = mapped_column(ForeignKey("consultants.id"))
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="booked")
    channel: Mapped[str] = mapped_column(String(20), default="web")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[Patient] = relationship(back_populates="appointments")
    consultant: Mapped[Consultant | None] = relationship()
    service: Mapped[Service | None] = relationship()
    payments: Mapped[list["Payment"]] = relationship(back_populates="appointment")


class TreatmentRecord(Base):
    __tablename__ = "treatment_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointments.id"))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"))
    tooth_numbers: Mapped[str | None] = mapped_column(String(60))  # FDI notation
    diagnosis: Mapped[str | None] = mapped_column(Text)
    procedure_notes: Mapped[str | None] = mapped_column(Text)
    prescription: Mapped[str | None] = mapped_column(Text)
    imaging_type: Mapped[str | None] = mapped_column(String(10))  # OPG|CBCT|CT|IOPA|PHOTO
    imaging_url: Mapped[str | None] = mapped_column(Text)
    extra: Mapped[dict] = mapped_column(JSONType, default=dict)
    amount: Mapped[Decimal] = mapped_column(Money, default=0)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CashDeposit(Base):
    __tablename__ = "cash_deposits"
    id: Mapped[int] = mapped_column(primary_key=True)
    deposit_date: Mapped[date] = mapped_column(Date)
    bank_name: Mapped[str] = mapped_column(String(80))
    slip_number: Mapped[str | None] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    deposited_by: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointments.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    gateway_order_id: Mapped[str | None] = mapped_column(String(64), index=True)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(64))
    cash_deposit_id: Mapped[int | None] = mapped_column(ForeignKey("cash_deposits.id"))
    received_by: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    appointment: Mapped[Appointment] = relationship(back_populates="payments")
    splits: Mapped[list["PaymentSplit"]] = relationship(back_populates="payment")


class PaymentSplit(Base):
    __tablename__ = "payment_splits"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"))
    consultant_id: Mapped[int] = mapped_column(ForeignKey("consultants.id"))
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(20), default="payable")  # payable|transferred|settled
    transfer_ref: Mapped[str | None] = mapped_column(String(64))

    payment: Mapped[Payment] = relationship(back_populates="splits")


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    appointment_id: Mapped[int | None] = mapped_column(ForeignKey("appointments.id"))
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    publish_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[Patient] = relationship()


class Festival(Base):
    __tablename__ = "festivals"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    date: Mapped[date] = mapped_column(Date)
    message: Mapped[str] = mapped_column(Text)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    kind: Mapped[str] = mapped_column(String(30))
    channel: Mapped[str] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(Text)
    dedupe_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="sent")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
