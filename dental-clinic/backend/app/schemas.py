"""Pydantic request/response schemas."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PaymentMode = Literal["cash", "upi", "card", "netbanking", "wallet", "insurance", "emi"]
AppointmentStatus = Literal["booked", "confirmed", "checked_in", "completed", "cancelled", "no_show"]
ImagingType = Literal["OPG", "CBCT", "CT", "IOPA", "PHOTO"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Patients ---------------------------------------------------------------
class PatientIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str | None = None
    phone: str = Field(pattern=r"^\+?[0-9\- ]{10,15}$")
    email: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    address: str | None = None
    city: str | None = None
    medical_history: dict = Field(default_factory=dict)
    preferred_language: str = "en"
    marketing_consent: bool = False
    source: str | None = None


class PatientOut(ORM, PatientIn):
    id: int
    created_at: datetime


# --- Consultants / services -------------------------------------------------
class ConsultantIn(BaseModel):
    name: str
    specialty: str
    phone: str | None = None
    email: str | None = None
    is_owner: bool = False
    payout_percent: Decimal = Field(default=Decimal(0), ge=0, le=100)
    gateway_account_id: str | None = None


class ConsultantOut(ORM, ConsultantIn):
    id: int


class ServiceIn(BaseModel):
    name: str
    slug: str
    category: Literal["dental", "aesthetic", "omfs", "derma", "imaging"]
    base_price: Decimal = Decimal(0)
    gst_percent: Decimal = Decimal(0)
    duration_min: int = 30
    recall_days: int | None = None


class ServiceOut(ORM, ServiceIn):
    id: int


# --- Appointments -----------------------------------------------------------
class AppointmentIn(BaseModel):
    patient_id: int
    consultant_id: int | None = None
    service_id: int | None = None
    start_at: datetime
    duration_min: int | None = None
    channel: Literal["web", "phone", "whatsapp", "walk_in"] = "phone"
    notes: str | None = None


class PublicBookingIn(BaseModel):
    """Used by the website booking form — creates/finds patient by phone."""
    first_name: str
    last_name: str | None = None
    phone: str = Field(pattern=r"^\+?[0-9\- ]{10,15}$")
    email: str | None = None
    service_id: int | None = None
    start_at: datetime
    notes: str | None = None
    marketing_consent: bool = False


class AppointmentStatusIn(BaseModel):
    status: AppointmentStatus


class AppointmentOut(ORM):
    id: int
    patient_id: int
    consultant_id: int | None
    service_id: int | None
    start_at: datetime
    end_at: datetime
    status: str
    channel: str
    notes: str | None


# --- Treatments -------------------------------------------------------------
class TreatmentIn(BaseModel):
    appointment_id: int
    service_id: int | None = None
    tooth_numbers: str | None = None
    diagnosis: str | None = None
    procedure_notes: str | None = None
    prescription: str | None = None
    imaging_type: ImagingType | None = None
    imaging_url: str | None = None
    extra: dict = Field(default_factory=dict)
    amount: Decimal = Decimal(0)
    follow_up_on: date | None = None


class TreatmentOut(ORM, TreatmentIn):
    id: int
    patient_id: int
    created_at: datetime


# --- Payments ---------------------------------------------------------------
class PaymentIn(BaseModel):
    amount: Decimal = Field(gt=0)
    mode: PaymentMode
    received_by: str | None = None


class SplitOut(ORM):
    id: int
    consultant_id: int
    amount: Decimal
    status: str
    transfer_ref: str | None


class PaymentOut(ORM):
    id: int
    appointment_id: int
    amount: Decimal
    mode: str
    status: str
    gateway_order_id: str | None
    gateway_payment_id: str | None
    cash_deposit_id: int | None
    splits: list[SplitOut] = []


class PaymentSummary(BaseModel):
    appointment_id: int
    billed: Decimal
    paid: Decimal
    balance: Decimal
    payments: list[PaymentOut]


class GatewayConfirmIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class CashDepositIn(BaseModel):
    deposit_date: date
    bank_name: str
    slip_number: str | None = None
    deposited_by: str | None = None
    payment_ids: list[int] = Field(min_length=1)


class CashDepositOut(ORM):
    id: int
    deposit_date: date
    bank_name: str
    slip_number: str | None
    amount: Decimal
    deposited_by: str | None


# --- Feedback ---------------------------------------------------------------
class FeedbackIn(BaseModel):
    patient_id: int
    appointment_id: int | None = None
    rating: int = Field(ge=1, le=5)
    comment: str | None = None
    publish_consent: bool = False


class FeedbackOut(ORM, FeedbackIn):
    id: int
    approved: bool
    created_at: datetime


class FeedbackResult(BaseModel):
    feedback: FeedbackOut
    google_review_url: str | None


class Testimonial(BaseModel):
    name: str
    rating: int
    comment: str


class FestivalIn(BaseModel):
    name: str
    date: date
    message: str


class FestivalOut(ORM, FestivalIn):
    id: int
