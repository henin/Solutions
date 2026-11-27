"""Background jobs: appointment reminders, follow-ups/recalls, birthday & festival wishes.

Run inside the API process (see main.py) or standalone: `python -m app.services.scheduler`.
All jobs are idempotent thanks to notification dedupe keys."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import extract, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import Appointment, Festival, Patient, TreatmentRecord
from .notifications import notify

TZ = ZoneInfo(settings.timezone)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _fmt(dt: datetime) -> str:
    return _as_utc(dt).astimezone(TZ).strftime("%d %b %Y, %I:%M %p")


def send_appointment_reminders(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    sent = 0
    for label, delta in (("24h", timedelta(hours=24)), ("2h", timedelta(hours=2))):
        rows = db.scalars(select(Appointment).where(
            Appointment.status.in_(["booked", "confirmed"]),
            Appointment.start_at > now, Appointment.start_at <= now + delta)).all()
        for appt in rows:
            text = (f"Hi {appt.patient.first_name}, reminder of your appointment at {settings.clinic_name} "
                    f"on {_fmt(appt.start_at)}. Call {settings.clinic_phone} to reschedule.")
            if notify(db, appt.patient, f"reminder_{label}", text, f"appt:{appt.id}:{label}"):
                sent += 1
    return sent


def send_follow_ups(db: Session, today: date | None = None) -> int:
    today = today or datetime.now(TZ).date()
    sent = 0
    for rec in db.scalars(select(TreatmentRecord).where(TreatmentRecord.follow_up_on == today)).all():
        patient = db.get(Patient, rec.patient_id)
        text = (f"Hi {patient.first_name}, your follow-up visit at {settings.clinic_name} is due today. "
                f"Reply to this message or call {settings.clinic_phone} to book a slot.")
        if notify(db, patient, "follow_up", text, f"followup:{rec.id}"):
            sent += 1
    return sent


def send_birthday_wishes(db: Session, today: date | None = None) -> int:
    today = today or datetime.now(TZ).date()
    rows = db.scalars(select(Patient).where(
        Patient.deleted_at.is_(None), Patient.marketing_consent.is_(True),
        extract("month", Patient.date_of_birth) == today.month,
        extract("day", Patient.date_of_birth) == today.day)).all()
    sent = 0
    for p in rows:
        text = f"Happy Birthday {p.first_name}! Keep smiling — warm wishes from {settings.clinic_name}."
        if notify(db, p, "birthday", text, f"bday:{p.id}:{today.year}"):
            sent += 1
    return sent


def send_festival_wishes(db: Session, today: date | None = None) -> int:
    today = today or datetime.now(TZ).date()
    sent = 0
    for fest in db.scalars(select(Festival).where(Festival.date == today)).all():
        for p in db.scalars(select(Patient).where(Patient.deleted_at.is_(None),
                                                  Patient.marketing_consent.is_(True))).all():
            text = fest.message.format(name=p.first_name, clinic=settings.clinic_name)
            if notify(db, p, "festival", text, f"fest:{fest.id}:{p.id}"):
                sent += 1
    return sent


def run_all() -> dict:
    with SessionLocal() as db:
        return {
            "reminders": send_appointment_reminders(db),
            "follow_ups": send_follow_ups(db),
            "birthdays": send_birthday_wishes(db),
            "festivals": send_festival_wishes(db),
        }


def _job(*fns):
    def run():
        with SessionLocal() as db:
            for fn in fns:
                fn(db)
    return run


def start_background_scheduler():
    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler(timezone=settings.timezone)
    sched.add_job(_job(send_appointment_reminders), "interval", minutes=15, id="reminders")
    sched.add_job(_job(send_follow_ups, send_birthday_wishes, send_festival_wishes),
                  "cron", hour=9, minute=30, id="daily")
    sched.start()
    return sched


if __name__ == "__main__":
    print(run_all())
