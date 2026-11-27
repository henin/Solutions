from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Appointment, Consultant, Patient, Service
from ..schemas import AppointmentIn, AppointmentOut, AppointmentStatusIn
from ..services.notifications import notify
from ..services.scheduler import TZ, _fmt
from ..config import settings

router = APIRouter(prefix="/api/appointments", tags=["appointments"])

ACTIVE = ("booked", "confirmed", "checked_in")


def book(db: Session, patient: Patient, start_at: datetime, service_id: int | None,
         consultant_id: int | None, channel: str, notes: str | None,
         duration_min: int | None = None) -> Appointment:
    service = db.get(Service, service_id) if service_id else None
    if service_id and not service:
        raise HTTPException(404, "Service not found")
    if consultant_id and not db.get(Consultant, consultant_id):
        raise HTTPException(404, "Consultant not found")
    if start_at.tzinfo is None:
        start_at = start_at.replace(tzinfo=TZ)
    end_at = start_at + timedelta(minutes=duration_min or (service.duration_min if service else 30))
    if consultant_id:
        clash = db.scalar(select(Appointment.id).where(
            Appointment.consultant_id == consultant_id, Appointment.status.in_(ACTIVE),
            Appointment.start_at < end_at, Appointment.end_at > start_at))
        if clash:
            raise HTTPException(409, "Consultant already booked for this slot")
    appt = Appointment(patient_id=patient.id, consultant_id=consultant_id, service_id=service_id,
                       start_at=start_at, end_at=end_at, channel=channel, notes=notes)
    db.add(appt)
    db.commit()
    notify(db, patient, "confirmation",
           f"Hi {patient.first_name}, your appointment at {settings.clinic_name} is booked for "
           f"{_fmt(start_at)}. See you soon!", f"appt:{appt.id}:confirm")
    return appt


@router.post("", response_model=AppointmentOut, status_code=201)
def create_appointment(body: AppointmentIn, db: Session = Depends(get_db)):
    patient = db.get(Patient, body.patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")
    return book(db, patient, body.start_at, body.service_id, body.consultant_id, body.channel,
                body.notes, body.duration_min)


@router.get("", response_model=list[AppointmentOut])
def list_appointments(day: date | None = None, consultant_id: int | None = None,
                      db: Session = Depends(get_db)):
    """Day sheet for front desk / doctor (defaults to today, clinic timezone)."""
    day = day or datetime.now(TZ).date()
    start = datetime.combine(day, time.min, TZ)
    stmt = select(Appointment).where(Appointment.start_at >= start,
                                     Appointment.start_at < start + timedelta(days=1))
    if consultant_id:
        stmt = stmt.where(Appointment.consultant_id == consultant_id)
    return db.scalars(stmt.order_by(Appointment.start_at)).all()


@router.patch("/{appointment_id}/status", response_model=AppointmentOut)
def set_status(appointment_id: int, body: AppointmentStatusIn, db: Session = Depends(get_db)):
    appt = db.get(Appointment, appointment_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    appt.status = body.status
    db.commit()
    if body.status == "completed":
        notify(db, appt.patient, "feedback",
               f"Thank you for visiting {settings.clinic_name}, {appt.patient.first_name}! "
               f"How was your experience? Rate us 1-5 by replying to this message.",
               f"appt:{appt.id}:feedback")
    return appt
