# Dental, Maxillofacial & Derma Clinic — Product Plan & Technical Design

> Working brand name used in mockups: **"DentaDerm Clinic"** (placeholder — replace with your final brand).
> Owner profile: Dentist, 9 years experience, Oral & Maxillofacial care, aesthetics, all dental specialties,
> derma care, in-house imaging (OPG, CBCT, CT).

---

## 1. Goals

| # | Goal | Module |
|---|------|--------|
| 1 | Patient (customer) database — single record for dental + derma + imaging | `patients` |
| 2 | Appointment booking (online + front desk) | `appointments`, public booking page |
| 3 | Follow-ups & reminders (WhatsApp / SMS / email) | `notifications`, scheduler |
| 4 | Festival & birthday wishes | `greetings`, scheduler |
| 5 | Treatment details — chart, tooth numbers, imaging (OPG/CBCT/CT), prescriptions, plans | `treatments` |
| 6 | Payment at every appointment, multiple modes, split payments | `payments` |
| 7 | Routing of payments to visiting consultants (orthodontist, endodontist, dermatologist…) | `payments.splits` (Razorpay Route) |
| 8 | Cash reconciliation and bank deposit | `cash_deposits` |
| 9 | Feedback & testimonials (with publish consent) | `feedback` |
| 10 | SEO & brand building, landing page, About the doctor | public website |

---

## 2. What good dental websites do (patterns to borrow)

Reviewed patterns common to leading Indian chains (Clove Dental, Sabka Dentist, FMS Dental, Apollo White Dental)
and top-rated independent clinics internationally. Common winning patterns:

1. **One clear CTA above the fold** — "Book Appointment" + click-to-call + WhatsApp button (WhatsApp is essential in India).
2. **Trust signals immediately** — years of experience, number of patients, Google rating, qualifications (BDS/MDS), memberships (IDA, AOMSI).
3. **Treatments as cards** — each treatment links to its own page (great for SEO: "dental implants in <city>").
4. **Before/after gallery** — smile makeovers, aligners, derma results (always with written patient consent).
5. **Doctor profile with a face** — photo, story, credentials, a short video.
6. **Transparent "starting from" pricing** for common services (cleaning, RCT, implants, aligners) — strongly increases bookings.
7. **Technology section** — OPG, CBCT, CT, intraoral scanner, sterilisation protocol. This is a big differentiator for you.
8. **Testimonials + embedded Google reviews**.
9. **FAQ section** per treatment (also helps get Google "People also ask" snippets).
10. **Sticky mobile bar** — Call | WhatsApp | Book. 80%+ of Indian traffic is mobile.
11. **Multilingual option** — English + local language (Hindi/Tamil/Telugu/Kannada/Malayalam etc.).
12. **Fast & light** — under 2 s load on 4G; images in WebP.

### Proposed site map

```
/                      Landing (hero, trust, treatments, technology, doctor, testimonials, FAQ, booking)
/about                 About the doctor & clinic, team, consultants, gallery, certifications
/treatments            All treatments
/treatments/<slug>     Dental implants, RCT, aligners, smile design, wisdom tooth, jaw surgery,
                       facial trauma, TMJ, pediatric, laser, derma (acne, PRP, peels, laser hair) ...
/imaging               OPG / CBCT / CT — also bookable by referring doctors
/book                  Appointment booking
/testimonials          Reviews & before/after
/blog                  Content for SEO
/contact               Map, timings, parking, call/WhatsApp
/patient               Patient portal (appointments, invoices, prescriptions)  — phase 2
/admin                 Clinic dashboard (front desk, doctors, accounts)
```

Mockups: see `../mockups/` — open `index.html` in a browser.

---

## 3. Architecture

