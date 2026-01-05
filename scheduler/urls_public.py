from django.urls import path
from . import views_public

urlpatterns = [
    path("<str:token>/", views_public.book_home, name="public_book_home"),
    path("<str:token>/unlock/", views_public.unlock, name="public_unlock"),
    path("<str:token>/slots/", views_public.slots_partial, name="public_slots"),
    path("<str:token>/book/", views_public.book_slot, name="public_book"),
    path("<str:token>/cancel/", views_public.cancel_booking, name="public_cancel"),
]
