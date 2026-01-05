from datetime import date as date_cls
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.http import require_POST
from django.contrib import messages

from .models import AvailabilityDay, Booking
from .services import (
    BookingError,
    book_slot_atomic,
    cancel_booking_atomic,
    check_public_unlocked,
    generate_slots,
    validate_token,
)


def _render_state(request, link, alert_message=None, alert_level="info"):
    availability = AvailabilityDay.objects.filter(date=link.date).first()
    my_booking = Booking.objects.filter(student=link.student, date=link.date, canceled_at__isnull=True).first()
    slots = generate_slots(availability) if availability else []
    context = {
        "token": link.token,
        "link": link,
        "availability": availability,
        "slots": slots,
        "my_booking": my_booking,
        "unlocked": check_public_unlocked(request, link.token),
        "alert_message": alert_message,
        "alert_level": alert_level,
    }
    return render(request, "public/partials/_content.html", context)


def book_home(request, token):
    try:
        link = validate_token(token)
    except BookingError as exc:
        return render(request, "public/book.html", {"token": token, "error": str(exc)})
    unlocked = check_public_unlocked(request, token)
    availability = AvailabilityDay.objects.filter(date=link.date).first()
    slots = generate_slots(availability) if availability else []
    my_booking = Booking.objects.filter(student=link.student, date=link.date, canceled_at__isnull=True).first()
    return render(
        request,
        "public/book.html",
        {
            "token": token,
            "link": link,
            "availability": availability,
            "slots": slots,
            "my_booking": my_booking,
            "unlocked": unlocked,
        },
    )


@require_POST
def unlock(request, token):
    try:
        link = validate_token(token)
    except BookingError as exc:
        return HttpResponseForbidden(str(exc))
    password = request.POST.get("password")
    if not password or not link.student.check_booking_password(password):
        return _render_state(request, link, alert_message="Falscher Zugangscode.", alert_level="danger")
    request.session[f"book_auth:{token}"] = True
    request.session.modified = True
    return _render_state(request, link, alert_message="Freigeschaltet!", alert_level="success")


def slots_partial(request, token):
    try:
        link = validate_token(token)
    except BookingError as exc:
        return HttpResponseForbidden(str(exc))
    if not check_public_unlocked(request, token):
        return HttpResponseForbidden("Zugangscode benötigt")
    return _render_state(request, link)


@require_POST
def book_slot(request, token):
    try:
        link = validate_token(token)
    except BookingError as exc:
        return HttpResponseForbidden(str(exc))
    if not check_public_unlocked(request, token):
        return HttpResponseForbidden("Zugangscode benötigt")
    start_time = request.POST.get("start_time")
    if not start_time:
        return _render_state(request, link, alert_message="Kein Slot gewählt.", alert_level="danger")
    availability = AvailabilityDay.objects.filter(date=link.date).first()
    if not availability:
        return _render_state(request, link, alert_message="Keine Verfügbarkeit hinterlegt.", alert_level="danger")
    try:
        booking = book_slot_atomic(link.student, link.date, start_time, availability)
        if link.is_single_use:
            link.consume()
        return _render_state(request, link, alert_message="Slot gebucht.", alert_level="success")
    except BookingError as exc:
        return _render_state(request, link, alert_message=str(exc), alert_level="danger")
    except Exception:
        return _render_state(request, link, alert_message="Buchung fehlgeschlagen.", alert_level="danger")


@require_POST
def cancel_booking(request, token):
    try:
        link = validate_token(token)
    except BookingError as exc:
        return HttpResponseForbidden(str(exc))
    if not check_public_unlocked(request, token):
        return HttpResponseForbidden("Zugangscode benötigt")
    try:
        cancel_booking_atomic(link.student, link.date)
        return _render_state(request, link, alert_message="Buchung storniert.", alert_level="success")
    except BookingError as exc:
        return _render_state(request, link, alert_message=str(exc), alert_level="danger")
