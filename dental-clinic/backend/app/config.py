import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./clinic.db")
    clinic_name: str = os.getenv("CLINIC_NAME", "DentaDerm Clinic")
    clinic_phone: str = os.getenv("CLINIC_PHONE", "+91-90000-00000")
    google_review_url: str = os.getenv("GOOGLE_REVIEW_URL", "")
    timezone: str = os.getenv("TIMEZONE", "Asia/Kolkata")
    razorpay_key_id: str = os.getenv("RAZORPAY_KEY_ID", "")
    razorpay_key_secret: str = os.getenv("RAZORPAY_KEY_SECRET", "")
    razorpay_webhook_secret: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
    whatsapp_token: str = os.getenv("WHATSAPP_TOKEN", "")
    whatsapp_phone_number_id: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")


settings = Settings()
