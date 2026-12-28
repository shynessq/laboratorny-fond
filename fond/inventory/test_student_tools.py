from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import inbox
from .models import (
    Asset,
    Booking,
    Extension,
    Kit,
    Lab,
    Member,
    Notification,
    Ticket,
    Work,
)

S = Booking.State
E = Extension.State
K = Notification.Kind
HOUR = timedelta(hours=1)


class StudentToolsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lab = Lab.objects.create(
            title="Физика", room="Б-101", pickup="Первая стойка"
        )
        cls.a = Asset.objects.create(
            lab=cls.lab, code="A-11", title="Амперметр", kit="Датчик"
        )
        cls.b = Asset.objects.create(
            lab=cls.lab, code="A-12", title="Вольтметр", kit="Щуп"
        )
        cls.kit = Kit.objects.create(lab=cls.lab, title="Электричество")
        cls.kit.items.add(cls.a, cls.b)
        cls.me = Member.objects.create_user(username="one", name="Студент")
        cls.other = Member.objects.create_user(username="two", name="Другой")
        cls.tech = Member.objects.create_user(
            username="tech", name="Сотрудник", role="tech"
        )
        cls.head = Member.objects.create_user(
            username="head", name="Заведующий", role="head"
        )
        cls.tech.labs.add(cls.lab)
        cls.head.labs.add(cls.lab)
        cls.unassigned = Member.objects.create_user(username="outsider", role="tech")

    def setUp(self):
        self.now = timezone.localtime().replace(second=0, microsecond=0)
        self.end = self.now + 3 * HOUR
        self.client.force_login(self.me)

    def booking(self, asset=None, **kw):
        defaults = dict(
            user=self.me,
            asset=asset or self.a,
            start=self.now - HOUR,
            end=self.end,
            issued=self.now - HOUR,
            state=S.OUT,
            purpose="Измерения",
        )
        return Booking.objects.create(**(defaults | kw))

    def pair(self):
        parent = self.booking(bundle_name=self.kit.title)
        second = self.booking(self.b, parent=parent)
        return parent, second

    def send(self, b, action="extend", as_user=None, **data):
        self.client.force_login(as_user or self.me)
        if action == "extend":
            data.setdefault("until", (self.end + 2 * HOUR).strftime("%Y-%m-%dT%H:%M"))
            data.setdefault("original", self.end.strftime("%Y-%m-%dT%H:%M"))
        return self.client.post(
            reverse("booking", args=[b.pk]), {"action": action, **data}
        )

    def test_dashboard_scoped_sorted_and_grouped(self):
        root, line = self.pair()
        self.booking(
            Asset.objects.create(lab=self.lab, code="OTHER", title="Секрет"),
            user=self.other,
        )
        self.assertRedirects(self.client.get("/"), reverse("my-devices"))
        page = self.client.get(reverse("my-devices"))
        self.assertContains(page, self.kit.title)
        self.assertContains(page, "Первая стойка")
        self.assertContains(page, line.asset.code)
        self.assertNotContains(page, "Секрет")
        self.assertEqual(page.context["loan_count"], 2)
        self.assertEqual(len(page.context["loans"]), 1)
        self.assertContains(page, self.end.strftime("%H:%M"))
        Booking.objects.filter(user=self.me).update(end=self.now - timedelta(minutes=1))
        self.assertContains(self.client.get(reverse("my-devices")), "Просрочено")
        self.client.force_login(self.tech)
        self.assertEqual(self.client.get(reverse("my-devices")).status_code, 403)

    def test_favorites_both_types_are_persistent_idempotent_and_private(self):
        for url in (
            reverse("favorite-asset", args=[self.a.pk]),
            reverse("favorite-kit", args=[self.kit.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 405)
            for _ in range(2):
                response = self.client.post(url, {"save": "1"}, HTTP_X_FAVORITE="1")
                self.assertTrue(response.json()["saved"])
        self.assertEqual(response.json()["count"], 2)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("favorites")), self.kit.title)
        self.client.force_login(self.me)
        page = self.client.get(reverse("favorites"))
        self.assertContains(page, self.kit.title)
        self.assertContains(page, self.a.code)
        self.assertContains(
            self.client.get(reverse("favorites"), {"q": "ампер"}), self.a.code
        )
        result = self.client.post(url, {"save": "0", "next": "https://example.org/"})
        self.assertRedirects(result, reverse("favorites"))
        self.assertEqual(self.me.favorite_kits.count(), 0)
        self.assertEqual(self.me.favorite_assets.count(), 1)

    def test_hidden_favorites_and_employee_scope(self):
        self.me.favorite_kits.add(self.kit)
        self.kit.active = False
        self.kit.save()
        self.assertNotContains(self.client.get(reverse("favorites")), self.kit.title)
        self.assertEqual(
            self.client.post(
                reverse("favorite-kit", args=[self.kit.pk]), {"save": "1"}
            ).status_code,
            404,
        )
        self.client.force_login(self.tech)
        self.assertEqual(
            self.client.post(
                reverse("favorite-asset", args=[self.a.pk]), {"save": "1"}
            ).status_code,
            403,
        )

    def test_extension_boundary_decision_and_schedule(self):
        b, line = self.pair()
        self.booking(
            self.b,
            user=self.other,
            state=S.READY,
            start=self.end + 2 * HOUR,
            end=self.end + 4 * HOUR,
            issued=None,
        )
        self.assertEqual(self.send(b, reason="Лабораторная работа").status_code, 302)
        ext = b.extensions.get()
        self.assertEqual(ext.state, E.PENDING)
        self.assertEqual(self.send(b).status_code, 200)
        self.assertEqual(b.extensions.count(), 1)
        self.assertEqual(Booking.objects.get(pk=b.pk).end, self.end)
        self.assertEqual(inbox.visible(self.tech).count(), 1)
        self.assertFalse(inbox.visible(self.unassigned).exists())
        self.assertContains(
            self.client.get(reverse("bookings"), {"state": "extensions"}), b.number
        )
        self.assertEqual(
            self.send(b, "approve-extension", self.tech, extension=ext.pk).status_code,
            302,
        )
        for part in (b, line):
            part.refresh_from_db()
            self.assertEqual(part.end, self.end + 2 * HOUR)
            self.assertTrue(part.events.filter(text__contains="продлён").exists())
        self.assertEqual(self.me.notifications.filter(kind=K.EXTENDED).count(), 1)
        self.assertEqual(self.me.notifications.get(kind=K.LATE).visible_at, b.end)
        self.assertFalse(inbox.visible(self.head).filter(read_at=None).exists())
        self.assertEqual(
            self.send(b, "approve-extension", self.head, extension=ext.pk).status_code,
            200,
        )
        self.assertEqual(self.me.notifications.filter(kind=K.EXTENDED).count(), 1)

    def test_new_reservation_between_request_and_decision_blocks_entire_kit(self):
        b, line = self.pair()
        self.send(b)
        another = self.booking(
            self.b,
            user=self.other,
            state=S.WAIT,
            issued=None,
            start=self.end + HOUR,
            end=self.end + 3 * HOUR,
        )
        self.assertEqual(self.send(another, "approve", self.tech).status_code, 302)
        ext = b.extensions.get()
        resp = self.send(b, "approve-extension", self.head, extension=ext.pk)
        self.assertContains(resp, "уже есть бронь")
        self.assertEqual(Booking.objects.filter(user=self.me, end=self.end).count(), 2)
        self.assertEqual(b.extensions.get().state, E.PENDING)
        self.assertFalse(self.me.notifications.filter(kind=K.EXTENDED).exists())

    def test_conflict_checked_before_submission_and_does_not_leak_borrower(self):
        b, _ = self.pair()
        self.booking(
            self.b,
            user=self.other,
            state=S.READY,
            issued=None,
            start=self.end + HOUR,
            end=self.end + 2 * HOUR,
        )
        page = self.send(b)
        self.assertContains(page, "уже есть бронь")
        self.assertNotContains(page, self.other.name)
        self.assertFalse(Extension.objects.exists())

    def test_invalid_times_access_and_stale_reviews(self):
        b, child = self.pair()
        self.assertEqual(self.send(b, as_user=self.other).status_code, 404)
        self.assertEqual(self.send(child).status_code, 403)
        self.assertEqual(self.send(b, as_user=self.head).status_code, 403)
        for value in (
            "not-a-date",
            "0001-01-01T04:00",
            self.end.strftime("%Y-%m-%dT%H:%M"),
        ):
            self.assertEqual(self.send(b, until=value).status_code, 200)
        self.assertFalse(b.extensions.exists())
        self.send(b)
        ext = b.extensions.get()
        self.assertEqual(
            self.send(b, "approve-extension", self.me, extension=ext.pk).status_code,
            403,
        )
        self.assertEqual(
            self.send(
                b, "approve-extension", self.unassigned, extension=ext.pk
            ).status_code,
            404,
        )
        self.assertEqual(
            self.send(b, "withdraw-extension", extension=ext.pk).status_code, 302
        )
        self.send(b)
        self.assertEqual(
            self.send(b, "approve-extension", self.tech, extension=ext.pk).status_code,
            200,
        )
        self.assertEqual(b.extensions.first().state, E.PENDING)

    def test_decline_and_return_close_pending_reviews(self):
        b = self.booking()
        self.send(b)
        ext = b.extensions.get()
        self.assertEqual(
            self.send(b, "decline-extension", self.tech, extension=ext.pk).status_code,
            200,
        )
        self.assertEqual(
            self.send(
                b,
                "decline-extension",
                self.tech,
                extension=ext.pk,
                decision_note="Нужен для занятия",
            ).status_code,
            302,
        )
        self.assertIn(
            "Нужен для занятия", self.me.notifications.get(kind=K.REFUSED).text
        )
        self.send(b)
        self.assertEqual(
            self.send(b, "return", self.tech, result="good").status_code, 302
        )
        b.refresh_from_db()
        self.assertEqual(b.state, S.DONE)
        self.assertEqual(b.extensions.first().state, E.CANCELED)
        self.assertFalse(
            self.me.notifications.filter(kind__in=[K.DUE, K.LATE]).exists()
        )
        self.assertEqual(self.send(b).status_code, 200)

    def test_service_blocks_extension(self):
        b = self.booking()
        Work.objects.create(asset=self.a, reason="Осмотр")
        self.assertContains(self.send(b), "обслуживании")
        self.assertFalse(b.extensions.exists())

    def test_reminders_are_scheduled_once_and_disappear_after_return(self):
        b = self.booking(state=S.WAIT, issued=None, end=self.now + 30 * HOUR)
        self.assertEqual(self.send(b, "approve", self.tech).status_code, 302)
        self.assertEqual(
            self.send(
                b, "issue", self.head, kit=["Датчик"], code=self.a.code, recipient="1"
            ).status_code,
            302,
        )
        self.client.force_login(self.me)
        self.assertEqual(self.me.notifications.filter(kind=K.DUE).count(), 2)
        self.assertEqual(self.client.get(reverse("updates")).json()["unread"], 1)
        future = self.me.notifications.get(kind=K.LATE)
        self.assertEqual(
            self.client.post(reverse("read-notice", args=[future.pk])).status_code, 404
        )
        self.client.post(reverse("read-all"))
        self.assertFalse(inbox.visible(self.me).filter(read_at=None).exists())
        for hours, kind in [(6, K.DUE), (29, K.DUE), (31, K.LATE)]:
            with patch(
                "django.utils.timezone.now", return_value=self.now + hours * HOUR
            ):
                reminder = inbox.visible(self.me).get(read_at=None)
                self.assertEqual(reminder.kind, kind)
                self.assertEqual(
                    reminder.visible_at, min(self.now + hours * HOUR, b.end)
                )
        self.assertEqual(
            self.send(
                b, "return", self.tech, result="good", kit=["Датчик"]
            ).status_code,
            302,
        )
        self.assertEqual(self.me.notifications.count(), 1)

    def test_approval_and_refusal_have_one_message_per_kit(self):
        b, _ = self.pair()
        Booking.objects.all().update(state=S.WAIT, issued=None)
        self.send(b, "reject", self.tech, note="Занятие отменено")
        msg = self.me.notifications.get()
        self.assertEqual(msg.kind, K.DECLINED)
        self.assertIn("Занятие отменено", msg.text)
        self.client.force_login(self.other)
        self.assertEqual(
            self.client.post(reverse("read-notice", args=[msg.pk])).status_code, 404
        )
        self.assertNotContains(
            self.client.get(reverse("notifications")), "Занятие отменено"
        )
        self.client.force_login(self.me)
        self.assertRedirects(
            self.client.post(reverse("read-notice", args=[msg.pk])),
            reverse("booking", args=[b.pk]),
        )
        msg.refresh_from_db()
        self.assertIsNotNone(msg.read_at)
        self.assertNotContains(
            self.client.get(reverse("notifications"), {"show": "new"}),
            "Занятие отменено",
        )

    def test_employee_reply_and_loss_of_lab_access(self):
        ticket = Ticket.objects.create(subject="Проверка", user=self.me, lab=self.lab)
        url = reverse("ticket", args=[ticket.pk])
        self.client.post(url, {"body": "Можно вернуть раньше?"})
        self.assertTrue(inbox.visible(self.tech).exists())
        self.client.force_login(self.tech)
        self.client.post(url, {"body": "Да, приходите в 10"})
        self.tech.labs.clear()
        self.assertFalse(inbox.visible(self.tech).exists())
        self.client.force_login(self.me)
        self.assertContains(
            self.client.get(reverse("notifications")), "Да, приходите в 10"
        )
        msg = self.me.notifications.get(kind=K.REPLY)
        self.assertRedirects(
            self.client.post(reverse("read-notice", args=[msg.pk])), url
        )
