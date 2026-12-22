"""Organisation management - attachment coordinator only."""

from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from accounts.models import Role
from core.constants import COUNTY_CHOICES
from core.permissions import RoleRequiredMixin, role_required

from . import services
from .forms import OrganisationForm
from .models import Organisation


class OrganisationListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.COORDINATOR,)
    template_name = "organisations/organisation_list.html"
    paginate_by = 10

    def get_queryset(self):
        qs = Organisation.objects.annotate(supervisor_count=Count("supervisors")).order_by("name")
        q = self.request.GET.get("q", "").strip()
        county = self.request.GET.get("county", "")
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(contact_person__icontains=q) | Q(email__icontains=q))
        if county:
            qs = qs.filter(county=county)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["counties"] = COUNTY_CHOICES
        return ctx


@role_required(Role.COORDINATOR)
def organisation_form(request, pk=None):
    """Create (no pk) or edit (with pk) an organisation."""
    org = get_object_or_404(Organisation, pk=pk) if pk else None
    form = OrganisationForm(request.POST or None, instance=org)
    if request.method == "POST" and form.is_valid():
        org = services.save_organisation(form, by=request.user, request=request)
        messages.success(request, f"'{org.name}' was saved.")
        return redirect("organisations:list")
    return render(request, "organisations/organisation_form.html", {"form": form, "org": org})


@require_POST
@role_required(Role.COORDINATOR)
def organisation_delete(request, pk):
    org = get_object_or_404(Organisation, pk=pk)
    try:
        services.delete_organisation(org, by=request.user, request=request)
    except services.OrganisationInUse as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "The organisation was deleted.")
    return redirect("organisations:list")
