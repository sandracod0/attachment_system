"""Business rules for organisations."""

from django.db.models import ProtectedError

from core.audit import log_action


class OrganisationInUse(Exception):
    """The organisation is still referenced (e.g. by supervisors) so it cannot be deleted."""


def save_organisation(form, *, by, request=None):
    """Save a validated OrganisationForm and record it in the audit log."""
    is_new = form.instance.pk is None
    org = form.save()
    log_action(by, "ORG_CREATED" if is_new else "ORG_UPDATED", f"Organisation '{org.name}'", request)
    return org


def delete_organisation(org, *, by, request=None):
    """Delete an organisation, unless records still depend on it.
    The model uses on_delete=PROTECT, so the database refuses the delete
    and we turn that into a friendly error."""
    name = org.name
    try:
        org.delete()
    except ProtectedError as exc:
        raise OrganisationInUse(
            f"'{name}' cannot be deleted because supervisors or placements are linked to it."
        ) from exc
    log_action(by, "ORG_DELETED", f"Organisation '{name}'", request)
