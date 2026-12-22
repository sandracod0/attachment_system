"""
Document views.

Downloads never use a direct link to the file. `download` looks the document
up through documents_visible_to(user), so a user who guesses another
document's number gets 404, and only then streams the file.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from accounts.models import Role
from core.audit import log_action
from core.permissions import RoleRequiredMixin, role_required
from core.validators import DOWNLOAD_CONTENT_TYPES
from placements.models import Placement
from placements.services import placements_visible_to

from . import letters, services
from .forms import DocumentReviewForm, DocumentUploadForm, IssueLetterForm
from .models import Document, DocumentStatus


def _handle_upload(request, *, placement):
    form = DocumentUploadForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            services.upload_document(
                owner=request.user, uploaded_file=form.cleaned_data["file"],
                document_type=form.cleaned_data["document_type"],
                placement=placement, request=request,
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
    back = ("submissions:detail", doc.submission_id) if doc.submission_id else ("placements:detail", doc.placement_id)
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
        # Acceptance letters are verified on the placement verification page instead.
        qs = Document.objects.filter(placement__isnull=False).select_related(
            "owner__student_profile", "placement__submission")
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
@role_required(Role.COORDINATOR, Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR)
def review(request, pk):
    # Supervisors can only find documents of their own students (404 otherwise).
    doc = get_object_or_404(services.documents_visible_to(request.user), pk=pk)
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


# ---------------------------------------------------------------------------
# Introduction letters
# ---------------------------------------------------------------------------
@role_required(Role.STUDENT)
def my_letter(request):
    """The student's letter page: generate a letter (POST) or see the current one."""
    if request.method == "POST":
        try:
            letter, created = letters.issue_letter(request.user, by=request.user, request=request)
        except letters.LetterError as exc:
            messages.error(request, str(exc))
        else:
            if created:
                messages.success(request, f"Your introduction letter {letter.reference_number} is ready. Download it below.")
            else:
                messages.info(request, "You already have a valid introduction letter. Download it below.")
        return redirect("documents:my_letter")
    history = letters.letters_visible_to(request.user)
    return render(request, "documents/my_letter.html", {
        "letter": letters.current_letter(request.user),
        "history": history,
        "has_placement": Placement.objects.filter(submission__student=request.user).exists(),
    })


@login_required
def letter_download(request, pk):
    """Build and return the PDF. Revoked letters cannot be downloaded by the student."""
    letter = get_object_or_404(letters.letters_visible_to(request.user), pk=pk)
    if request.user.role == Role.STUDENT and letter.is_revoked:
        messages.error(request, "This letter was revoked and can no longer be downloaded.")
        return redirect("documents:my_letter")
    pdf = letters.build_pdf(letter)
    letters.record_download(letter)
    log_action(request.user, "LETTER_DOWNLOADED", f"Introduction letter {letter.reference_number}", request)
    filename = f"Introduction_letter_{letter.registration_number.replace('/', '-')}.pdf"
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


class LetterListView(RoleRequiredMixin, ListView):
    """The coordinator's register of every letter issued."""
    allowed_roles = (Role.COORDINATOR,)
    template_name = "documents/letter_list.html"
    paginate_by = 15

    def get_queryset(self):
        qs = letters.letters_visible_to(self.request.user)
        q = self.request.GET.get("q", "").strip()
        state = self.request.GET.get("state", "")
        if q:
            qs = qs.filter(Q(student_name__icontains=q) | Q(registration_number__icontains=q)
                           | Q(reference_number__icontains=q))
        if state == "revoked":
            qs = qs.filter(is_revoked=True)
        elif state == "valid":
            qs = qs.filter(is_revoked=False, valid_until__gte=timezone.localdate())
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["issue_form"] = IssueLetterForm()
        return ctx


@require_POST
@role_required(Role.COORDINATOR)
def letter_issue(request):
    """The coordinator issues a letter for a student (e.g. one without internet access)."""
    form = IssueLetterForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("documents:letter_list")
    try:
        letter, created = letters.issue_letter(form.cleaned_data["student"], by=request.user, request=request)
    except letters.LetterError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Letter {letter.reference_number} {'issued' if created else 'is already valid'} "
                                  f"for {letter.student_name}.")
    return redirect("documents:letter_list")


@require_POST
@role_required(Role.COORDINATOR)
def letter_revoke(request, pk):
    letter = get_object_or_404(letters.letters_visible_to(request.user), pk=pk)
    try:
        letters.revoke_letter(letter, by=request.user, reason=request.POST.get("reason", ""), request=request)
    except letters.LetterError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Letter {letter.reference_number} was revoked and the student was notified.")
    return redirect("documents:letter_list")
