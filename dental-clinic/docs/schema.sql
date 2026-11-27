-- PostgreSQL schema — Dental, Maxillofacial & Derma Clinic
-- The backend (SQLAlchemy models in backend/app/models.py) creates the same tables;
-- this file is the human-readable reference / DBA script.

CREATE TABLE consultants (
    id               SERIAL PRIMARY KEY,
    name             VARCHAR(120) NOT NULL,
    specialty        VARCHAR(80)  NOT NULL,          -- Orthodontics, Endodontics, Dermatology, OMFS...
    phone            VARCHAR(20),
    email            VARCHAR(120),
    is_owner         BOOLEAN NOT NULL DEFAULT FALSE,  -- clinic owner doctor (no payout split)
    payout_percent   NUMERIC(5,2) NOT NULL DEFAULT 0, -- consultant share of fees
    gateway_account_id VARCHAR(64),                   -- Razorpay Route linked account (acc_xxx)
    active           BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE patients (
    id                SERIAL PRIMARY KEY,
    first_name        VARCHAR(80)  NOT NULL,
    last_name         VARCHAR(80),
    phone             VARCHAR(20)  NOT NULL UNIQUE,
    email             VARCHAR(120),
    date_of_birth     DATE,
    gender            VARCHAR(10),
    address           TEXT,
    city              VARCHAR(80),
    medical_history   JSONB NOT NULL DEFAULT '{}',   -- allergies, diabetes, BP, medications, pregnancy...
    preferred_language VARCHAR(10) DEFAULT 'en',
    marketing_consent BOOLEAN NOT NULL DEFAULT FALSE, -- DPDP consent for wishes/offers
    source            VARCHAR(40),                    -- google, instagram, referral, walk-in
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at        TIMESTAMPTZ
);
CREATE INDEX ix_patients_name ON patients (lower(first_name), lower(last_name));

CREATE TABLE services (                               -- treatment catalogue & price list
    id           SERIAL PRIMARY KEY,
    name         VARCHAR(120) NOT NULL,
    slug         VARCHAR(120) NOT NULL UNIQUE,
    category     VARCHAR(40)  NOT NULL,               -- dental, aesthetic, omfs, derma, imaging
    base_price   NUMERIC(10,2) NOT NULL DEFAULT 0,
    gst_percent  NUMERIC(5,2)  NOT NULL DEFAULT 0,
    duration_min INTEGER NOT NULL DEFAULT 30,
    recall_days  INTEGER                              -- e.g. 180 for scaling → follow-up reminder
);

CREATE TABLE appointments (
    id             SERIAL PRIMARY KEY,
    patient_id     INTEGER NOT NULL REFERENCES patients(id),
    consultant_id  INTEGER REFERENCES consultants(id),
    service_id     INTEGER REFERENCES services(id),
    start_at       TIMESTAMPTZ NOT NULL,
    end_at         TIMESTAMPTZ NOT NULL,
    status         VARCHAR(20) NOT NULL DEFAULT 'booked', -- booked|confirmed|checked_in|completed|cancelled|no_show
    channel        VARCHAR(20) NOT NULL DEFAULT 'web',    -- web|phone|whatsapp|walk_in
    notes          TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_appointments_start ON appointments (start_at);

CREATE TABLE treatment_records (
    id             SERIAL PRIMARY KEY,
    appointment_id INTEGER NOT NULL REFERENCES appointments(id),
    patient_id     INTEGER NOT NULL REFERENCES patients(id),
    service_id     INTEGER REFERENCES services(id),
    tooth_numbers  VARCHAR(60),                        -- FDI notation e.g. "36,37"
    diagnosis      TEXT,
    procedure_notes TEXT,
    prescription   TEXT,
    imaging_type   VARCHAR(10),                        -- OPG|CBCT|CT|IOPA|PHOTO
    imaging_url    TEXT,                               -- object-storage link
    extra          JSONB NOT NULL DEFAULT '{}',        -- derma assessment, implant brand/size, etc.
    amount         NUMERIC(10,2) NOT NULL DEFAULT 0,
    follow_up_on   DATE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE payments (
    id               SERIAL PRIMARY KEY,
    appointment_id   INTEGER NOT NULL REFERENCES appointments(id),
    amount           NUMERIC(10,2) NOT NULL CHECK (amount > 0),
    mode             VARCHAR(20) NOT NULL,             -- cash|upi|card|netbanking|wallet|insurance|emi
    status           VARCHAR(20) NOT NULL DEFAULT 'pending', -- pending|captured|failed|refunded
    gateway_order_id VARCHAR(64),
    gateway_payment_id VARCHAR(64),
    cash_deposit_id  INTEGER,                          -- set when cash is banked
    received_by      VARCHAR(80),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE payment_splits (                          -- routing to consultants
    id             SERIAL PRIMARY KEY,
    payment_id     INTEGER NOT NULL REFERENCES payments(id),
    consultant_id  INTEGER NOT NULL REFERENCES consultants(id),
    amount         NUMERIC(10,2) NOT NULL,
    status         VARCHAR(20) NOT NULL DEFAULT 'payable', -- payable|transferred|settled
    transfer_ref   VARCHAR(64)
);

CREATE TABLE cash_deposits (
    id           SERIAL PRIMARY KEY,
    deposit_date DATE NOT NULL,
    bank_name    VARCHAR(80) NOT NULL,
    slip_number  VARCHAR(40),
    amount       NUMERIC(12,2) NOT NULL,
    deposited_by VARCHAR(80),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE payments ADD CONSTRAINT fk_payments_deposit FOREIGN KEY (cash_deposit_id) REFERENCES cash_deposits(id);

CREATE TABLE feedback (
    id              SERIAL PRIMARY KEY,
    patient_id      INTEGER NOT NULL REFERENCES patients(id),
    appointment_id  INTEGER REFERENCES appointments(id),
    rating          SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment         TEXT,
    publish_consent BOOLEAN NOT NULL DEFAULT FALSE,
    approved        BOOLEAN NOT NULL DEFAULT FALSE,    -- moderated before showing as testimonial
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE festivals (
    id        SERIAL PRIMARY KEY,
    name      VARCHAR(80) NOT NULL,
    date      DATE NOT NULL,
    message   TEXT NOT NULL
);

CREATE TABLE notifications (                           -- outbox / log of every message sent
    id          SERIAL PRIMARY KEY,
    patient_id  INTEGER NOT NULL REFERENCES patients(id),
    kind        VARCHAR(30) NOT NULL,                  -- confirmation|reminder_24h|reminder_2h|follow_up|birthday|festival|feedback
    channel     VARCHAR(20) NOT NULL,                  -- whatsapp|sms|email
    message     TEXT NOT NULL,
    dedupe_key  VARCHAR(120) UNIQUE,                   -- prevents duplicate sends
    status      VARCHAR(20) NOT NULL DEFAULT 'sent',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
