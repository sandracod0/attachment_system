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
from core.permissions import role_required

from . import services
from .forms import AnnouncementForm
from .models import Announcement, Notification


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
        announcement, count = services.send_announcement(
            sender=request.user, audience=form.cleaned_data["audience"], title=form.cleaned_data["title"],
            body=form.cleaned_data["body"], programme=form.cleaned_data["programme"], request=request,
        )
        messages.success(request, f"Announcement sent to {count} {'person' if count == 1 else 'people'}.")
        return redirect("notifications:announcement", pk=announcement.pk)
    recent = Announcement.objects.select_related("sender")[:10]
    return render(request, "notifications/announce.html", {"form": form, "recent": recent})


def _announcements_for(user):
    """Recipients see the announcements sent to them; the attachment office sees all."""
    qs = Announcement.objects.select_related("sender", "programme")
    if user.role in (Role.COORDINATOR, Role.ADMIN):
        return qs
    return qs.filter(recipients=user)


@login_required
def announcement_detail(request, pk):
    announcement = get_object_or_404(_announcements_for(request.user), pk=pk)
    # Opening the announcement also marks its notification as read.
    Notification.objects.filter(recipient=request.user, is_read=False,
                                link=request.path).update(is_read=True)
    return render(request, "notifications/announcement_detail.html", {
        "announcement": announcement,
        "recipient_count": announcement.recipients.count() if request.user.role in (Role.COORDINATOR, Role.ADMIN) else None,
    })


class AnnouncementListView(LoginRequiredMixin, ListView):
    template_name = "notifications/announcement_list.html"
    paginate_by = 15

    def get_queryset(self):
        return _announcements_for(self.request.user)
