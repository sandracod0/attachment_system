from django import forms

from core.forms import BootstrapFormMixin

from .models import Organisation


class OrganisationForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Organisation
        fields = ["name", "address", "county", "contact_person", "email", "phone"]
        widgets = {"address": forms.TextInput()}
