from django.core import mail
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import make_user
from notifications.models import Notification
from notifications.services import notify


class NotificationTests(TestCase):
    def setUp(self):
        self.user = make_user(Role.STUDENT, username="stud")
        self.other = make_user(Role.STUDENT, username="other")
        self.client.force_login(self.user)

    def test_notify_stores_and_emails(self):
        with self.captureOnCommitCallbacks(execute=True):
            notify(self.user, "Hello there", "/dashboard/")
        self.assertEqual(self.user.notifications.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Hello there", mail.outbox[0].body)

    def test_inactive_users_are_not_notified(self):
        self.other.is_active = False
        self.other.save()
        self.assertIsNone(notify(self.other, "Ignored"))

    def test_unread_count_in_navbar(self):
        notify(self.user, "One")
        notify(self.user, "Two")
        response = self.client.get(reverse("notifications:list"))
        self.assertEqual(response.context["unread_notification_count"], 2)

    def test_open_marks_read_and_redirects(self):
        n = notify(self.user, "Go", "/placement-submissions/mine/")
        response = self.client.post(reverse("notifications:open", args=[n.pk]))
        self.assertRedirects(response, "/placement-submissions/mine/")
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_external_links_are_not_followed(self):
        n = notify(self.user, "Phish", "https://evil.example.com/")
        response = self.client.post(reverse("notifications:open", args=[n.pk]))
        self.assertRedirects(response, reverse("notifications:list"))

    def test_cannot_open_someone_elses_notification(self):
        n = notify(self.other, "Private")
        self.assertEqual(self.client.post(reverse("notifications:open", args=[n.pk])).status_code, 404)
        n.refresh_from_db()
        self.assertFalse(n.is_read)

    def test_mark_all_read_only_affects_own(self):
        notify(self.user, "Mine")
        notify(self.other, "Theirs")
        self.client.post(reverse("notifications:mark_all_read"))
        self.assertFalse(Notification.objects.filter(recipient=self.user, is_read=False).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.other, is_read=False).exists())


class AnnouncementTests(TestCase):
    def setUp(self):
        from core.tests.utils import make_placement
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        self.student = make_user(Role.STUDENT, username="s1")
        self.placed = make_user(Role.STUDENT, username="s2")
        make_placement(self.placed)
        self.supervisor = make_user(Role.ACADEMIC_SUPERVISOR, username="acad")
        self.client.force_login(self.coordinator)

    def send(self, audience):
        return self.client.post(reverse("notifications:announce"), {"audience": audience, "message": "Logbooks due Friday."})

    def test_audiences(self):
        from notifications.models import Notification
        self.send("placed")
        self.assertEqual(list(Notification.objects.values_list("recipient__username", flat=True)), ["s2"])
        Notification.objects.all().delete()
        self.send("everyone")
        self.assertEqual(set(Notification.objects.values_list("recipient__username", flat=True)), {"s1", "s2", "acad"})
        self.assertTrue(Notification.objects.filter(message="Announcement: Logbooks due Friday.").exists())

    def test_students_cannot_send_announcements(self):
        self.client.force_login(self.student)
        self.assertEqual(self.send("everyone").status_code, 403)
