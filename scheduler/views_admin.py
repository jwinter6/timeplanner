from datetime import date as date_cls
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import AvailabilityDayForm, BookingLinkForm, StudentForm
from .models import AvailabilityDay, Booking, BookingLink, Student
from .services import create_token, generate_slots


@login_required
def dashboard(request):
    date_param = request.GET.get("date")
    selected_date = date_cls.fromisoformat(date_param) if date_param else date_cls.today()
    availability = AvailabilityDay.objects.filter(date=selected_date).first()
    availability_form = AvailabilityDayForm(instance=availability, initial={"date": selected_date})
    bookings = Booking.objects.filter(date=selected_date).order_by("start_time")
    slots = generate_slots(availability) if availability else []
    return render(
        request,
        "admin/dashboard.html",
        {
            "date": selected_date,
            "availability_form": availability_form,
            "availability": availability,
            "bookings": bookings,
            "slots": slots,
        },
    )


@login_required
def save_availability(request):
    date_param = request.GET.get("date")
    if request.method != "POST" or not date_param:
        return redirect("dashboard")
    instance = AvailabilityDay.objects.filter(date=date_param).first()
    form = AvailabilityDayForm(request.POST, instance=instance)
    if form.is_valid():
        availability = form.save()
        messages.success(request, "Verfügbarkeit gespeichert.")
        bookings = Booking.objects.filter(date=availability.date)
        slots = generate_slots(availability)
        return render(
            request,
            "admin/partials/_day_summary.html",
            {
                "availability_form": AvailabilityDayForm(instance=availability),
                "availability": availability,
                "bookings": bookings,
                "slots": slots,
                "date": availability.date,
            },
        )
    messages.error(request, "Bitte korrigieren.")
    return render(
        request,
        "admin/partials/_day_summary.html",
        {
            "availability_form": form,
            "availability": instance,
            "bookings": Booking.objects.filter(date=date_param),
            "slots": generate_slots(instance) if instance else [],
            "date": date_param,
        },
    )


@login_required
def students_list(request):
    students = Student.objects.order_by("name")
    return render(request, "admin/students_list.html", {"students": students})


@login_required
def student_create(request):
    if request.method == "POST":
        form = StudentForm(request.POST)
        if form.is_valid():
            student = form.save()
            messages.success(request, "Schüler angelegt.")
            return redirect("student_detail", pk=student.pk)
    else:
        form = StudentForm()
    return render(request, "admin/student_form.html", {"form": form, "title": "Neuer Schüler"})


@login_required
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == "POST":
        form = StudentForm(request.POST, instance=student)
        if form.is_valid():
            form.save()
            messages.success(request, "Schüler aktualisiert.")
            return redirect("student_detail", pk=student.pk)
    else:
        form = StudentForm(instance=student)
    return render(request, "admin/student_form.html", {"form": form, "title": "Schüler bearbeiten"})


@login_required
def student_detail(request, pk):
    student = get_object_or_404(Student, pk=pk)
    links = [
        {
            "obj": link,
            "url": request.build_absolute_uri(reverse("public_book_home", args=[link.token])),
        }
        for link in student.links.all()
    ]
    bookings = student.bookings.order_by("-date")
    return render(request, "admin/student_detail.html", {"student": student, "links": links, "bookings": bookings})


@login_required
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == "POST":
        student.delete()
        messages.success(request, "Schüler gelöscht.")
        return redirect("students_list")
    return render(request, "admin/student_detail.html", {"student": student})


@login_required
def link_create(request, pk):
    student = get_object_or_404(Student, pk=pk)
    link_url = None
    if request.method == "POST":
        form = BookingLinkForm(request.POST)
        if form.is_valid():
            link: BookingLink = form.save(commit=False)
            link.student = student
            link.token = create_token()
            link.save()
            messages.success(request, "Link erstellt.")
            link_url = request.build_absolute_uri(reverse("public_book_home", args=[link.token]))
            return render(request, "admin/link_create.html", {"form": BookingLinkForm(), "student": student, "link": link, "link_url": link_url})
    else:
        form = BookingLinkForm()
    return render(request, "admin/link_create.html", {"form": form, "student": student, "link_url": link_url})
