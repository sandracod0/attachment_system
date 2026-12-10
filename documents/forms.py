from django import forms

from core.forms import BootstrapFormMixin
from core.validators import validate_document_upload

from .models import DocumentType

APPLICATION_TYPES = [DocumentType.INTRODUCTION_LETTER, DocumentType.ACCEPTANCE_LETTER, DocumentType.OTHER]
PLACEMENT_TYPES = [DocumentType.ACCEPTANCE_LETTER, DocumentType.FINAL_REPORT, DocumentType.OTHER]


class DocumentUploadForm(BootstrapFormMixin, forms.Form):
    document_type = forms.ChoiceField(choices=[])
    file = forms.FileField(
        validators=[validate_document_upload],
        help_text="PDF, JPG, PNG or DOCX. Maximum 5 MB.",
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png,.docx"}),
    )

    def __init__(self, *args, for_placement=False, **kwargs):
        super().__init__(*args, **kwargs)
        allowed = PLACEMENT_TYPES if for_placement else APPLICATION_TYPES
        self.fields["document_type"].choices = [(t.value, t.label) for t in allowed]


class DocumentReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=[("verified", "Verify"), ("rejected", "Reject")])
    comment = forms.CharField(required=False, max_length=255)
