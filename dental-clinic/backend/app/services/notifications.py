"""Message sending abstraction: WhatsApp Cloud API with console fallback for development.

Every message is written to the `notifications` table with a dedupe_key so the scheduler
can run repeatedly without double-sending. SMS (MSG91/Gupshup, DLT templates) can be added
as another channel with the same interface."""
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Notification, Patient

log = logging.getLogger("notifications")


def _send_whatsapp(phone: str, text: str) -> str:
    if not (settings.whatsapp_token and settings.whatsapp_phone_number_id):
        log.info("[DEV whatsapp -> %s] %s", phone, text)
        return "logged"
    # Production note: business-initiated messages must use approved *templates*;
    # free text is only allowed inside the 24h customer-service window.
    resp = httpx.post(
        f"https://graph.facebook.com/v20.0/{settings.whatsapp_phone_number_id}/messages",
        headers={"Authorization": f"Bearer {settings.whatsapp_token}"},
        json={"messaging_product": "whatsapp", "to": phone.replace("+", "").replace(" ", "").replace("-", ""),
              "type": "text", "text": {"body": text}},
        timeout=10,
    )
    return "sent" if resp.is_success else "failed"


def notify(db: Session, patient: Patient, kind: str, text: str, dedupe_key: str | None = None,
           channel: str = "whatsapp") -> Notification | None:
    """Send once per dedupe_key. Returns None if already sent."""
    if dedupe_key and db.scalar(select(Notification.id).where(Notification.dedupe_key == dedupe_key)):
        return None
    status = _send_whatsapp(patient.phone, text)
    note = Notification(patient_id=patient.id, kind=kind, channel=channel, message=text,
                        dedupe_key=dedupe_key, status=status)
    db.add(note)
    db.commit()
    return note
