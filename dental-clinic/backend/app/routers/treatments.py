from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Appointment, Service, TreatmentRecord
from ..schemas import TreatmentIn, TreatmentOut

router = APIRouter(prefix="/api/treatments", tags=["treatments"])


@router.post("", response_model=TreatmentOut, status_code=201)
def add_treatment(body: TreatmentIn, db: Session = Depends(get_db)):
    appt = db.get(Appointment, body.appointment_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    data = body.model_dump()
    service = db.get(Service, body.service_id) if body.service_id else None
    if service and not data["amount"]:
        data["amount"] = service.base_price
    # Auto-schedule recall (e.g. scaling every 6 months) when the doctor didn't set one
    if service and service.recall_days and not data["follow_up_on"]:
        data["follow_up_on"] = appt.start_at.date() + timedelta(days=service.recall_days)
    rec = TreatmentRecord(patient_id=appt.patient_id, **data)
    db.add(rec)
    db.commit()
    return rec


@router.get("/{treatment_id}", response_model=TreatmentOut)
def get_treatment(treatment_id: int, db: Session = Depends(get_db)):
    rec = db.get(TreatmentRecord, treatment_id)
    if not rec:
        raise HTTPException(404, "Treatment not found")
    return rec
