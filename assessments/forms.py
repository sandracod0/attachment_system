from django import forms

from core.forms import BootstrapFormMixin

from .models import AssessmentCriterion


class AssessmentForm(BootstrapFormMixin, forms.Form):
    """
    Built at run time: one number field per active criterion, named
    "criterion_<id>", with the criterion's maximum as its upper limit.
    """

    comments = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}), max_length=3000,
                               label="Overall comments")

    def __init__(self, *args, criteria, assessment=None, **kwargs):
        super().__init__(*args, **kwargs)
        existing = {s.criterion_id: s.score for s in assessment.scores.all()} if assessment else {}
        self.criteria = list(criteria)
        for c in self.criteria:
            self.fields[f"criterion_{c.pk}"] = forms.DecimalField(
                label=c.name, required=False, min_value=0, max_value=c.max_marks, decimal_places=2,
                help_text=f"Out of {c.max_marks}" + (f" · {c.description}" if c.description else ""),
                initial=existing.get(c.pk),
                widget=forms.NumberInput(attrs={"step": "0.5", "min": 0, "max": c.max_marks,
                                                "class": "form-control score-input", "data-max": c.max_marks}),
            )
        # Keep comments as the last field.
        self.order_fields([f"criterion_{c.pk}" for c in self.criteria] + ["comments"])
        if assessment and not self.is_bound:
            self.initial["comments"] = assessment.comments

    def score_fields(self):
        return [self[f"criterion_{c.pk}"] for c in self.criteria]

    def scores(self):
        return {c.pk: self.cleaned_data.get(f"criterion_{c.pk}") for c in self.criteria}


class CriterionForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = AssessmentCriterion
        fields = ["name", "description", "max_marks", "assessor_type", "order", "is_active"]

    def __init__(self, *args, in_use=False, **kwargs):
        super().__init__(*args, **kwargs)
        if in_use:
            # Changing these after marks were given would make old totals wrong.
            for name in ("max_marks", "assessor_type"):
                self.fields[name].disabled = True
                self.fields[name].help_text = "Locked: this criterion has already been used in assessments."
