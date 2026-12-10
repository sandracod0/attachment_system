from django import forms

from core.forms import BootstrapFormMixin

from .models import LogbookEntry


class LogbookEntryForm(BootstrapFormMixin, forms.ModelForm):
    week_number = forms.TypedChoiceField(coerce=int, choices=[], label="Week")

    class Meta:
        model = LogbookEntry
        fields = ["week_number", "activities", "skills_gained", "challenges"]
        widgets = {
            "activities": forms.Textarea(attrs={"rows": 5}),
            "skills_gained": forms.Textarea(attrs={"rows": 3}),
            "challenges": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, placement, available_weeks, **kwargs):
        super().__init__(*args, **kwargs)
        # The placement must be set BEFORE validation so Django can check the
        # "one entry per week" unique constraint.
        self.instance.placement = placement
        if self.instance.pk:
            # The week of an existing entry cannot be changed.
            self.fields["week_number"].choices = [(self.instance.week_number, f"Week {self.instance.week_number}")]
            self.fields["week_number"].disabled = True
        else:
            self.fields["week_number"].choices = [(w, f"Week {w}") for w in available_weeks]


class ReviewForm(BootstrapFormMixin, forms.Form):
    decision = forms.ChoiceField(choices=[("approved", "Approve"), ("returned", "Return for changes")],
                                 widget=forms.RadioSelect)
    comment = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}), max_length=2000,
                              help_text="Required when returning. The student sees this feedback.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["decision"].widget.attrs["class"] = "form-check-input"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("decision") == "returned" and not cleaned.get("comment", "").strip():
            self.add_error("comment", "Tell the student what to change.")
        return cleaned


class CommentForm(BootstrapFormMixin, forms.Form):
    comment = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), max_length=2000, label="Add a comment")
