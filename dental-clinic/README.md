# DentaDerm — Clinic Website & Management System

Website + patient management system for a dental, oral & maxillofacial, aesthetics and derma clinic
with in-house OPG / CBCT / CT imaging. ("DentaDerm" is a placeholder brand.)

| Folder | What's inside |
|--------|---------------|
| [`docs/PLAN.md`](docs/PLAN.md) | **Start here** — goals, site map, design patterns from leading dental sites, architecture, payments design, domain/hosting/database recommendations with costs, SEO & brand plan, compliance, roadmap |
| [`docs/schema.sql`](docs/schema.sql) | PostgreSQL schema |
| [`mockups/`](mockups/) | Clickable HTML mockups: `index.html` (landing), `about.html`, `book.html` (booking), `admin.html` (clinic dashboard) |
| [`backend/`](backend/) | Python FastAPI backend (patients, appointments, treatments, payments, consultant routing, cash deposits, reminders, wishes, feedback) |

## Features (backend)

- Patient database with flexible medical history (JSONB), consent flags, DPDP-style erasure
- Appointment booking (website + front desk) with consultant clash detection
- Treatment records: FDI tooth numbers, imaging type (OPG/CBCT/CT/IOPA), prescription, auto-recall dates
- Multiple payments per appointment, modes: cash, UPI, card, netbanking, wallet, insurance, EMI
- Razorpay orders + signature verification + webhook; **Route** transfers of consultant share
- Consultant payout ledger for cash payments; cash-in-hand and **cash deposit** reconciliation
- Daily collection report by payment mode
- WhatsApp confirmations, 24h/2h reminders, follow-ups, birthday & festival wishes (idempotent)
- Feedback → testimonials (with consent + moderation) → Google review link for happy patients

## Run locally

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional; defaults to SQLite + simulated payments/WhatsApp
uvicorn app.main:app --reload   # site at http://localhost:8000 , API docs at /docs
python -m pytest -q             # run tests
```

Use PostgreSQL: `docker compose up -d` in this folder and set
`DATABASE_URL=postgresql+psycopg://clinic:clinic@localhost:5432/clinic`.
Set `ENABLE_SCHEDULER=1` to run reminders/wishes in the background.

## Next steps

1. Finalise brand name → buy domain → set up Google Business Profile.
2. Replace placeholders in mockups (`[Your Name]`, address, photos, prices).
3. Add authentication & roles (admin / doctor / front desk / accounts) before going live.
4. Razorpay account + Route activation; WhatsApp Business API; SMS DLT registration.
5. Alembic migrations, file uploads for imaging (S3), Jinja templates for treatment pages, sitemap.xml.