```
                 ┌───────────────────────────── Internet ─────────────────────────────┐
  Patients ──►   │  Website (SSR HTML, SEO)   Booking form   Patient portal           │
  Staff    ──►   │  Admin dashboard                                                   │
                 └──────────────┬─────────────────────────────────────────────────────┘
                                │ HTTPS (Nginx + Let's Encrypt / Cloudflare)
                       ┌────────▼────────┐
                       │  FastAPI (Python)│  modular routers:
                       │                  │  public | patients | appointments | treatments
                       │                  │  payments | feedback | reports
                       └──┬─────┬─────┬───┘
                          │     │     │
             ┌────────────▼┐ ┌──▼───┐ ┌▼──────────────────┐
             │ PostgreSQL  │ │Redis │ │ Object storage     │
             │ (core data) │ │queue │ │ (X-rays, CBCT DICOM│
             └─────────────┘ └──┬───┘ │  photos, PDFs)     │
                                │     └────────────────────┘
                       ┌────────▼────────┐
                       │ Scheduler/worker│ reminders, follow-ups, festival & birthday wishes
                       └──┬────────┬─────┘
                          │        │
                 WhatsApp Cloud API / SMS (MSG91, DLT)   Razorpay (Payments + Route + webhooks)
```

### Why this stack
* **Python + FastAPI** — fast, typed, auto-generated API docs (`/docs`), easy for any Indian dev agency to maintain.
* **Jinja2 server-rendered pages** for the public site → best for SEO (no JS framework needed). Admin can stay simple HTML + HTMX, or move to React later.
* **Modular monolith** — one deployable app, but each module (`patients`, `payments`, …) is a separate package. Simple to run on one server, easy to split later.

### Modules (code in `../backend/app/`)

| Module | Responsibility |
|--------|---------------|
| `routers/public.py` | Landing data, services list, testimonials, online booking |
| `routers/patients.py` | CRUD, search by phone, medical history, consent |
| `routers/appointments.py` | Slots, booking, reschedule, status (booked → checked-in → completed / no-show) |
| `routers/treatments.py` | Treatment records per visit, tooth (FDI notation), imaging (OPG/CBCT/CT), plan & cost estimate |
| `routers/payments.py` | Multiple payments per appointment, modes, gateway orders, consultant splits, cash deposits, webhooks |
| `routers/feedback.py` | Post-visit rating, testimonial with publish consent, moderation |
| `services/notifications.py` | WhatsApp / SMS / email sender abstraction |
| `services/payment_gateway.py` | Razorpay orders + Route transfers + signature verification |
| `services/scheduler.py` | Daily/hourly jobs: reminders, recalls, birthdays, festivals |

---

## 4. Payments design (multi-mode, routing to consultants, cash)

* One **Appointment** → many **Payments** (e.g. ₹2,000 UPI + ₹1,500 cash).
* `mode`: `cash`, `upi`, `card`, `netbanking`, `wallet`, `insurance`, `emi`.
* Online modes go through **Razorpay** (or Cashfree / PayU — all support split settlements).
* **Routing to consultants**: each Consultant has a `payout_percent` (or fixed fee) and a Razorpay
  **Linked Account**. When an online payment is captured for a visit handled by a consultant, the system
  creates a **Route transfer** to that consultant's linked account; the clinic keeps the remainder.
  Every split is stored in `payment_splits` for audit.
* For **cash / offline** payments the consultant's share is recorded in `payment_splits` with
  status `payable` and settled monthly (bank transfer) — a payout report is provided.
* **Cash deposit**: at day end, front desk creates a `cash_deposit` (date, bank, slip number, amount)
  and attaches all un-deposited cash payments. Report shows "cash in hand" vs "deposited" → no leakage.
* GST: dental/health care services are generally GST-exempt, but cosmetic/aesthetic procedures and
  derma cosmetic services may attract 18% GST — confirm with your CA; the `services` table has a `gst_percent` column.

---

## 5. Reminders, follow-ups, wishes

| Trigger | Channel | Example |
|---------|---------|---------|
| Booking confirmed | WhatsApp + SMS | "Your appointment with Dr. X is on 12 Dec, 5:30 PM" |
| 24 h and 2 h before | WhatsApp | Reminder with Google-Maps link and reschedule link |
| After visit | WhatsApp | Post-op instructions + feedback link |
| Follow-up due | WhatsApp | RCT crown pending, suture removal, 6-month cleaning recall, derma session #3 |
| Birthday | WhatsApp | Wish + optional offer |
| Festivals | WhatsApp | Diwali, Holi, Eid, Christmas, Pongal, Onam, New Year… (table `festivals`, editable by admin) |
| Payment pending | WhatsApp | Payment link (Razorpay) |

