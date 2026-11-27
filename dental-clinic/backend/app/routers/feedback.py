from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Feedback, Patient
from ..schemas import FeedbackIn, FeedbackOut, FeedbackResult

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackResult, status_code=201)
def submit_feedback(body: FeedbackIn, db: Session = Depends(get_db)):
    if not db.get(Patient, body.patient_id):
        raise HTTPException(404, "Patient not found")
    fb = Feedback(**body.model_dump())
    db.add(fb)
    db.commit()
    # Happy patients are invited to post on Google (biggest local-SEO lever);
    # unhappy ones are routed to the clinic for service recovery.
    review_url = settings.google_review_url if body.rating >= 4 and settings.google_review_url else None
    return FeedbackResult(feedback=FeedbackOut.model_validate(fb), google_review_url=review_url)


@router.get("", response_model=list[FeedbackOut])
def list_feedback(pending_only: bool = False, db: Session = Depends(get_db)):
    stmt = select(Feedback)
    if pending_only:
        stmt = stmt.where(Feedback.approved.is_(False), Feedback.publish_consent.is_(True))
    return db.scalars(stmt.order_by(Feedback.created_at.desc())).all()


@router.post("/{feedback_id}/approve", response_model=FeedbackOut)
def approve(feedback_id: int, db: Session = Depends(get_db)):
    fb = db.get(Feedback, feedback_id)
    if not fb:
        raise HTTPException(404, "Feedback not found")
    if not fb.publish_consent:
        raise HTTPException(400, "Patient did not consent to publishing")
    fb.approved = True
    db.commit()
    return fb
