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

    def send(self, audience, body="Logbooks due Friday.", title="Logbook deadline"):
        return self.client.post(reverse("notifications:announce"), {"audience": audience, "title": title, "body": body})

    def test_audiences(self):
        from notifications.models import Notification
        self.send("placed")
        self.assertEqual(list(Notification.objects.values_list("recipient__username", flat=True)), ["s2"])
        Notification.objects.all().delete()
        self.send("everyone")
        self.assertEqual(set(Notification.objects.values_list("recipient__username", flat=True)), {"s1", "s2", "acad"})
        self.assertTrue(Notification.objects.filter(message="Announcement: Logbook deadline").exists())

    def test_students_cannot_send_announcements(self):
        self.client.force_login(self.student)
        self.assertEqual(self.send("everyone").status_code, 403)

    def test_long_announcement_is_kept_in_full_and_emailed(self):
        from notifications.models import Announcement
        body = "**ANNOUNCEMENT: INDUSTRIAL ATTACHMENT REQUIREMENTS**\n\n" + ("Every student must upload a letter. " * 60)
        with self.captureOnCommitCallbacks(execute=True):
            self.send("students", body=body, title="Attachment requirements")
        announcement = Announcement.objects.get()
        self.assertEqual(announcement.body, body.strip())  # nothing cut off (over 2,000 characters)
        self.assertGreater(len(announcement.body), 2000)
        self.assertIn("Every student must upload a letter.", mail.outbox[-1].body)
        notification = Notification.objects.get(recipient=self.student)
        self.assertEqual(notification.link, reverse("notifications:announcement", args=[announcement.pk]))

        self.client.force_login(self.student)
        response = self.client.get(notification.link)
        self.assertContains(response, "<strong>ANNOUNCEMENT: INDUSTRIAL ATTACHMENT REQUIREMENTS</strong>", html=True)
        self.assertEqual(response.content.decode().count("Every student must upload a letter."), 60)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_typed_html_is_shown_as_text_not_run(self):
        self.send("students", body="Hello <script>alert(1)</script> **bold**")
        from notifications.models import Announcement
        self.client.force_login(self.student)
        response = self.client.get(reverse("notifications:announcement", args=[Announcement.objects.get().pk]))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertContains(response, "<strong>bold</strong>")

    def test_only_recipients_can_open_an_announcement(self):
        from notifications.models import Announcement
        self.send("placed")
        url = reverse("notifications:announcement", args=[Announcement.objects.get().pk])
        self.client.force_login(self.student)  # not placed, so not a recipient
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.placed)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(len(self.client.get(reverse("notifications:announcements")).context["object_list"]), 1)
