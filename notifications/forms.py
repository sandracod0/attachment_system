from django import forms

from accounts.models import Programme
from core.forms import BootstrapFormMixin

from .models import Announcement


class AnnouncementForm(BootstrapFormMixin, forms.Form):
    """An announcement: recipients get a notification with the title, which opens the full message."""

    audience = forms.ChoiceField(choices=Announcement.AUDIENCES)
    programme = forms.ModelChoiceField(
        queryset=Programme.objects.filter(is_active=True), required=False, empty_label="All programmes",
        help_text="Optional. Limits a student audience to one programme.")
    title = forms.CharField(max_length=150, help_text="Short, e.g. Logbook deadline for week 6.")
    body = forms.CharField(
        label="Message", max_length=10000, widget=forms.Textarea(attrs={"rows": 10}),
        help_text="As long as you need. New lines are kept, and **text between double stars** is shown in bold. "
                  "Recipients also get the full message by email.")
