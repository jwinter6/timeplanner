from django.urls import path
from django.contrib.auth import views as auth_views
from . import views_admin

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="auth/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/", views_admin.dashboard, name="dashboard"),
    path("students/", views_admin.students_list, name="students_list"),
    path("students/new/", views_admin.student_create, name="student_create"),
    path("students/<int:pk>/", views_admin.student_detail, name="student_detail"),
    path("students/<int:pk>/edit/", views_admin.student_edit, name="student_edit"),
    path("students/<int:pk>/delete/", views_admin.student_delete, name="student_delete"),
    path("students/<int:pk>/links/create/", views_admin.link_create, name="link_create"),
    path("availability/save/", views_admin.save_availability, name="admin_availability_save"),
    path("schedule/apply/", views_admin.apply_suggestion, name="admin_apply_suggestion"),
    path("bookings/<int:pk>/update/", views_admin.update_booking_time, name="admin_update_booking_time"),
    path("links/create/", views_admin.create_day_links, name="admin_create_day_links"),
    path("plan/pdf/", views_admin.download_day_plan_pdf, name="admin_day_plan_pdf"),
]
