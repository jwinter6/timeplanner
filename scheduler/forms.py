from django import forms
from django.utils import timezone
from .models import AvailabilityDay, BookingLink, Student


class StudentForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Passwort",
        widget=forms.PasswordInput,
        help_text="Zugangscode für den Schüler",
    )
    password2 = forms.CharField(label="Passwort bestätigen", widget=forms.PasswordInput)

    class Meta:
        model = Student
        fields = ["name", "email", "phone", "notes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["password1"].required = False
            self.fields["password2"].required = False
            self.fields["password1"].help_text = "Leer lassen um das bestehende Passwort zu behalten"

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 or p2:
            if p1 != p2:
                raise forms.ValidationError("Passwörter müssen übereinstimmen")
        elif not self.instance.pk:
            raise forms.ValidationError("Passwort ist erforderlich")
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        p1 = self.cleaned_data.get("password1")
        if p1:
            instance.set_booking_password(p1)
        if commit:
            instance.save()
        return instance


class AvailabilityDayForm(forms.ModelForm):
    class Meta:
        model = AvailabilityDay
        fields = ["date", "start_time", "end_time", "slot_minutes", "buffer_minutes"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
        }


class BookingLinkForm(forms.ModelForm):
    class Meta:
        model = BookingLink
        fields = ["date", "is_single_use", "expires_at"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "expires_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def clean_expires_at(self):
        expires_at = self.cleaned_data.get("expires_at")
        if expires_at and expires_at < timezone.now():
            raise forms.ValidationError("Ablaufdatum muss in der Zukunft liegen")
        return expires_at
