from datetime import date as date_cls, datetime, time, timedelta
import calendar
import io
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from django.http import HttpResponse

from .forms import AvailabilityDayForm, BookingLinkForm, StudentForm
from .models import AvailabilityDay, Booking, BookingLink, Student, StudentAvailabilityWindow
from .services import create_token, generate_schedule_suggestions


def _build_start_options(selected_date, availability, lesson_minutes):
    start_dt = datetime.combine(selected_date, availability.start_time)
    end_dt = datetime.combine(selected_date, availability.end_time)
    options = []
    cursor = start_dt
    while True:
        candidate_end = cursor + timedelta(minutes=lesson_minutes)
        if candidate_end > end_dt:
            break
        options.append(cursor.strftime("%H:%M"))
        cursor += timedelta(minutes=availability.slot_minutes)
    return options


def _build_allowed_start_times(selected_date, availability, windows, lesson_minutes):
    if not availability or not windows:
        return []
    allowed = set()
    availability_start = datetime.combine(selected_date, availability.start_time)
    availability_end = datetime.combine(selected_date, availability.end_time)
    for window in windows:
        window_start = datetime.combine(selected_date, window.start_time)
        window_end = datetime.combine(selected_date, window.end_time)
        cursor = window_start
        while True:
            candidate_end = cursor + timedelta(minutes=lesson_minutes)
            if candidate_end > window_end:
                break
            if cursor >= availability_start and candidate_end <= availability_end:
                allowed.add(cursor.strftime("%H:%M"))
            cursor += timedelta(minutes=availability.slot_minutes)
    return sorted(allowed)


def _build_timeline_slots(selected_date, availability, bookings):
    if not availability:
        return []
    start_dt = datetime.combine(selected_date, availability.start_time)
    end_dt = datetime.combine(selected_date, availability.end_time)
    slots = []
    cursor = start_dt
    booking_map = {b.start_time.strftime("%H:%M"): b for b in bookings}
    while True:
        if cursor + timedelta(minutes=availability.slot_minutes) > end_dt:
            break
        time_label = cursor.strftime("%H:%M")
        slots.append({"time": time_label, "booking": booking_map.get(time_label)})
        cursor += timedelta(minutes=availability.slot_minutes)
    return slots


def _build_day_context(request, selected_date, availability=None, availability_form=None):
    availability = availability or AvailabilityDay.objects.filter(date=selected_date).first()
    availability_form = availability_form or AvailabilityDayForm(instance=availability, initial={"date": selected_date})
    students = list(Student.objects.order_by("name"))
    windows = list(StudentAvailabilityWindow.objects.filter(date=selected_date).select_related("student"))
    windows_by_student = {}
    for window in windows:
        windows_by_student.setdefault(window.student_id, []).append(window)
    for window_list in windows_by_student.values():
        window_list.sort(key=lambda w: (w.priority, w.start_time))
    students_with_windows = [s for s in students if s.id in windows_by_student]
    missing_students = [s for s in students if s.id not in windows_by_student]
    bookings = Booking.objects.filter(date=selected_date, canceled_at__isnull=True).select_related("student").order_by("start_time")
    suggestions = generate_schedule_suggestions(availability, students, windows) if availability else []
    booking_rows = []
    if availability:
        for booking in bookings:
            windows_for_student = windows_by_student.get(booking.student_id, [])
            allowed_times = _build_allowed_start_times(selected_date, availability, windows_for_student, booking.student.lesson_minutes)
            booking_rows.append(
                {
                    "booking": booking,
                    "options": allowed_times,
                }
            )
    timeline_slots = _build_timeline_slots(selected_date, availability, bookings)
    link_qs = BookingLink.objects.filter(date=selected_date).select_related("student").order_by("-created_at")
    link_map = {}
    for link in link_qs:
        if link.student_id not in link_map:
            link_map[link.student_id] = link
    link_rows = []
    for student in students:
        link = link_map.get(student.id)
        link_rows.append(
            {
                "student": student,
                "link": link,
                "link_url": request.build_absolute_uri(reverse("public_book_home", args=[link.token])) if link else "",
            }
        )
    student_window_rows = []
    for student in students:
        student_window_rows.append(
            {
                "student": student,
                "windows": windows_by_student.get(student.id, []),
            }
        )
    month_availability = set(
        AvailabilityDay.objects.filter(date__year=selected_date.year, date__month=selected_date.month).values_list("date", flat=True)
    )
    window_counts = {
        row["date"]: row["count"]
        for row in StudentAvailabilityWindow.objects.filter(date__year=selected_date.year, date__month=selected_date.month)
        .values("date")
        .annotate(count=Count("student", distinct=True))
    }
    cal = calendar.Calendar(firstweekday=0)
    calendar_weeks = []
    for week in cal.monthdatescalendar(selected_date.year, selected_date.month):
        week_cells = []
        for day in week:
            week_cells.append(
                {
                    "date": day,
                    "in_month": day.month == selected_date.month,
                    "is_selected": day == selected_date,
                    "is_today": day == date_cls.today(),
                    "has_availability": day in month_availability,
                    "window_count": window_counts.get(day, 0),
                }
            )
        calendar_weeks.append(week_cells)
    return {
        "date": selected_date,
        "availability_form": availability_form,
        "availability": availability,
        "students_total": len(students),
        "students_with_windows": students_with_windows,
        "missing_students": missing_students,
        "bookings": bookings,
        "booking_rows": booking_rows,
        "suggestions": suggestions,
        "link_rows": link_rows,
        "student_window_rows": student_window_rows,
        "timeline_slots": timeline_slots,
        "calendar_weeks": calendar_weeks,
    }


