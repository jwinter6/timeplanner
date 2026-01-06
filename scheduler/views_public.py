from datetime import date as date_cls
from django.core.exceptions import ValidationError
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.http import require_POST
from django.contrib import messages

from .forms import StudentAvailabilityWindowForm
from .models import AvailabilityDay, StudentAvailabilityWindow
from .services import (
    BookingError,
    check_public_unlocked,
    validate_token,
)


def _render_state(request, link, alert_message=None, alert_level="info", window_form=None):
    availability = AvailabilityDay.objects.filter(date=link.date).first()
    windows = StudentAvailabilityWindow.objects.filter(student=link.student, date=link.date).order_by("priority", "start_time")
    form = window_form or StudentAvailabilityWindowForm(initial={"date": link.date, "priority": 1})
    context = {
        "token": link.token,
        "link": link,
        "availability": availability,
        "availability_windows": windows,
        "window_form": form,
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
    windows = StudentAvailabilityWindow.objects.filter(student=link.student, date=link.date).order_by("priority", "start_time")
    form = StudentAvailabilityWindowForm(initial={"date": link.date, "priority": 1})
    return render(
        request,
        "public/book.html",
        {
            "token": token,
            "link": link,
            "availability": availability,
            "availability_windows": windows,
            "window_form": form,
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
def availability_add(request, token):
    try:
        link = validate_token(token)
    except BookingError as exc:
        return HttpResponseForbidden(str(exc))
    if not check_public_unlocked(request, token):
        return HttpResponseForbidden("Zugangscode benötigt")
    form = StudentAvailabilityWindowForm(request.POST)
    form.instance.student = link.student
    form.instance.date = link.date
    if form.is_valid():
        form.save()
        messages.success(request, "Zeitraum gespeichert.")
        return _render_state(request, link, alert_message="Zeitraum gespeichert.", alert_level="success")
    return _render_state(request, link, alert_message="Bitte korrigieren.", alert_level="danger", window_form=form)


@require_POST
def availability_delete(request, token, pk):
    try:
        link = validate_token(token)
    except BookingError as exc:
        return HttpResponseForbidden(str(exc))
    if not check_public_unlocked(request, token):
        return HttpResponseForbidden("Zugangscode benötigt")
    window = StudentAvailabilityWindow.objects.filter(pk=pk, student=link.student, date=link.date).first()
    if window:
        window.delete()
        messages.success(request, "Zeitraum entfernt.")
        return _render_state(request, link, alert_message="Zeitraum entfernt.", alert_level="success")
    return _render_state(request, link, alert_message="Zeitraum nicht gefunden.", alert_level="danger")
