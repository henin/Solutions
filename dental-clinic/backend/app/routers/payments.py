"""Payments: multiple payments & modes per appointment, gateway orders, consultant routing,
cash deposits and reconciliation reports."""
import json
from datetime import date, datetime, time
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Appointment, CashDeposit, Consultant, Payment, PaymentSplit, TreatmentRecord
from ..schemas import (CashDepositIn, CashDepositOut, GatewayConfirmIn, PaymentIn, PaymentOut,
                       PaymentSummary)
from ..services import payment_gateway as gw
from ..services.scheduler import TZ

router = APIRouter(prefix="/api", tags=["payments"])

OFFLINE_MODES = {"cash", "insurance"}  # recorded directly by front desk; everything else via gateway
TWO = Decimal("0.01")


def _money(value) -> str:
    """Exact rupee amount as string (never float) for report JSON."""
    return str(Decimal(value or 0).quantize(TWO))


def _apply_splits(db: Session, payment: Payment) -> None:
    """Route the consultant's share. Online → Razorpay Route transfer; offline → 'payable' ledger."""
    consultant: Consultant | None = payment.appointment.consultant
    if not consultant or consultant.is_owner or not consultant.payout_percent or payment.splits:
        return
    share = (payment.amount * consultant.payout_percent / 100).quantize(TWO)
    split = PaymentSplit(payment_id=payment.id, consultant_id=consultant.id, amount=share)
    if payment.gateway_payment_id and consultant.gateway_account_id:
        split.transfer_ref = gw.transfer_to_linked_account(payment.gateway_payment_id,
                                                           consultant.gateway_account_id, share)
        split.status = "transferred"
    payment.splits.append(split)


def _capture(db: Session, payment: Payment, gateway_payment_id: str | None = None) -> None:
    if payment.status == "captured":
        return
    payment.status = "captured"
    if gateway_payment_id:
        payment.gateway_payment_id = gateway_payment_id
    db.flush()
    _apply_splits(db, payment)
    db.commit()


@router.post("/appointments/{appointment_id}/payments", status_code=201)
def add_payment(appointment_id: int, body: PaymentIn, db: Session = Depends(get_db)):
    appt = db.get(Appointment, appointment_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    payment = Payment(appointment_id=appt.id, amount=body.amount, mode=body.mode,
                      received_by=body.received_by)
    db.add(payment)
    db.flush()
    if body.mode in OFFLINE_MODES:
        _capture(db, payment)
        return {"payment": PaymentOut.model_validate(payment)}
    order = gw.create_order(body.amount, receipt=f"appt-{appt.id}-pay-{payment.id}")
    payment.gateway_order_id = order["id"]
    db.commit()
    # Front end opens Razorpay Checkout with these values (UPI QR / card / netbanking / wallet)
    return {"payment": PaymentOut.model_validate(payment),
            "checkout": {"key": settings.razorpay_key_id or "rzp_test_simulated",
                         "order_id": order["id"], "amount": order["amount"], "currency": "INR",
                         "name": settings.clinic_name}}


@router.post("/payments/{payment_id}/confirm", response_model=PaymentOut)
def confirm_payment(payment_id: int, body: GatewayConfirmIn, db: Session = Depends(get_db)):
    payment = db.get(Payment, payment_id)
    if not payment or payment.gateway_order_id != body.razorpay_order_id:
        raise HTTPException(404, "Payment/order not found")
    if not gw.verify_payment_signature(body.razorpay_order_id, body.razorpay_payment_id,
                                       body.razorpay_signature):
        raise HTTPException(400, "Invalid signature")
    _capture(db, payment, body.razorpay_payment_id)
    return payment


@router.post("/payments/webhook")
async def razorpay_webhook(request: Request, x_razorpay_signature: str = Header(""),
                           db: Session = Depends(get_db)):
    """Server-to-server confirmation (covers patients who close the browser after paying)."""
    body = await request.body()
    if not gw.verify_webhook(body, x_razorpay_signature):
        raise HTTPException(400, "Invalid webhook signature")
    event = json.loads(body)
    if event.get("event") in ("payment.captured", "order.paid"):
        entity = event["payload"]["payment"]["entity"]
        payment = db.scalar(select(Payment).where(Payment.gateway_order_id == entity["order_id"]))
        if payment:
            _capture(db, payment, entity["id"])
    return {"ok": True}


@router.get("/appointments/{appointment_id}/payments", response_model=PaymentSummary)
def payment_summary(appointment_id: int, db: Session = Depends(get_db)):
    appt = db.get(Appointment, appointment_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    billed = db.scalar(select(func.coalesce(func.sum(TreatmentRecord.amount), 0))
                       .where(TreatmentRecord.appointment_id == appointment_id))
    paid = sum((p.amount for p in appt.payments if p.status == "captured"), Decimal(0))
    billed = Decimal(billed)
    return PaymentSummary(appointment_id=appt.id, billed=billed, paid=paid, balance=billed - paid,
                          payments=[PaymentOut.model_validate(p) for p in appt.payments])


@router.post("/cash-deposits", response_model=CashDepositOut, status_code=201)
def create_cash_deposit(body: CashDepositIn, db: Session = Depends(get_db)):
    payments = db.scalars(select(Payment).where(Payment.id.in_(body.payment_ids))).all()
    if len(payments) != len(set(body.payment_ids)):
        raise HTTPException(404, "Some payments not found")
    bad = [p.id for p in payments if p.mode != "cash" or p.status != "captured" or p.cash_deposit_id]
    if bad:
        raise HTTPException(400, f"Payments not eligible (not cash or already deposited): {bad}")
    dep = CashDeposit(deposit_date=body.deposit_date, bank_name=body.bank_name,
                      slip_number=body.slip_number, deposited_by=body.deposited_by,
                      amount=sum((p.amount for p in payments), Decimal(0)))
    db.add(dep)
    db.flush()
    for p in payments:
        p.cash_deposit_id = dep.id
    db.commit()
    return dep


@router.get("/reports/cash-in-hand")
def cash_in_hand(db: Session = Depends(get_db)):
    rows = db.scalars(select(Payment).where(Payment.mode == "cash", Payment.status == "captured",
                                            Payment.cash_deposit_id.is_(None))).all()
    return {"amount": _money(sum((p.amount for p in rows), Decimal(0))), "payment_ids": [p.id for p in rows]}


@router.get("/reports/daily-collection")
def daily_collection(day: date | None = None, db: Session = Depends(get_db)):
    day = day or datetime.now(TZ).date()
    start = datetime.combine(day, time.min, TZ)
    rows = db.execute(select(Payment.mode, func.sum(Payment.amount)).where(
        Payment.status == "captured", Payment.created_at >= start,
        Payment.created_at < datetime.combine(day, time.max, TZ)).group_by(Payment.mode)).all()
    by_mode = {mode: Decimal(total) for mode, total in rows}
    return {"date": day, "by_mode": {m: _money(v) for m, v in by_mode.items()},
            "total": _money(sum(by_mode.values(), Decimal(0)))}


@router.get("/reports/consultant-payouts")
def consultant_payouts(status: str = "payable", db: Session = Depends(get_db)):
    rows = db.execute(select(Consultant.id, Consultant.name, func.sum(PaymentSplit.amount))
                      .join(PaymentSplit, PaymentSplit.consultant_id == Consultant.id)
                      .where(PaymentSplit.status == status).group_by(Consultant.id, Consultant.name)).all()
    return [{"consultant_id": i, "name": n, "amount": _money(a)} for i, n, a in rows]
