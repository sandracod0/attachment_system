from django import forms

from accounts.models import Role, User
from applications.forms import DateInput
from core.forms import BootstrapFormMixin

from .models import Placement, SupervisionActivity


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
            industry_profile__organisation=placement.submission.organisation)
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


class SupervisionActivityForm(BootstrapFormMixin, forms.ModelForm):
    """A supervisor records a visit, meeting or call. On the supervision log
    page they also pick the placement; on a placement's page it is fixed."""

    placement = forms.ModelChoiceField(queryset=Placement.objects.none(), label="Student")

    class Meta:
        model = SupervisionActivity
        fields = ["placement", "activity_date", "kind", "notes"]
        widgets = {"activity_date": DateInput(format="%Y-%m-%d"), "notes": forms.Textarea(attrs={"rows": 3})}
        labels = {"activity_date": "Date"}

    def __init__(self, *args, placements=None, fixed_placement=None, **kwargs):
        super().__init__(*args, **kwargs)
        if fixed_placement is not None:
            del self.fields["placement"]
        else:
            self.fields["placement"].queryset = placements
            self.fields["placement"].label_from_instance = (
                lambda p: f"{p.student.get_full_name()} ({p.student.student_profile.registration_number}) · {p.organisation_name}")

    def clean_activity_date(self):
        from django.utils import timezone
        value = self.cleaned_data["activity_date"]
        if value > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return value
