from datetime import date, time
from django.test import TestCase

from scheduler.models import AvailabilityDay, Booking, Student
from scheduler.services import generate_slots


class SlotGenerationTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(name="Anna", email="a@example.com", booking_password_hash="hash")

    def test_buffer_minutes_respected(self):
        availability = AvailabilityDay.objects.create(
            date=date.today(),
            start_time=time(9, 0),
            end_time=time(10, 0),
            slot_minutes=20,
            buffer_minutes=10,
        )
        slots = generate_slots(availability)
        self.assertEqual(len(slots), 2)
        self.assertEqual(slots[0].start, "09:00")
        self.assertEqual(slots[1].start, "09:30")

    def test_booked_slot_marked(self):
        availability = AvailabilityDay.objects.create(
            date=date.today(),
            start_time=time(9, 0),
            end_time=time(9, 30),
            slot_minutes=30,
            buffer_minutes=0,
        )
        Booking.objects.create(student=self.student, date=availability.date, start_time=time(9, 0), end_time=time(9, 30))
        slots = generate_slots(availability)
        self.assertTrue(slots[0].is_booked)
