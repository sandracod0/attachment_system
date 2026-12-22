from django import forms

from accounts.models import Programme
from core.forms import BootstrapFormMixin


class AnnouncementForm(BootstrapFormMixin, forms.Form):
    """An announcement is sent as a notification (and email) to everyone in the audience."""

    AUDIENCES = [
        ("students", "All active students"),
        ("placed", "Students with a confirmed placement"),
        ("supervisors", "All academic and industry supervisors"),
        ("everyone", "All students and supervisors"),
    ]
    audience = forms.ChoiceField(choices=AUDIENCES)
    programme = forms.ModelChoiceField(
        queryset=Programme.objects.filter(is_active=True), required=False, empty_label="All programmes",
        help_text="Optional. Limits a student audience to one programme.")
    message = forms.CharField(max_length=230, widget=forms.Textarea(attrs={"rows": 3}),
                              help_text="Up to 230 characters. Recipients also get it by email.")
