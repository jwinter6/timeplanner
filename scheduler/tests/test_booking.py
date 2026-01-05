from datetime import date, time
from django.db import IntegrityError
from django.test import TestCase

from scheduler.models import AvailabilityDay, Booking, Student
from scheduler.services import BookingError, book_slot_atomic, cancel_booking_atomic


class BookingRulesTests(TestCase):
    def setUp(self):
        self.student = Student(name="Mia", email="m@example.com")
        self.student.set_booking_password("pw")
        self.student.save()
        self.availability = AvailabilityDay.objects.create(
            date=date.today(),
            start_time=time(9, 0),
            end_time=time(10, 0),
            slot_minutes=30,
            buffer_minutes=0,
        )

    def test_only_one_active_booking_per_student_per_day(self):
        book_slot_atomic(self.student, self.availability.date, "09:00", self.availability)
        with self.assertRaises(BookingError):
            book_slot_atomic(self.student, self.availability.date, "09:30", self.availability)

    def test_slot_conflict_prevented(self):
        other = Student(name="Leo", email="leo@example.com")
        other.set_booking_password("pw")
        other.save()
        book_slot_atomic(self.student, self.availability.date, "09:00", self.availability)
        with self.assertRaises(BookingError):
            book_slot_atomic(other, self.availability.date, "09:00", self.availability)

    def test_cancel_allows_new_booking(self):
        book_slot_atomic(self.student, self.availability.date, "09:00", self.availability)
        cancel_booking_atomic(self.student, self.availability.date)
        book_slot_atomic(self.student, self.availability.date, "09:00", self.availability)