@login_required
def dashboard(request):
    date_param = request.GET.get("date")
    selected_date = date_cls.fromisoformat(date_param) if date_param else date_cls.today()
    return render(request, "admin/dashboard.html", _build_day_context(request, selected_date))


@login_required
def save_availability(request):
    if request.method != "POST":
        return redirect("dashboard")
    form_date = request.POST.get("date")
    instance = AvailabilityDay.objects.filter(date=form_date).first() if form_date else None
    form = AvailabilityDayForm(request.POST, instance=instance)
    if form.is_valid():
        availability = form.save()
        messages.success(request, "Verfügbarkeit gespeichert.")
        return render(
            request,
            "admin/partials/_day_summary.html",
            _build_day_context(request, availability.date, availability=availability, availability_form=AvailabilityDayForm(instance=availability)),
        )
    messages.error(request, "Bitte korrigieren.")
    return render(
        request,
        "admin/partials/_day_summary.html",
        _build_day_context(request, date_cls.fromisoformat(form_date) if form_date else date_cls.today(), availability=instance, availability_form=form),
    )


@login_required
def apply_suggestion(request):
    if request.method != "POST":
        return redirect("dashboard")
    date_param = request.POST.get("date")
    index_param = request.POST.get("suggestion_index")
    if not date_param or index_param is None:
        return redirect("dashboard")
    selected_date = date_cls.fromisoformat(date_param)
    availability = AvailabilityDay.objects.filter(date=selected_date).first()
    if not availability:
        messages.error(request, "Keine Verfügbarkeit für diesen Tag.")
        return render(request, "admin/partials/_day_summary.html", _build_day_context(request, selected_date))
    students = list(Student.objects.order_by("name"))
    windows = list(StudentAvailabilityWindow.objects.filter(date=selected_date).select_related("student"))
    suggestions = generate_schedule_suggestions(availability, students, windows)
    try:
        suggestion = suggestions[int(index_param)]
    except (IndexError, ValueError):
        messages.error(request, "Vorschlag nicht gefunden.")
        return render(request, "admin/partials/_day_summary.html", _build_day_context(request, selected_date))
    Booking.objects.filter(date=selected_date, canceled_at__isnull=True).update(canceled_at=timezone.now())
    for entry in suggestion["entries"]:
        Booking.objects.create(
            student=entry["student"],
            date=selected_date,
            start_time=entry["start_dt"].time(),
            end_time=entry["end_dt"].time(),
        )
    messages.success(request, "Vorschlag übernommen.")
    return render(request, "admin/partials/_day_summary.html", _build_day_context(request, selected_date))


