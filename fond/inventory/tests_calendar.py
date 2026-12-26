from datetime import timedelta

from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .availability import (
    current_status,
    midnight,
    selected_date,
    timetable,
    unavailable,
)
from .domain import apply_booking
from .models import Asset, Booking, Lab, Member, Ticket, Work


class CalendarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lab = Lab.objects.create(title="Оптика", room="А-1", pickup="Стойка")
        cls.other = Lab.objects.create(
            title="Другая лаборатория", room="Б-2", pickup="Стойка"
        )
        cls.asset = Asset.objects.create(
            lab=cls.lab, code="EQ-9", title="Лазер", kit="Прибор"
        )
        cls.hidden = Asset.objects.create(
            lab=cls.other, code="EQ-X", title="Закрытый прибор", kit="Прибор"
        )
        cls.student = Member.objects.create_user(username="a@sfedu.ru", name="Студент")
        cls.owner = Member.objects.create_user(
            username="b@sfedu.ru", name="Чужой получатель"
        )
        cls.tech = Member.objects.create_user(
            username="t@sfedu.ru", name="Лаборант", role="tech"
        )
        cls.tech.labs.add(cls.lab)

    def setUp(self):
        self.day = timezone.localdate() + timedelta(days=2)
        self.at = midnight(self.day) + timedelta(hours=10)
        self.end = self.at + timedelta(hours=2)

    def reserve(self, state, start=None, end=None):
        return Booking.objects.create(
            user=self.owner,
            asset=self.asset,
            start=start or self.at,
            end=end or self.end,
            purpose="Чужая цель",
            state=state,
        )

    def slots(self, user=None, day=None):
        return timetable([self.asset], day or self.day, user or self.student)["rows"][
            0
        ]["slots"]

    def test_wait_then_approval_and_adjacent_periods(self):
        b = self.reserve(Booking.State.WAIT)
        self.assertEqual(len(self.slots()), 1)
        apply_booking(self.tech, b.pk, "approve", QueryDict())
        free, busy, after = self.slots()
        self.assertEqual(
            [free["end"], busy["start"], busy["end"], after["start"]],
            [self.at, self.at, self.end, self.end],
        )
        self.assertEqual(
            unavailable(self.asset, self.end, self.end + timedelta(hours=1)), ""
        )
        self.assertTrue(unavailable(self.asset, self.at, self.end))
        self.assertEqual(current_status(self.asset, timezone.now()), "Доступен")
        self.assertIsNone(busy["booking"])
        self.assertEqual(self.slots(self.tech)[1]["booking"].pk, b.pk)
        apply_booking(self.owner, b.pk, "withdraw", QueryDict())
        self.assertEqual([s["kind"] for s in self.slots()], ["free"])

    def test_overnight_and_overdue_and_service(self):
        start = midnight(self.day) - timedelta(minutes=30)
        stop = midnight(self.day) + timedelta(minutes=30, seconds=17)
        self.reserve(Booking.State.READY, start, stop)
        busy, free = self.slots()
        self.assertEqual(busy["times"], "00:00–00:30")
        self.assertEqual(
            free["suggest_start"],
            (midnight(self.day) + timedelta(minutes=31)).strftime("%Y-%m-%dT%H:%M"),
        )
        delayed = self.reserve(
            Booking.State.OUT,
            timezone.now() - timedelta(days=2),
            timezone.now() - timedelta(days=1),
        )
        self.assertNotIn("free", [s["kind"] for s in self.slots()])
        self.assertIn("не закрыли", unavailable(self.asset, self.at, self.end))
        delayed.state = Booking.State.DONE
        delayed.save(update_fields=["state"])
        work = Work.objects.create(asset=self.asset, reason="Контроль")
        self.assertEqual(self.slots()[0]["kind"], "service")
        self.assertEqual(current_status(self.asset, timezone.now()), "На обслуживании")
        work.finished = timezone.now()
        work.save(update_fields=["finished"])
        self.assertIn("free", [s["kind"] for s in self.slots()])

    def test_filters_privacy_and_selected_interval(self):
        b = self.reserve(Booking.State.READY)
        query = {"date": self.day.isoformat(), "asset": self.asset.pk}
        self.client.force_login(self.student)
        page = self.client.get(reverse("calendar"), query)
        self.assertContains(page, self.asset.code)
        self.assertNotContains(page, self.owner.name)
        self.assertNotContains(page, b.number)
        self.assertNotContains(page, b.purpose)
        url = reverse("asset", args=[self.asset.pk])
        period = {
            "date": self.day.isoformat(),
            "start": self.at.strftime("%Y-%m-%dT%H:%M"),
            "end": self.end.strftime("%Y-%m-%dT%H:%M"),
        }
        self.assertContains(self.client.get(url, period), period["start"])
        reply = self.client.post(
            url + "?date=" + self.day.isoformat(),
            {**period, "purpose": "Сохранённая цель"},
        )
        self.assertContains(reply, "бронь или выдача")
        self.assertContains(reply, "Сохранённая цель")
        self.client.force_login(self.tech)
        page = self.client.get(
            reverse("calendar"), {"asset": self.hidden.pk, "date": self.day.isoformat()}
        )
        self.assertNotContains(page, self.hidden.code)
        self.assertContains(page, reverse("booking", args=[b.pk]))
        self.assertEqual(selected_date("9999-12-31"), timezone.localdate())
        self.assertEqual(selected_date("bad"), timezone.localdate())

    def test_private_booking_context_in_chat(self):
        b = self.reserve(Booking.State.READY)
        url = reverse("ticket-new") + f"?booking={b.pk}"
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.owner)
        self.client.post(url, {"subject": "Получение", "body": "Где забрать?"})
        t = Ticket.objects.get()
        self.assertEqual(
            (t.booking_id, t.asset_id, t.lab_id), (b.pk, self.asset.pk, self.lab.pk)
        )
        self.assertContains(
            self.client.get(reverse("ticket", args=[t.pk])),
            reverse("booking", args=[b.pk]),
        )

    def test_rolling_week_and_historical_return(self):
        day = timezone.localdate() - timedelta(days=2)
        start = midnight(day) + timedelta(hours=10)
        issued = start + timedelta(minutes=5)
        returned = start + timedelta(minutes=43)
        b = self.reserve(Booking.State.DONE, start, start + timedelta(hours=3))
        b.issued, b.returned = issued, returned
        b.save()
        cal = timetable([self.asset], day, self.owner, rolling=True)
        self.assertEqual(cal["days"][0], day)
        self.assertEqual(cal["days"][-1], day + timedelta(days=6))
        (slot,) = cal["rows"][0]["slots"]
        self.assertEqual((slot["kind"], slot["times"]), ("used", "10:05–10:43"))
        self.assertEqual(slot["booking"], b)
        self.assertEqual(unavailable(self.asset, self.at, self.end), "")

    def test_past_and_full_dates_do_not_default_to_today(self):
        self.client.force_login(self.student)
        url = reverse("asset", args=[self.asset.pk])
        yesterday = timezone.localdate() - timedelta(days=1)
        self.assertNotContains(
            self.client.get(url, {"date": yesterday.isoformat()}), 'id="request"'
        )
        self.reserve(
            Booking.State.READY,
            midnight(self.day),
            midnight(self.day) + timedelta(days=1),
        )
        page = self.client.get(url, {"date": self.day.isoformat()})
        self.assertNotContains(page, 'id="request"')
        self.assertContains(page, "свободного времени нет")

    def test_check_opened_during_request_preserves_purpose(self):
        self.client.force_login(self.student)
        Work.objects.create(asset=self.asset, reason="Контрольный осмотр")
        url = reverse("asset", args=[self.asset.pk])
        page = self.client.post(
            url,
            {
                "start": self.at.strftime("%Y-%m-%dT%H:%M"),
                "end": self.end.strftime("%Y-%m-%dT%H:%M"),
                "purpose": "Измерить длину волны",
            },
        )
        self.assertContains(page, "Измерить длину волны")
        self.assertContains(page, "На обслуживании")
        self.assertFalse(Booking.objects.exists())
