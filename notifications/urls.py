from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="list"),
    path("<int:pk>/open/", views.open_notification, name="open"),
    path("read-all/", views.mark_all_read, name="mark_all_read"),
    path("announce/", views.announce, name="announce"),
    path("announcements/", views.AnnouncementListView.as_view(), name="announcements"),
    path("announcements/<int:pk>/", views.announcement_detail, name="announcement"),
]
