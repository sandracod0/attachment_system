"""Rules for uploading, viewing, deleting and verifying documents."""

import os

from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.text import get_valid_filename

from accounts.models import Role, User
from applications.models import ApplicationStatus
from core.audit import log_action
from notifications.services import notify, notify_many

from .models import Document, DocumentStatus


class DocumentError(Exception):
    pass


def documents_visible_to(user):
    """
    The single place that decides who may see which documents:
    - students: only their own
    - coordinators: all
    - supervisors: documents of placements they are ACTIVELY allocated to
      (and the application behind that placement)
    - administrators: none (least privilege - they manage accounts, not files)
    """
    qs = Document.objects.select_related("application__student", "placement__application__student")
    if user.role == Role.STUDENT:
        return qs.filter(owner=user)
    if user.role == Role.COORDINATOR:
        return qs
    if user.role in (Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR):
        field = "academic_supervisor" if user.role == Role.ACADEMIC_SUPERVISOR else "industry_supervisor"
        # Both conditions inside one Q apply to the SAME allocation row.
        via_placement = Q(**{f"placement__allocations__{field}": user, "placement__allocations__is_active": True})
        via_application = Q(**{f"application__placement__allocations__{field}": user,
                                "application__placement__allocations__is_active": True})
        return qs.filter(via_placement | via_application).distinct()
    return qs.none()


def _clean_original_name(name):
    return get_valid_filename(os.path.basename(name))[:255] or "document"


@transaction.atomic
def upload_document(*, owner, uploaded_file, document_type, application=None, placement=None, request=None):
    """Save a validated upload. The form has already checked type, size and content."""
    target = application or placement
    if (application is None) == (placement is None):
        raise DocumentError("A document must belong to an application or a placement.")
    if target.student != owner:
        raise DocumentError("You can only upload documents for your own records.")
    if application is not None and application.status == ApplicationStatus.REJECTED:
        raise DocumentError("Documents cannot be added to a rejected application.")

    doc = Document.objects.create(
        owner=owner, application=application, placement=placement, document_type=document_type,
        file=uploaded_file, original_name=_clean_original_name(uploaded_file.name),
    )
    log_action(owner, "DOCUMENT_UPLOADED", f"{doc.get_document_type_display()} '{doc.original_name}' (#{doc.pk})", request)
    notify_many(
        User.objects.filter(role=Role.COORDINATOR, is_active=True),
        f"{owner} uploaded a {doc.get_document_type_display().lower()} to verify.",
        reverse("documents:review_list"),
    )
    return doc


@transaction.atomic
def delete_document(doc, *, owner, request=None):
    # Re-read with a lock: the coordinator might have verified it a moment ago.
    doc = Document.objects.select_for_update().get(pk=doc.pk)
    if doc.owner_id != owner.pk:
        raise DocumentError("You can only delete your own documents.")
    if doc.status == DocumentStatus.VERIFIED:
        raise DocumentError("Verified documents cannot be deleted.")
    name = doc.original_name
    stored = doc.file.name
    doc.delete()
    # Remove the file from disk only after the database row is really gone.
    transaction.on_commit(lambda: doc.file.storage.delete(stored))
    log_action(owner, "DOCUMENT_DELETED", f"'{name}'", request)


@transaction.atomic
def review_document(doc, *, coordinator, decision, comment="", request=None):
    if decision not in (DocumentStatus.VERIFIED, DocumentStatus.REJECTED):
        raise DocumentError("Unknown decision.")
    doc = Document.objects.select_for_update().get(pk=doc.pk)
    if doc.status != DocumentStatus.PENDING:
        raise DocumentError("This document has already been reviewed.")
    if decision == DocumentStatus.REJECTED and not comment.strip():
        raise DocumentError("Please give a reason for rejecting the document.")
    doc.status = decision
    doc.reviewer_comment = comment.strip()
    doc.verified_by = coordinator
    doc.verified_at = timezone.now()
    doc.save()
    log_action(coordinator, "DOCUMENT_" + decision.upper(), f"'{doc.original_name}' (#{doc.pk}) of {doc.owner}", request)
    link = (reverse("applications:detail", args=[doc.application_id]) if doc.application_id
            else reverse("placements:detail", args=[doc.placement_id]))
    verb = "verified" if decision == DocumentStatus.VERIFIED else "rejected"
    notify(doc.owner, f"Your {doc.get_document_type_display().lower()} '{doc.original_name}' was {verb}.", link)
    return doc