**India specifics:**
* SMS needs **DLT registration** (TRAI) of sender ID and templates — via MSG91 / Gupshup / Kaleyra.
* WhatsApp needs **WhatsApp Business API** (Meta Cloud API directly or via Interakt / AiSensy / Gupshup). Marketing templates (festival wishes) are charged per message; utility templates (reminders) are cheaper.
* Patient **opt-in/consent** is stored (`patients.marketing_consent`), required under the **DPDP Act 2023**.

---

## 6. Technical recommendations

> Prices are approximate (late 2026, INR, excl. GST) and change often — verify before purchase.

### 6.1 Domain name (1 year)

| Option | Approx. cost / year | Notes |
|--------|--------------------|-------|
| `.in` | ₹500 – ₹900 | Signals India; good for local SEO. Recommended. |
| `.co.in` | ₹350 – ₹700 | Cheaper, slightly less memorable |
| `.com` | ₹900 – ₹1,300 | Global; buy it too to protect brand |
| `.clinic` / `.dental` | ₹2,500 – ₹6,000 | Niche, memorable, but costly renewals |

* Registrars: **Cloudflare Registrar** (at-cost, no markup), **Namecheap**, **GoDaddy India**, **BigRock**, **Hostinger**.
* Tip: buy `brand.in` + `brand.com`, redirect one to the other. Include city if brand is generic: `dentadermhyderabad.in`.
* Use **Cloudflare free plan** for DNS, CDN and SSL.
* Avoid first-year discounts with high renewal prices — compare renewal price.

### 6.2 Server / hosting (1 year)

| Tier | Option | Approx. cost / year | Fits |
|------|--------|--------------------|------|
| Starter | Hostinger / DigitalOcean / Hetzner VPS (2 vCPU, 4 GB) | ₹6,000 – ₹15,000 | Single clinic, everything on 1 VPS (app + Postgres) |
| Recommended | **AWS Lightsail Mumbai** (2 GB–4 GB) + managed backups | ₹12,000 – ₹25,000 | India data center (low latency + data residency) |
| Managed | DigitalOcean App Platform / Render + managed Postgres (Bangalore) | ₹25,000 – ₹45,000 | Less maintenance, auto backups |
| Scale | AWS (EC2 + RDS Postgres + S3) ap-south-1 Mumbai | ₹50,000 – ₹1,20,000 | Multiple branches, heavy CBCT storage |

* **Imaging storage**: CBCT DICOM studies are 100 MB – 1 GB each. Keep them in **S3 / Lightsail object storage / Backblaze B2** (≈ ₹2–₹2.5 per GB-month), not on the web server. Keep the original in the imaging PC/PACS; upload only reports + key slices if cost matters.
* **Backups**: daily automated DB dump to object storage, 30-day retention. Non-negotiable for medical records.
* Prefer an **Indian region** (Mumbai/Hyderabad/Bangalore) for health data.

### 6.3 Database — SQL or NoSQL?

**Recommendation: PostgreSQL (open source RDBMS) as the primary database.**

* Your data is highly relational: patient → appointments → treatments → payments → splits → deposits. Money needs **ACID transactions**.
* PostgreSQL has **JSONB** columns, so flexible things (medical history questionnaire, derma assessment forms, imaging metadata) can be stored schemalessly *inside* Postgres — you get NoSQL flexibility without a second database.
* Full-text search built in (search patient by name/phone).
* Free, mature, supported by every cloud.

| Need | Use |
|------|-----|
| Core records, money | **PostgreSQL** |
| Flexible forms / metadata | PostgreSQL **JSONB** |
| Queue, caching, rate limiting | **Redis** (optional, phase 2) |
| Large files (X-rays, CBCT, photos) | Object storage (S3-compatible) |
| MongoDB | Not required. Consider only for analytics/event logs at large scale. |

