from datetime import timedelta

from django import forms
from django.utils import timezone

from core.forms import BootstrapFormMixin
from core.phone import KenyanPhoneFormField
from core.validators import validate_document_upload

from .models import PlacementSubmission, SubmissionStatus as S


class DateInput(forms.DateInput):
    """Shows the browser's date picker."""
    input_type = "date"


class SubmissionForm(BootstrapFormMixin, forms.ModelForm):
    """
    The student's placement submission: the organisation's details as written
    on the acceptance letter, and the letter itself.

    The letter is required for a new submission. When correcting a submission
    (resubmission required), a new letter is optional: the student may only
    need to fix a typing mistake in the details.
    """

    organisation_phone = KenyanPhoneFormField(required=False, label="Organisation phone",
                                              help_text="Optional. E.g. 0712345678.")
    acceptance_letter = forms.FileField(
        label="Acceptance letter",
        validators=[validate_document_upload],
        help_text="The letter from the organisation accepting you. PDF, JPG, PNG or DOCX, maximum 5 MB.",
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png,.docx"}),
    )

    class Meta:
        model = PlacementSubmission
        fields = [
            "organisation_name", "organisation_address", "organisation_email", "organisation_phone",
            "department", "position", "start_date", "end_date",
        ]
        widgets = {
            "start_date": DateInput(format="%Y-%m-%d"),
            "end_date": DateInput(format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["acceptance_letter"].required = False
            self.fields["acceptance_letter"].label = "Corrected acceptance letter"
            self.fields["acceptance_letter"].help_text = (
                "Upload a new letter only if you were asked to. PDF, JPG, PNG or DOCX, maximum 5 MB.")

    def clean_organisation_name(self):
        return " ".join(self.cleaned_data["organisation_name"].split())

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end and end <= start:
            self.add_error("end_date", "The end date must be after the start date.")
        if start and end and (end - start).days > 366:
            self.add_error("end_date", "An attachment cannot be longer than one year.")
        if start and not self.instance.pk and start < timezone.localdate() - timedelta(days=365):
            self.add_error("start_date", "This start date is more than a year ago. Please check it.")
        return cleaned


class DecisionForm(BootstrapFormMixin, forms.Form):
    decision = forms.ChoiceField(
        choices=[(S.APPROVED, "Approve the placement"),
                 (S.RESUBMISSION_REQUIRED, "Ask the student to correct and resubmit"),
                 (S.REJECTED, "Reject")],
        widget=forms.RadioSelect,
    )
    comment = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 3}), max_length=2000,
        help_text="Required when rejecting or asking for a resubmission. The student will see this comment.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Radio buttons are styled in the template, not as a text box.
        self.fields["decision"].widget.attrs["class"] = "form-check-input"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("decision") in (S.RESUBMISSION_REQUIRED, S.REJECTED) and not cleaned.get("comment", "").strip():
            self.add_error("comment", "Please explain why, so the student can act on it.")
        return cleaned
