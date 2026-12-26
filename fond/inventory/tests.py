from datetime import timedelta
from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.core.exceptions import ValidationError
from .models import Asset, Booking, Lab, Member, Ticket, Work
from .domain import apply_booking, unavailable


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lab = Lab.objects.create(title="Физика", room="А-10", pickup="Стойка")
        cls.other = Lab.objects.create(title="Оптика", room="А-12", pickup="Стойка")
        cls.a = Asset.objects.create(
            code="EQ-001",
            title="Мультиметр",
            model="UT",
            purpose="Ток",
            lab=cls.lab,
            location="А-1",
            kit="Прибор, щупы",
        )
        cls.st = Member.objects.create_user(
            username="a@sfedu.ru", name="Аня", password=None
        )
        cls.tech = Member.objects.create_user(
            username="t@sfedu.ru", name="Олег", role="tech", password=None
        )
        cls.tech.labs.add(cls.lab)
        cls.stranger = Member.objects.create_user(
            username="s@sfedu.ru", name="Лена", password=None
        )
        cls.outside = Member.objects.create_user(
            username="b@sfedu.ru", name="Вера", role="tech", password=None
        )
        cls.outside.labs.add(cls.other)

    def reserve(self):
        now = timezone.now()
        return Booking.objects.create(
            user=self.st,
            asset=self.a,
            start=now - timedelta(minutes=1),
            end=now + timedelta(hours=1),
            purpose="Лабораторная работа",
        )

    def test_registration_is_immediate_and_student_only(self):
        response = self.client.post(
            reverse("register"),
            {
                "email": "New@sfedu.ru",
                "name": "Антон",
                "password": "one-project-pw",
                "role": "head",
            },
        )
        self.assertRedirects(response, reverse("catalog"))
        user = Member.objects.get(username="new@sfedu.ru")
        self.assertEqual(user.role, "student")
        self.assertTrue(user.check_password("one-project-pw"))
        self.assertEqual(self.client.get(reverse("team")).status_code, 403)
        self.client.post(reverse("logout"))
        self.client.post(
            reverse("register"),
            {"email": "user@example.com", "name": "Иван", "password": "one-project-pw"},
        )
        self.assertFalse(Member.objects.filter(username="user@example.com").exists())

    def test_issue_return_and_conflicts(self):
        b = self.reserve()
        second = self.reserve()
        apply_booking(self.tech, b.pk, "approve", QueryDict())
        with self.assertRaises(ValidationError):
            apply_booking(self.tech, second.pk, "approve", QueryDict())
        self.assertEqual(unavailable(self.a, b.end, b.end + timedelta(hours=1)), "")
        data = QueryDict(mutable=True)
        data.update({"code": self.a.code, "recipient": "on"})
        data.setlist("kit", self.a.parts)
        apply_booking(self.tech, b.pk, "issue", data)
        with self.assertRaises(ValidationError):
            apply_booking(self.tech, b.pk, "issue", data)
        data.setlist("kit", ["Прибор"])
        data["result"] = "defect"
        with self.assertRaises(ValidationError):
            apply_booking(self.tech, b.pk, "return", data)
        b.refresh_from_db()
        self.assertEqual(b.state, "out")
        data["note"] = "Отсутствуют щупы"
        apply_booking(self.tech, b.pk, "return", data)
        self.a.refresh_from_db()
        self.assertEqual(self.a.condition, "check")
        self.assertTrue(Work.objects.filter(source=b, finished=None).exists())
        self.assertEqual(b.events.count(), 3)

    def test_private_booking_and_chat(self):
        b = self.reserve()
        self.client.force_login(self.st)
        self.client.post(
            reverse("ticket-new"),
            {"lab": self.lab.pk, "subject": "О приборе", "body": "Где забрать?"},
        )
        ticket = Ticket.objects.get()
        for u in (self.stranger, self.outside):
            self.client.force_login(u)
            self.assertEqual(
                self.client.get(reverse("booking", args=[b.pk])).status_code, 404
            )
            self.assertEqual(
                self.client.post(
                    reverse("ticket", args=[ticket.pk]), {"body": "Чужой ответ"}
                ).status_code,
                404,
            )
        self.client.force_login(self.tech)
        self.client.post(reverse("ticket", args=[ticket.pk]), {"body": "В А-10"})
        self.client.force_login(self.st)
        self.assertContains(
            self.client.get(reverse("ticket", args=[ticket.pk])), "В А-10"
        )
        self.assertEqual(
            self.client.post(
                reverse("ticket", args=[ticket.pk]), {"action": "close"}
            ).status_code,
            403,
        )
        self.assertEqual(ticket.replies.count(), 2)

    def test_return_error_preserves_inspection(self):
        booking = self.reserve()
        booking.state = Booking.State.OUT
        booking.issued_kit = self.a.parts
        booking.save()
        self.client.force_login(self.tech)
        url = reverse("booking", args=[booking.pk])
        response = self.client.post(
            url, {"action": "return", "kit": ["Прибор"], "result": "defect"}
        )
        self.assertContains(response, "Опишите повреждение или недостачу.")
        self.assertEqual(response.context["selected_kit"], ["Прибор"])
        self.assertContains(response, '<option value="defect" selected>', html=False)
        booking.refresh_from_db()
        self.assertEqual(booking.state, Booking.State.OUT)
        self.assertFalse(Work.objects.filter(source=booking).exists())
