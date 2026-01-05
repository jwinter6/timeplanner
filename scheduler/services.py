import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List

from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.timezone import make_aware

from .models import AvailabilityDay, Booking, BookingLink, Student


@dataclass
class Slot:
    start: str
    end: str
    is_booked: bool


class BookingError(Exception):
    pass


def generate_slots(availability: AvailabilityDay) -> List[Slot]:
    slots: List[Slot] = []
    bookings = {
        (b.start_time.strftime("%H:%M")): b for b in Booking.objects.filter(date=availability.date, canceled_at__isnull=True)
    }
    start_dt = datetime.combine(availability.date, availability.start_time)
    end_dt = datetime.combine(availability.date, availability.end_time)
    cursor = start_dt
    while True:
        slot_end = cursor + timedelta(minutes=availability.slot_minutes)
        if slot_end > end_dt:
            break
        start_str = cursor.strftime("%H:%M")
        end_str = slot_end.strftime("%H:%M")
        is_booked = start_str in bookings
        slots.append(Slot(start=start_str, end=end_str, is_booked=is_booked))
        cursor = slot_end + timedelta(minutes=availability.buffer_minutes)
    return slots


def validate_token(token: str) -> BookingLink:
    try:
        link = BookingLink.objects.select_related("student").get(token=token)
    except BookingLink.DoesNotExist as exc:
        raise BookingError("Ungültiger Link") from exc
    if link.is_expired():
        raise BookingError("Link ist abgelaufen")
    if link.is_single_use and link.consumed_at:
        raise BookingError("Link wurde bereits verwendet")
    return link


def check_public_unlocked(request: HttpRequest, token: str) -> bool:
    return bool(request.session.get(f"book_auth:{token}", False))


def book_slot_atomic(student: Student, date, start_time: str, availability: AvailabilityDay) -> Booking:
    slot_start = datetime.combine(date, datetime.strptime(start_time, "%H:%M").time())
    slot_end = slot_start + timedelta(minutes=availability.slot_minutes)
    with transaction.atomic():
        existing = Booking.objects.filter(student=student, date=date, canceled_at__isnull=True).select_for_update()
        if existing.exists():
            raise BookingError("Du hast an diesem Tag bereits eine Buchung.")
        conflict = Booking.objects.filter(date=date, start_time=slot_start.time(), canceled_at__isnull=True).select_for_update()
        if conflict.exists():
            raise BookingError("Dieser Slot ist bereits belegt.")
        booking = Booking.objects.create(
            student=student,
            date=date,
            start_time=slot_start.time(),
            end_time=slot_end.time(),
        )
    return booking


def cancel_booking_atomic(student: Student, date, hard_delete: bool = False):
    with transaction.atomic():
        try:
            booking = Booking.objects.select_for_update().get(student=student, date=date, canceled_at__isnull=True)
        except Booking.DoesNotExist:
            raise BookingError("Keine aktive Buchung gefunden.")
        booking.cancel(hard_delete=hard_delete)
        return booking


def create_token() -> str:
    return secrets.token_urlsafe(32)
