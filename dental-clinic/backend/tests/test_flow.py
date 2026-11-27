from datetime import date, datetime, timedelta, timezone

from app.db import SessionLocal
from app.models import Notification
from app.services import payment_gateway as gw
from app.services import scheduler


def _setup(client):
    owner = client.post("/api/admin/consultants", json={"name": "Dr. Owner", "specialty": "OMFS",
                                                        "is_owner": True}).json()
    ortho = client.post("/api/admin/consultants", json={
        "name": "Dr. Ortho", "specialty": "Orthodontics", "payout_percent": 40,
        "gateway_account_id": "acc_test123"}).json()
    scaling = client.post("/api/admin/services", json={
        "name": "Scaling & Polishing", "slug": "scaling", "category": "dental",
        "base_price": 1500, "duration_min": 30, "recall_days": 180}).json()
    return owner, ortho, scaling


def test_full_patient_journey(client):
    _, ortho, scaling = _setup(client)
    start = (datetime.now(timezone.utc) + timedelta(hours=20)).isoformat()

    # Online booking from website creates patient + appointment + confirmation
    r = client.post("/api/public/book", json={"first_name": "Asha", "last_name": "Rao",
                                               "phone": "+919876543210", "service_id": scaling["id"],
                                               "start_at": start, "marketing_consent": True})
    assert r.status_code == 201, r.text
    appt = r.json()
    pid = appt["patient_id"]
    assert client.get("/api/patients", params={"q": "asha"}).json()[0]["id"] == pid

    # Assign consultant via front-desk booking (second appointment) and clash detection
    a2 = client.post("/api/appointments", json={"patient_id": pid, "consultant_id": ortho["id"],
                                                "start_at": start, "duration_min": 45}).json()
    clash = client.post("/api/appointments", json={"patient_id": pid, "consultant_id": ortho["id"],
                                                   "start_at": start})
    assert clash.status_code == 409

    # Treatment record with imaging; recall auto-set from service
    t = client.post("/api/treatments", json={"appointment_id": a2["id"], "service_id": scaling["id"],
                                             "tooth_numbers": "36,37", "imaging_type": "OPG",
                                             "amount": 5000}).json()
    assert t["follow_up_on"] is not None

    # Split payment: cash 2000 + UPI 3000
    cash = client.post(f"/api/appointments/{a2['id']}/payments",
                       json={"amount": 2000, "mode": "cash"}).json()["payment"]
    assert cash["status"] == "captured"
    assert cash["splits"][0]["amount"] == "800.00" and cash["splits"][0]["status"] == "payable"

    upi = client.post(f"/api/appointments/{a2['id']}/payments", json={"amount": 3000, "mode": "upi"}).json()
    order_id = upi["checkout"]["order_id"]
    sig = gw.sign_for_simulation(order_id, "pay_abc")
    bad = client.post(f"/api/payments/{upi['payment']['id']}/confirm", json={
        "razorpay_order_id": order_id, "razorpay_payment_id": "pay_abc", "razorpay_signature": "x"})
    assert bad.status_code == 400
    ok = client.post(f"/api/payments/{upi['payment']['id']}/confirm", json={
        "razorpay_order_id": order_id, "razorpay_payment_id": "pay_abc", "razorpay_signature": sig}).json()
    assert ok["status"] == "captured" and ok["splits"][0]["status"] == "transferred"

    summary = client.get(f"/api/appointments/{a2['id']}/payments").json()
    assert summary["billed"] == "5000.00" and summary["paid"] == "5000.00" and summary["balance"] == "0.00"

    # Cash reconciliation
    assert client.get("/api/reports/cash-in-hand").json()["amount"] == "2000.00"
    dep = client.post("/api/cash-deposits", json={"deposit_date": str(date.today()), "bank_name": "SBI",
                                                  "payment_ids": [cash["id"]]})
    assert dep.status_code == 201 and dep.json()["amount"] == "2000.00"
    assert client.get("/api/reports/cash-in-hand").json()["amount"] == "0.00"
    again = client.post("/api/cash-deposits", json={"deposit_date": str(date.today()), "bank_name": "SBI",
                                                    "payment_ids": [cash["id"]]})
    assert again.status_code == 400

    daily = client.get("/api/reports/daily-collection").json()
    assert daily["by_mode"] == {"cash": "2000.00", "upi": "3000.00"} and daily["total"] == "5000.00"

    payouts = client.get("/api/reports/consultant-payouts").json()
    assert payouts == [{"consultant_id": ortho["id"], "name": "Dr. Ortho", "amount": "800.00"}]

    # Complete visit → feedback → testimonial
    client.patch(f"/api/appointments/{a2['id']}/status", json={"status": "completed"})
    fb = client.post("/api/feedback", json={"patient_id": pid, "appointment_id": a2["id"], "rating": 5,
                                            "comment": "Painless!", "publish_consent": True}).json()
    client.post(f"/api/feedback/{fb['feedback']['id']}/approve")
    assert client.get("/api/public/testimonials").json() == [
        {"name": "Asha R", "rating": 5, "comment": "Painless!"}]


def test_reminders_and_wishes_are_idempotent(client):
    _setup(client)
    today = date.today()
    p = client.post("/api/patients", json={"first_name": "Ravi", "phone": "9123456789",
                                           "date_of_birth": str(today.replace(year=1990)),
                                           "marketing_consent": True}).json()
    client.post("/api/appointments", json={"patient_id": p["id"], "start_at":
                (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()})
    client.post("/api/admin/festivals", json={"name": "Diwali", "date": str(today),
                                              "message": "Happy Diwali {name}! From {clinic}"})
    with SessionLocal() as db:
        assert scheduler.send_appointment_reminders(db) == 2  # inside both 24h and 2h windows
        assert scheduler.send_appointment_reminders(db) == 0
        assert scheduler.send_birthday_wishes(db, today) == 1
        assert scheduler.send_festival_wishes(db, today) == 1
        assert scheduler.send_festival_wishes(db, today) == 0
        kinds = {n.kind for n in db.query(Notification).all()}
    assert {"confirmation", "reminder_24h", "reminder_2h", "birthday", "festival"} <= kinds


def test_erasure_anonymises(client):
    p = client.post("/api/patients", json={"first_name": "Del", "phone": "9000000001"}).json()
    assert client.delete(f"/api/patients/{p['id']}").status_code == 204
    assert client.get(f"/api/patients/{p['id']}").status_code == 404
