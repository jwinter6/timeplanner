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


def iter_start_times(start_dt: datetime, end_dt: datetime, duration_minutes: int, step_minutes: int, prefer_latest: bool = False):
    latest_start = end_dt - timedelta(minutes=duration_minutes)
    if latest_start < start_dt:
        return []
    times = []
    cursor = start_dt
    while cursor <= latest_start:
        times.append(cursor)
        cursor += timedelta(minutes=step_minutes)
    if prefer_latest:
        times.reverse()
    return times


def _build_assignments(availability, ordered_students, windows_by_student, prefer_latest=False):
    assignments = []
    availability_start = datetime.combine(availability.date, availability.start_time)
    availability_end = datetime.combine(availability.date, availability.end_time)
    for student in ordered_students:
        assigned = False
        lesson_minutes = student.lesson_minutes
        for window in windows_by_student.get(student.id, []):
            window_start = datetime.combine(window.date, window.start_time)
            window_end = datetime.combine(window.date, window.end_time)
            start_options = iter_start_times(window_start, window_end, lesson_minutes, availability.slot_minutes, prefer_latest=prefer_latest)
            for candidate in start_options:
                candidate_end = candidate + timedelta(minutes=lesson_minutes)
                if candidate < availability_start or candidate_end > availability_end:
                    continue
                conflict = False
                for existing in assignments:
                    existing_end = existing["end_dt"] + timedelta(minutes=availability.buffer_minutes)
                    if candidate < existing_end and candidate_end > existing["start_dt"]:
                        conflict = True
                        break
                if conflict:
                    continue
                assignments.append(
                    {
                        "student": student,
                        "start_dt": candidate,
                        "end_dt": candidate_end,
                        "priority": window.priority,
                        "window": window,
                    }
                )
                assigned = True
                break
            if assigned:
                break
    assignments.sort(key=lambda a: a["start_dt"])
    return assignments


def generate_schedule_suggestions(availability: AvailabilityDay, students: List[Student], windows, max_suggestions: int = 5):
    if not availability:
        return []
    windows_by_student = {}
    for window in windows:
        windows_by_student.setdefault(window.student_id, []).append(window)
    for window_list in windows_by_student.values():
        window_list.sort(key=lambda w: (w.priority, w.start_time))

    def student_key_min_priority(student):
        prefs = windows_by_student.get(student.id, [])
        return min((p.priority for p in prefs), default=99)

    def student_key_earliest_window_end(student):
        prefs = windows_by_student.get(student.id, [])
        if not prefs:
            return datetime.max.time()
        return min((p.end_time for p in prefs))

    def student_key_shortest_window(student):
        prefs = windows_by_student.get(student.id, [])
        if not prefs:
            return 999999
        return min(
            int(
                (
                    datetime.combine(p.date, p.end_time) - datetime.combine(p.date, p.start_time)
                ).total_seconds()
                / 60
            )
            for p in prefs
        )

    sort_variants = [
        ("Prioritäten zuerst", lambda s: (student_key_min_priority(s), student_key_earliest_window_end(s), s.name.lower()), False),
        ("Engste Fenster zuerst", lambda s: (student_key_shortest_window(s), student_key_min_priority(s), s.name.lower()), False),
        ("Lange Termine zuerst", lambda s: (-s.lesson_minutes, student_key_min_priority(s), s.name.lower()), False),
        ("Späte Starts bevorzugt", lambda s: (student_key_min_priority(s), s.name.lower()), True),
        ("Alphabetisch", lambda s: (s.name.lower(),), False),
    ]

    suggestions = []
    for title, sort_key, prefer_latest in sort_variants:
        ordered = [s for s in students if s.id in windows_by_student]
        ordered.sort(key=sort_key)
        assignments = _build_assignments(availability, ordered, windows_by_student, prefer_latest=prefer_latest)
        unassigned = [s for s in students if s.id in windows_by_student and s not in [a["student"] for a in assignments]]
        suggestions.append(
            {
                "title": title,
                "entries": assignments,
                "unassigned": unassigned,
            }
        )
        if len(suggestions) >= max_suggestions:
            break
    if len(suggestions) < max_suggestions:
        ordered = [s for s in students if s.id in windows_by_student]
        ordered.sort(key=lambda s: (student_key_min_priority(s), student_key_shortest_window(s), s.name.lower()))
        assignments_early = _build_assignments(availability, ordered, windows_by_student, prefer_latest=False)
        assignments_late = _build_assignments(availability, ordered, windows_by_student, prefer_latest=True)
        def _span(assignments):
            if not assignments:
                return timedelta.max
            return max(a["end_dt"] for a in assignments) - min(a["start_dt"] for a in assignments)
        best = assignments_early if _span(assignments_early) <= _span(assignments_late) else assignments_late
        unassigned = [s for s in students if s.id in windows_by_student and s not in [a["student"] for a in best]]
        suggestions.append(
            {
                "title": "Minimaler Zeitaufwand",
                "entries": best,
                "unassigned": unassigned,
            }
        )
    return suggestions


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