@login_required
def update_booking_time(request, pk):
    if request.method != "POST":
        return redirect("dashboard")
    booking = get_object_or_404(Booking, pk=pk)
    availability = AvailabilityDay.objects.filter(date=booking.date).first()
    if not availability:
        messages.error(request, "Keine Verfügbarkeit für diesen Tag.")
        return render(request, "admin/partials/_day_summary.html", _build_day_context(request, booking.date))
    start_time = request.POST.get("start_time")
    if not start_time:
        messages.error(request, "Startzeit fehlt.")
        return render(request, "admin/partials/_day_summary.html", _build_day_context(request, booking.date))
    new_start = datetime.strptime(start_time, "%H:%M").time()
    new_start_dt = datetime.combine(booking.date, new_start)
    new_end_dt = new_start_dt + timedelta(minutes=booking.student.lesson_minutes)
    availability_start = datetime.combine(booking.date, availability.start_time)
    availability_end = datetime.combine(booking.date, availability.end_time)
    if new_start_dt < availability_start or new_end_dt > availability_end:
        messages.error(request, "Startzeit liegt außerhalb der Verfügbarkeit.")
        return render(request, "admin/partials/_day_summary.html", _build_day_context(request, booking.date))
    conflicts = Booking.objects.filter(date=booking.date, canceled_at__isnull=True).exclude(pk=booking.pk)
    for other in conflicts:
        other_start = datetime.combine(booking.date, other.start_time)
        other_end = datetime.combine(booking.date, other.end_time) + timedelta(minutes=availability.buffer_minutes)
        if new_start_dt < other_end and new_end_dt > other_start:
            messages.error(request, "Der Termin überschneidet sich mit einem anderen.")
            return render(request, "admin/partials/_day_summary.html", _build_day_context(request, booking.date))
    booking.start_time = new_start
    booking.end_time = new_end_dt.time()
    booking.save(update_fields=["start_time", "end_time"])
    messages.success(request, "Termin aktualisiert.")
    return render(request, "admin/partials/_day_summary.html", _build_day_context(request, booking.date))


@login_required
def create_day_links(request):
    if request.method != "POST":
        return redirect("dashboard")
    date_param = request.POST.get("date")
    if not date_param:
        return redirect("dashboard")
    selected_date = date_cls.fromisoformat(date_param)
    student_ids = request.POST.getlist("student_ids")
    if not student_ids:
        messages.error(request, "Bitte mindestens einen Schüler auswählen.")
        return render(request, "admin/partials/_day_summary.html", _build_day_context(request, selected_date))
    expires_at = datetime.combine(selected_date, time(0, 0)) + timedelta(hours=12)
    expires_at = timezone.make_aware(expires_at, timezone.get_current_timezone())
    for student_id in student_ids:
        student = Student.objects.filter(pk=student_id).first()
        if not student:
            continue
        BookingLink.objects.create(
            student=student,
            date=selected_date,
            token=create_token(),
            expires_at=expires_at,
        )
    messages.success(request, "Links erstellt.")
    return render(request, "admin/partials/_day_summary.html", _build_day_context(request, selected_date))


@login_required
def download_day_plan_pdf(request):
    date_param = request.GET.get("date")
    if not date_param:
        return redirect("dashboard")
    selected_date = date_cls.fromisoformat(date_param)
    bookings = Booking.objects.filter(date=selected_date, canceled_at__isnull=True).select_related("student").order_by("start_time")
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="Tagesplan",
        author="Timeplanner",
    )
    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph(f"Tagesplan {selected_date}", styles["Title"]))
    story.append(Spacer(1, 8 * mm))
    data = [["Start", "Ende", "Schueler", "Dauer (Min.)"]]
    for booking in bookings:
        data.append(
            [
                booking.start_time.strftime("%H:%M"),
                booking.end_time.strftime("%H:%M"),
                booking.student.name,
                str(booking.student.lesson_minutes),
            ]
        )
    if len(data) == 1:
        data.append(["-", "-", "Keine Termine eingetragen", "-"])
    table = Table(data, colWidths=[30 * mm, 30 * mm, 90 * mm, 30 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    buffer.seek(0)
    response = HttpResponse(buffer.read(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename=\"tagesplan-{selected_date}.pdf\"'
    return response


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
