"""Shared form helpers."""

from django import forms

from .models import SystemSettings


class BootstrapFormMixin:
    """
    Adds Bootstrap 5 CSS classes to every widget, so individual forms do not
    have to repeat `attrs={"class": "form-control"}` on each field.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple)):
                css = "form-check-input"
            elif isinstance(widget, forms.Select):
                css = "form-select"
            else:
                css = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()


class SystemSettingsForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = SystemSettings
        fields = [
            "academic_year", "logbook_grace_days", "submissions_open", "letter_valid_days",
            "university_name", "university_address", "university_phone", "university_email",
            "letter_office", "letter_signatory_name", "letter_signatory_title", "letter_reference_prefix",
        ]
