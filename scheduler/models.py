from datetime import datetime
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Student(models.Model):
    name = models.CharField(max_length=255)
    email = models.EmailField()
    phone = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True)
    lesson_minutes = models.PositiveIntegerField(default=30)
    booking_password_hash = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    def set_booking_password(self, raw_password: str):
        self.booking_password_hash = make_password(raw_password)

    def check_booking_password(self, raw_password: str) -> bool:
        return check_password(raw_password, self.booking_password_hash)


class AvailabilityDay(models.Model):
    date = models.DateField(unique=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveIntegerField()
    buffer_minutes = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return f"Availability {self.date}"

    def clean(self):
        if self.start_time >= self.end_time:
            raise ValidationError("Startzeit muss vor Endzeit liegen")


class BookingLink(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="links")
    date = models.DateField()
    token = models.CharField(max_length=255, unique=True)
    is_single_use = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]

    def is_expired(self) -> bool:
        if self.expires_at and timezone.now() > self.expires_at:
            return True
        return False

    def consume(self):
        self.use_count += 1
        if self.is_single_use:
            self.consumed_at = timezone.now()
        self.save(update_fields=["use_count", "consumed_at"])

    def __str__(self):
        return f"Link for {self.student.name} on {self.date}"


class Booking(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="bookings")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    canceled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "date"],
                condition=Q(canceled_at__isnull=True),
                name="uniq_active_booking_per_student_day",
            ),
            models.UniqueConstraint(
                fields=["date", "start_time"],
                condition=Q(canceled_at__isnull=True),
                name="uniq_active_booking_per_day_start",
            ),
        ]

    def __str__(self):
        return f"{self.student} {self.date} {self.start_time}"

    @property
    def is_active(self):
        return self.canceled_at is None

    def cancel(self, hard_delete: bool = False):
        if hard_delete:
            self.delete()
        else:
            self.canceled_at = timezone.now()
            self.save(update_fields=["canceled_at"])


class StudentAvailabilityWindow(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="availability_windows")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    priority = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "priority", "start_time"]

    def __str__(self):
        return f"{self.student} {self.date} {self.start_time}-{self.end_time} (P{self.priority})"

    def clean(self):
        if self.start_time >= self.end_time:
            raise ValidationError("Startzeit muss vor Endzeit liegen")
        duration_minutes = int((datetime.combine(self.date, self.end_time) - datetime.combine(self.date, self.start_time)).total_seconds() / 60)
        if duration_minutes < self.student.lesson_minutes:
            raise ValidationError("Der Zeitraum ist kürzer als die Unterrichtsdauer")
        availability = AvailabilityDay.objects.filter(date=self.date).first()
        if availability:
            if self.start_time < availability.start_time or self.end_time > availability.end_time:
                raise ValidationError("Zeitraum liegt außerhalb der Verfügbarkeit des Musikers")
