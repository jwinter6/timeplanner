from django.urls import path
from . import views_public

urlpatterns = [
    path("<str:token>/", views_public.book_home, name="public_book_home"),
    path("<str:token>/unlock/", views_public.unlock, name="public_unlock"),
    path("<str:token>/refresh/", views_public.slots_partial, name="public_refresh"),
    path("<str:token>/availability/add/", views_public.availability_add, name="public_availability_add"),
    path("<str:token>/availability/<int:pk>/delete/", views_public.availability_delete, name="public_availability_delete"),
]
