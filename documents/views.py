"""
Document views.

Downloads never use a direct link to the file. `download` looks the document
up through documents_visible_to(user), so a user who guesses another
document's number gets 404, and only then streams the file.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from accounts.models import Role
from applications.models import Application
from core.permissions import RoleRequiredMixin, role_required
from core.validators import DOWNLOAD_CONTENT_TYPES
from placements.services import placements_visible_to

from . import services
from .forms import DocumentReviewForm, DocumentUploadForm
from .models import Document, DocumentStatus


def _handle_upload(request, *, application=None, placement=None):
    form = DocumentUploadForm(request.POST, request.FILES, for_placement=placement is not None)
    if form.is_valid():
        try:
            services.upload_document(
                owner=request.user, uploaded_file=form.cleaned_data["file"],
                document_type=form.cleaned_data["document_type"],
                application=application, placement=placement, request=request,
            )
        except services.DocumentError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Document uploaded. The coordinator will verify it.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, f"Upload failed: {error}")


@require_POST
@role_required(Role.STUDENT)
def upload_for_application(request, pk):
    application = get_object_or_404(Application, pk=pk, student=request.user)
    _handle_upload(request, application=application)
    return redirect("applications:detail", pk=pk)


@require_POST
@role_required(Role.STUDENT)
def upload_for_placement(request, pk):
    placement = get_object_or_404(placements_visible_to(request.user), pk=pk)
    _handle_upload(request, placement=placement)
    return redirect("placements:detail", pk=pk)


@login_required
def download(request, pk):
    doc = get_object_or_404(services.documents_visible_to(request.user), pk=pk)
    if not doc.file.storage.exists(doc.file.name):
        raise Http404("File missing")
    content_type = DOWNLOAD_CONTENT_TYPES.get(doc.extension, "application/octet-stream")
    # as_attachment=True makes the browser download the file instead of
    # displaying it inside our site.
    return FileResponse(doc.file.open("rb"), as_attachment=True, filename=doc.original_name,
                        content_type=content_type)


@require_POST
@role_required(Role.STUDENT)
def delete(request, pk):
    doc = get_object_or_404(Document, pk=pk, owner=request.user)
    back = ("applications:detail", doc.application_id) if doc.application_id else ("placements:detail", doc.placement_id)
    try:
        services.delete_document(doc, owner=request.user, request=request)
    except services.DocumentError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Document deleted.")
    return redirect(back[0], pk=back[1])


class DocumentReviewListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.COORDINATOR,)
    template_name = "documents/review_list.html"
    paginate_by = 15

    def get_queryset(self):
        qs = Document.objects.select_related("owner__student_profile", "application__organisation",
                                             "placement__application__organisation")
        status = self.request.GET.get("status", DocumentStatus.PENDING)
        q = self.request.GET.get("q", "").strip()
        if status in DocumentStatus.values:
            qs = qs.filter(status=status)
        if q:
            qs = qs.filter(Q(owner__first_name__icontains=q) | Q(owner__last_name__icontains=q)
                           | Q(owner__student_profile__registration_number__icontains=q)
                           | Q(original_name__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = DocumentStatus.choices
        ctx["current_status"] = self.request.GET.get("status", DocumentStatus.PENDING)
        return ctx


@require_POST
@role_required(Role.COORDINATOR)
def review(request, pk):
    doc = get_object_or_404(Document, pk=pk)
    form = DocumentReviewForm(request.POST)
    if form.is_valid():
        try:
            services.review_document(doc, coordinator=request.user, decision=form.cleaned_data["decision"],
                                     comment=form.cleaned_data["comment"], request=request)
        except services.DocumentError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, f"'{doc.original_name}' was {form.cleaned_data['decision']}.")
    else:
        messages.error(request, "Invalid review.")
    # Go back to the page the coordinator came from, but only if it is on this site.
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect("documents:review_list")
