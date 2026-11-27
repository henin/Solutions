"""Master data: consultants, services (price list), festivals, and manual job trigger."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Consultant, Festival, Service
from ..schemas import ConsultantIn, ConsultantOut, FestivalIn, FestivalOut, ServiceIn, ServiceOut
from ..services import scheduler

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/consultants", response_model=ConsultantOut, status_code=201)
def add_consultant(body: ConsultantIn, db: Session = Depends(get_db)):
    c = Consultant(**body.model_dump())
    db.add(c)
    db.commit()
    return c


@router.get("/consultants", response_model=list[ConsultantOut])
def list_consultants(db: Session = Depends(get_db)):
    return db.scalars(select(Consultant).where(Consultant.active.is_(True))).all()


@router.post("/services", response_model=ServiceOut, status_code=201)
def add_service(body: ServiceIn, db: Session = Depends(get_db)):
    s = Service(**body.model_dump())
    db.add(s)
    db.commit()
    return s


@router.post("/festivals", response_model=FestivalOut, status_code=201)
def add_festival(body: FestivalIn, db: Session = Depends(get_db)):
    f = Festival(**body.model_dump())
    db.add(f)
    db.commit()
    return f


@router.get("/festivals", response_model=list[FestivalOut])
def list_festivals(db: Session = Depends(get_db)):
    return db.scalars(select(Festival).order_by(Festival.date)).all()


@router.post("/run-jobs")
def run_jobs():
    """Trigger reminders / follow-ups / wishes now (normally run by the scheduler)."""
    return scheduler.run_all()
