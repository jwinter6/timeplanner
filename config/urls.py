from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from . import views
from scheduler import urls_admin, urls_public

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include(urls_admin)),
    path("book/", include(urls_public)),
    path("", RedirectView.as_view(url="/dashboard/", permanent=False)),
]

handler404 = views.landing_404
