"""Public website endpoints: services, testimonials, online booking."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Feedback, Patient, Service
from ..schemas import AppointmentOut, PublicBookingIn, ServiceOut, Testimonial
from .appointments import book

router = APIRouter(prefix="/api/public", tags=["public website"])


@router.get("/services", response_model=list[ServiceOut])
def services(category: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Service)
    if category:
        stmt = stmt.where(Service.category == category)
    return db.scalars(stmt.order_by(Service.category, Service.name)).all()


@router.get("/testimonials", response_model=list[Testimonial])
def testimonials(db: Session = Depends(get_db)):
    rows = db.scalars(select(Feedback).where(Feedback.approved.is_(True), Feedback.publish_consent.is_(True))
                      .order_by(Feedback.created_at.desc()).limit(20)).all()
    return [Testimonial(name=f"{r.patient.first_name} {(r.patient.last_name or '')[:1]}".strip(),
                        rating=r.rating, comment=r.comment or "") for r in rows]


@router.post("/book", response_model=AppointmentOut, status_code=201)
def public_booking(body: PublicBookingIn, db: Session = Depends(get_db)):
    patient = db.scalar(select(Patient).where(Patient.phone == body.phone))
    if not patient:
        patient = Patient(first_name=body.first_name, last_name=body.last_name, phone=body.phone,
                          email=body.email, marketing_consent=body.marketing_consent, source="website")
        db.add(patient)
        db.commit()
    return book(db, patient, body.start_at, body.service_id, None, "web", body.notes)
