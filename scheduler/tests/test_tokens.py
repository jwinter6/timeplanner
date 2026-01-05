from datetime import date, timedelta
from django.test import TestCase
from django.utils import timezone

from scheduler.models import AvailabilityDay, BookingLink, Student
from scheduler.services import BookingError, validate_token


class TokenTests(TestCase):
    def setUp(self):
        self.student = Student.objects.create(name="Tom", email="t@example.com", booking_password_hash="hash")

    def test_expired_token_denied(self):
        link = BookingLink.objects.create(student=self.student, date=date.today(), token="abc", expires_at=timezone.now() - timedelta(days=1))
        with self.assertRaises(BookingError):
            validate_token(link.token)

    def test_single_use_consumed_after_booking(self):
        link = BookingLink.objects.create(student=self.student, date=date.today(), token="abc2", is_single_use=True)
        link.consume()
        with self.assertRaises(BookingError):
            validate_token(link.token)
