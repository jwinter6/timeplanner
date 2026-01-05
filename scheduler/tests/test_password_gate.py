from datetime import date, time
from django.test import TestCase
from django.urls import reverse

from scheduler.models import AvailabilityDay, BookingLink, Student


class PasswordGateTests(TestCase):
    def setUp(self):
        self.student = Student(name="Lena", email="l@example.com")
        self.student.set_booking_password("secret")
        self.student.save()
        self.link = BookingLink.objects.create(student=self.student, date=date.today(), token="tok")
        AvailabilityDay.objects.create(date=self.link.date, start_time=time(9, 0), end_time=time(10, 0), slot_minutes=30, buffer_minutes=0)

    def test_access_without_unlock_forbidden(self):
        url = reverse("public_slots", args=[self.link.token])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)

    def test_wrong_password_denied(self):
        url = reverse("public_unlock", args=[self.link.token])
        response = self.client.post(url, {"password": "wrong"})
        self.assertContains(response, "Falscher Zugangscode")

    def test_correct_password_unlocks(self):
        url = reverse("public_unlock", args=[self.link.token])
        response = self.client.post(url, {"password": "secret"})
        self.assertContains(response, "Freigeschaltet")
        slots_url = reverse("public_slots", args=[self.link.token])
        response = self.client.get(slots_url)
        self.assertEqual(response.status_code, 200)
