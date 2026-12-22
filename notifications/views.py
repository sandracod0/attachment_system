"""A user's own notifications. Every query is filtered by recipient=request.user,
so nobody can open or mark someone else's notification (they get 404)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import ListView
from django.contrib.auth.mixins import LoginRequiredMixin

from accounts.models import Role
from core.models import AuditLog
from core.permissions import role_required

from . import services
from .forms import AnnouncementForm
from .models import Notification


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "notifications/notification_list.html"
    paginate_by = 20

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user)
        if self.request.GET.get("show") == "unread":
            qs = qs.filter(is_read=False)
        return qs


@require_POST
@login_required
def open_notification(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    services.mark_read(notification)
    # Only follow links inside this site (prevents "open redirect" tricks).
    if notification.link and url_has_allowed_host_and_scheme(
        notification.link, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(notification.link)
    return redirect("notifications:list")


@require_POST
@login_required
def mark_all_read(request):
    count = services.mark_all_read(request.user)
    messages.success(request, f"{count} notification{'s' if count != 1 else ''} marked as read.")
    return redirect("notifications:list")


@role_required(Role.COORDINATOR, Role.ADMIN)
def announce(request):
    """Send an announcement to students and/or supervisors."""
    form = AnnouncementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        count = services.send_announcement(
            sender=request.user, audience=form.cleaned_data["audience"], message=form.cleaned_data["message"],
            programme=form.cleaned_data["programme"], request=request,
        )
        messages.success(request, f"Announcement sent to {count} {'person' if count == 1 else 'people'}.")
        return redirect("notifications:announce")
    recent = AuditLog.objects.filter(action="ANNOUNCEMENT_SENT").select_related("user")[:10]
    return render(request, "notifications/announce.html", {"form": form, "recent": recent})
