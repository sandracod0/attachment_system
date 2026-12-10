from django import forms

from accounts.models import Role, User
from applications.forms import DateInput
from core.forms import BootstrapFormMixin

from .models import Placement


class AllocationForm(BootstrapFormMixin, forms.Form):
    academic_supervisor = forms.ModelChoiceField(queryset=User.objects.none())
    industry_supervisor = forms.ModelChoiceField(
        queryset=User.objects.none(), required=False,
        help_text="Only supervisors registered at this placement's organisation are listed.",
    )

    def __init__(self, *args, placement, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["academic_supervisor"].queryset = User.objects.filter(
            role=Role.ACADEMIC_SUPERVISOR, is_active=True)
        self.fields["industry_supervisor"].queryset = User.objects.filter(
            role=Role.INDUSTRY_SUPERVISOR, is_active=True,
            industry_profile__organisation=placement.application.organisation)
        current = placement.active_allocation
        if current and not self.is_bound:
            self.initial = {"academic_supervisor": current.academic_supervisor_id,
                            "industry_supervisor": current.industry_supervisor_id}


class PlacementUpdateForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Placement
        fields = ["start_date", "end_date", "status"]
        widgets = {"start_date": DateInput(format="%Y-%m-%d"), "end_date": DateInput(format="%Y-%m-%d")}
        labels = {"start_date": "Confirmed start date", "end_date": "Confirmed end date"}

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end and end <= start:
            self.add_error("end_date", "The end date must be after the start date.")
        return cleaned
