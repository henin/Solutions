from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Appointment, Patient, TreatmentRecord
from ..schemas import AppointmentOut, PatientIn, PatientOut, TreatmentOut

router = APIRouter(prefix="/api/patients", tags=["patients"])


def get_patient_or_404(db: Session, patient_id: int) -> Patient:
    p = db.get(Patient, patient_id)
    if not p or p.deleted_at:
        raise HTTPException(404, "Patient not found")
    return p


@router.post("", response_model=PatientOut, status_code=201)
def create_patient(body: PatientIn, db: Session = Depends(get_db)):
    if db.scalar(select(Patient).where(Patient.phone == body.phone)):
        raise HTTPException(409, "A patient with this phone already exists")
    p = Patient(**body.model_dump())
    db.add(p)
    db.commit()
    return p


@router.get("", response_model=list[PatientOut])
def search_patients(q: str | None = None, limit: int = 50, db: Session = Depends(get_db)):
    stmt = select(Patient).where(Patient.deleted_at.is_(None))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(Patient.phone.contains(q), Patient.first_name.ilike(like),
                              Patient.last_name.ilike(like)))
    return db.scalars(stmt.order_by(Patient.id.desc()).limit(limit)).all()


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: int, db: Session = Depends(get_db)):
    return get_patient_or_404(db, patient_id)


@router.put("/{patient_id}", response_model=PatientOut)
def update_patient(patient_id: int, body: PatientIn, db: Session = Depends(get_db)):
    p = get_patient_or_404(db, patient_id)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return p


@router.delete("/{patient_id}", status_code=204)
def erase_patient(patient_id: int, db: Session = Depends(get_db)):
    """DPDP right-to-erasure: soft delete + anonymise personal identifiers; clinical/financial rows kept."""
    p = get_patient_or_404(db, patient_id)
    p.first_name, p.last_name, p.email, p.address = "Erased", None, None, None
    p.phone = f"erased-{p.id}"
    p.marketing_consent = False
    p.deleted_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/{patient_id}/appointments", response_model=list[AppointmentOut])
def patient_appointments(patient_id: int, db: Session = Depends(get_db)):
    get_patient_or_404(db, patient_id)
    return db.scalars(select(Appointment).where(Appointment.patient_id == patient_id)
                      .order_by(Appointment.start_at.desc())).all()


@router.get("/{patient_id}/treatments", response_model=list[TreatmentOut])
def patient_treatments(patient_id: int, db: Session = Depends(get_db)):
    get_patient_or_404(db, patient_id)
    return db.scalars(select(TreatmentRecord).where(TreatmentRecord.patient_id == patient_id)
                      .order_by(TreatmentRecord.created_at.desc())).all()
