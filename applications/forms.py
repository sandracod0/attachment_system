from django import forms
from django.utils import timezone

from core.forms import BootstrapFormMixin

from .models import Application, ApplicationStatus as S


class DateInput(forms.DateInput):
    """Shows the browser's date picker."""
    input_type = "date"


class ApplicationForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Application
        fields = ["organisation", "proposed_start_date", "proposed_end_date"]
        widgets = {
            "proposed_start_date": DateInput(format="%Y-%m-%d"),
            "proposed_end_date": DateInput(format="%Y-%m-%d"),
        }
        help_texts = {"organisation": "Can't find the organisation? Ask the attachment coordinator to add it."}

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("proposed_start_date"), cleaned.get("proposed_end_date")
        if start and start < timezone.localdate():
            self.add_error("proposed_start_date", "The start date cannot be in the past.")
        if start and end and end <= start:
            self.add_error("proposed_end_date", "The end date must be after the start date.")
        return cleaned


class DecisionForm(BootstrapFormMixin, forms.Form):
    decision = forms.ChoiceField(
        choices=[(S.APPROVED, "Approve"), (S.RETURNED, "Return for changes"), (S.REJECTED, "Reject")],
        widget=forms.RadioSelect,
    )
    comment = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 3}), max_length=2000,
        help_text="Required when returning or rejecting. The student will see this comment.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Radio buttons are styled in the template, not as a text box.
        self.fields["decision"].widget.attrs["class"] = "form-check-input"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("decision") in (S.RETURNED, S.REJECTED) and not cleaned.get("comment", "").strip():
            self.add_error("comment", "Please explain why, so the student can act on it.")
        return cleaned
