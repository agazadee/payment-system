import logging
from decimal import Decimal, InvalidOperation
from time import time

from django.db import transaction as db_transaction
from django.http import HttpRequest
from django.shortcuts import redirect, render
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Card, Transaction
from .selenium_service import run_chcget_invoice_flow
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiExample, OpenApiTypes

ALLOWED_CURRENCIES = {"USD", "TL", "AZN"}


# =========================
# HELPERS
# =========================
def _get_required_session_value(request: HttpRequest, key: str):
    return request.session.get(key)


def _require_checkout_data(request: HttpRequest):
    phone = _get_required_session_value(request, "checkout_phone")
    amount = _get_required_session_value(request, "checkout_amount")
    currency = _get_required_session_value(request, "checkout_currency")
    if not phone or amount is None or currency not in ALLOWED_CURRENCIES:
        return None
    return {"phone": phone, "amount": amount, "currency": currency}


def _mask_card(card_number: str) -> str:
    digits = "".join(ch for ch in (card_number or "") if ch.isdigit())
    if len(digits) < 4:
        return ""
    return f"**** **** **** {digits[-4:]}"


def _normalize_card_digits(value: str) -> str:
    return "".join(ch for ch in (value or "") if ch.isdigit())


# =========================
# STEP 1: PHONE + AMOUNT
# =========================
def step_phone(request: HttpRequest):
    if request.method == "POST":
        phone_full = (request.POST.get("phone_full") or "").strip()
        currency = (request.POST.get("currency") or "").strip().upper()
        amount_raw = (request.POST.get("amount") or "").strip()

        if not phone_full.startswith("+") or len(phone_full) < 8:
            request.session.flush()
            return redirect("checkout:step_phone")

        if currency not in ALLOWED_CURRENCIES:
            request.session.flush()
            return redirect("checkout:step_phone")

        try:
            amount = Decimal(amount_raw)
        except (InvalidOperation, ValueError):
            request.session.flush()
            return redirect("checkout:step_phone")

        if amount <= 0:
            request.session.flush()
            return redirect("checkout:step_phone")

        request.session["checkout_phone"] = phone_full
        request.session["checkout_currency"] = currency
        request.session["checkout_amount"] = str(amount)

        # reset previous data
        request.session.pop("checkout_waiting_deadline", None)
        request.session.pop("checkout_verified_tx_id", None)
        request.session.pop("account_number", None)

        return redirect("checkout:step_card")

    return render(request, "checkout/step1_phone.html", {"currencies": sorted(ALLOWED_CURRENCIES)})


# =========================
# STEP 2: CARD
# =========================
def step_card(request: HttpRequest):
    checkout = _require_checkout_data(request)
    if not checkout:
        return redirect("checkout:step_phone")

    default_card_number = (
        request.GET.get("card_number")
        or request.session.get("provided_card_number")
        or "1234567891234567"
    )
    default_card_digits = "".join(ch for ch in default_card_number if ch.isdigit())[:16]

    if request.method == "POST":
        card_number = (request.POST.get("card_number") or "").strip() or default_card_digits
        digits = "".join(ch for ch in card_number if ch.isdigit())

        if len(digits) != 16:
            request.session.flush()
            return redirect("checkout:step_phone")

        tx = Transaction.objects.create(
            phone=request.session["checkout_phone"],
            amount=Decimal(request.session["checkout_amount"]),
            currency=request.session["checkout_currency"],
            card=Card.objects.last(),
            status=Transaction.Status.PENDING,
        )

        request.session["checkout_card_number"] = digits
        request.session["checkout_card_masked"] = _mask_card(digits)
        request.session["checkout_waiting_deadline"] = int(time()) + 900
        request.session.pop("checkout_verified_tx_id", None)
        request.session.pop("account_number", None)
        request.session["checkout_verified_tx_id"] = tx.id

        return redirect("checkout:waiting")

    return render(
        request,
        "checkout/step2_card.html",
        {
            "phone": checkout["phone"],
            "currency": checkout["currency"],
            "amount": checkout["amount"],
            "default_card_number": default_card_digits,
        },
    )


# =========================
# STEP 3: WAITING PAGE
# =========================
def waiting(request: HttpRequest):
    checkout = _require_checkout_data(request)
    if not checkout:
        return redirect("checkout:step_phone")

    card_number = request.session.get("checkout_card_number", "")
    deadline_epoch = request.session.get("checkout_waiting_deadline")
    if not deadline_epoch:
        deadline_epoch = int(time()) + 900
        request.session["checkout_waiting_deadline"] = deadline_epoch

    tx_id = request.session.get("checkout_verified_tx_id")

    return render(
        request,
        "checkout/waiting.html",
        {
            "phone": checkout["phone"],
            "currency": checkout["currency"],
            "amount": checkout["amount"],
            "card_number": card_number,
            "countdown_total_seconds": 900,
            "countdown_deadline_epoch": int(deadline_epoch),
            "tx_id": tx_id,
        },
    )


# =========================
# VERIFY PAYMENT (MAIN FLOW)
# =========================

@api_view(["POST"])
def verify_payment(request):
    data = request.data
    amount = data.get("amount")
    currency = data.get("currency")

    if not amount or not currency:
        return Response(
            {"success": False, "status": "error", "message": "Missing amount or currency"},
            status=400,
        )

    amount = Decimal(amount)

    with db_transaction.atomic():
        tx = Transaction.objects.create(
            amount=amount,
            currency=currency,
            status=Transaction.Status.CONFIRMED,
            card=Card.objects.all().last()

        )
        request.session["checkout_verified_tx_id"] = tx.id


    account_number = run_chcget_invoice_flow(transaction_id=tx.id)
    if not account_number:
        return redirect("checkout:error")

    request.session["account_number"] = account_number
    return redirect("checkout:success")

# =========================
# SUCCESS PAGE
# =========================
def success(request: HttpRequest):
    checkout = _require_checkout_data(request)
    if not checkout:
        return redirect("checkout:step_phone")

    return render(
        request,
        "checkout/success.html",
        {
            "phone": checkout["phone"],
            "currency": checkout["currency"],
            "amount": checkout["amount"],
            "account_number": request.session.get("account_number"),
        },
    )


# =========================
# ERROR PAGE
# =========================
def error(request: HttpRequest):
    checkout = _require_checkout_data(request)
    if not checkout:
        return redirect("checkout:step_phone")

    return render(
        request,
        "checkout/error.html",
        {
            "phone": checkout["phone"],
            "currency": checkout["currency"],
            "amount": checkout["amount"],
        },
    )


# =========================
# CONTACT PAGE
# =========================
def contact(request: HttpRequest):
    checkout = _require_checkout_data(request)
    if not checkout:
        return redirect("checkout:step_phone")

    card_masked = request.session.get("checkout_card_masked") or ""
    return render(
        request,
        "checkout/contact.html",
        {
            "phone": checkout["phone"],
            "currency": checkout["currency"],
            "amount": checkout["amount"],
            "card_masked": card_masked,
        },
    )


@api_view(["GET"])
def payment_status(request, tx_id):
    if not tx_id:
        return Response({"status": "error", "account_code": None})

    try:
        tx = Transaction.objects.get(id=int(tx_id))
        return Response({
            "status": tx.status,
            "account_code": tx.account_code
        })
    except (Transaction.DoesNotExist, ValueError):
        return Response({"status": "error", "account_code": None})