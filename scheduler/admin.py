from django.contrib import admin
from .models import AvailabilityDay, Booking, BookingLink, Student, StudentAvailabilityWindow


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "phone", "created_at")


@admin.register(AvailabilityDay)
class AvailabilityDayAdmin(admin.ModelAdmin):
    list_display = ("date", "start_time", "end_time", "slot_minutes", "buffer_minutes")


@admin.register(BookingLink)
class BookingLinkAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "token", "is_single_use", "expires_at", "use_count")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "start_time", "end_time", "canceled_at")


@admin.register(StudentAvailabilityWindow)
class StudentAvailabilityWindowAdmin(admin.ModelAdmin):
    list_display = ("student", "date", "start_time", "end_time", "priority", "created_at")