MySQL/MariaDB are also fine; Postgres is preferred for JSONB, stricter integrity and better reporting SQL.

### 6.4 SEO & brand building

**Technical SEO (built into the website)**
* Server-rendered HTML, unique `<title>` and meta description per page.
* `schema.org` structured data: `Dentist` / `MedicalClinic`, `Physician`, `MedicalProcedure`, `FAQPage`, `Review` (see JSON-LD in `mockups/index.html`).
* `sitemap.xml`, `robots.txt`, canonical URLs, clean slugs (`/treatments/dental-implants-hyderabad`).
* Core Web Vitals: WebP images, lazy loading, < 2.5 s LCP on mobile.
* HTTPS everywhere; Hindi/regional pages with `hreflang`.

**Local SEO (the biggest lever for a clinic)**
1. **Google Business Profile** — fully filled, categories: *Dentist, Cosmetic dentist, Oral surgeon, Dermatologist, Dental radiology*. Weekly photos & posts.
2. Ask every happy patient for a Google review — the system sends the review link automatically after a 4–5★ internal feedback.
3. Consistent **NAP** (Name, Address, Phone) on Practo, Justdial, Lybrate, Sulekha, Google, Facebook, Instagram.
4. Location pages if you open more branches.

**Content & brand**
* One treatment page per service with FAQs, costs "starting from", recovery time.
* Blog/Reels: "Is CBCT safe?", "Implant vs bridge", "Wisdom tooth surgery recovery", "Acne scar treatment options".
* Instagram + YouTube Shorts: before/after (with consent), doctor explainers — repurpose on website.
* Referral programme for doctors — your **OPG/CBCT/CT centre** can receive referrals from other dentists (B2B revenue + backlinks).
* Brand identity: one logo, 2 colours (teal = clinical trust, warm gold/peach = aesthetics), consistent uniforms, signage, WhatsApp profile.

**Compliance**: follow Dental Council of India (DCI) / NMC guidelines on advertising — avoid superlatives like "best dentist in city", guaranteed results, or discounts framed as inducements; use patient testimonials only with written consent.

---

## 7. Security & compliance (health data)

* **DPDP Act 2023**: consent capture, purpose limitation, right to erasure (soft delete + anonymise), breach notification.
* Role-based access: `admin`, `doctor`, `consultant`, `front_desk`, `accounts`.
* Audit log of who viewed/edited a patient record.
* Encrypt at rest (managed disk encryption) and in transit (TLS). Never store card data — the gateway handles it (PCI DSS).
* Clinical Establishments Act / state registration, and keep records ≥ 3 years (consult your state rules).
* Optional later: **ABDM / ABHA** integration (Ayushman Bharat Digital Mission) for linking health records.

---

## 8. Roadmap

| Phase | Weeks | Deliverables |
|-------|-------|--------------|
| 0 | 1 | Brand name, domain, Google Business Profile, logo, photos |
| 1 | 2–4 | Public website (landing, about, treatments, booking), SEO setup, WhatsApp click-to-chat |
| 2 | 4–8 | Admin: patients, appointments, treatments, payments (multi-mode), cash deposits, reminders |
| 3 | 8–10 | Razorpay Route consultant payouts, feedback → Google review flow, festival wishes |
| 4 | 10–14 | Patient portal, imaging uploads, reports dashboard, blog CMS |
| 5 | later | Multi-branch, ABDM, mobile app, inventory & lab orders |

## 9. Budget snapshot (Year 1, approximate)

| Item | Low | Comfortable |
|------|-----|-------------|
| Domain (.in + .com) | ₹1,500 | ₹2,500 |
| Hosting + backups + storage | ₹8,000 | ₹30,000 |
| WhatsApp/SMS messages | ₹6,000 | ₹25,000 |
| Payment gateway | ~2% per online txn (UPI may be lower/zero) | — |
| Google Workspace email | ₹1,600/user | — |
| Development (if outsourced) | depends on agency | — |
