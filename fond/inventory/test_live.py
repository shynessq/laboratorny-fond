from datetime import date, timedelta
from uuid import uuid4

from django.http import QueryDict
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .availability import DAY, HOUR, midnight
from .date_panel import date_panel, month_step
from .domain import apply_booking, assets_for, service_asset
from .live import snapshot, stamp
from .models import Asset, Booking, Lab, Member, Watch, Work
from .waiting import watch_rows

S = Booking.State


class LiveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lab = Lab.objects.create(title="Физика", room="А-101")
        other = Lab.objects.create(title="Оптика", room="Б-204")
        cls.a = Asset.objects.create(lab=cls.lab, code="A-11", title="Амперметр")
        cls.b = Asset.objects.create(lab=cls.lab, code="A-12", title="Вольтметр")
        cls.c = Asset.objects.create(lab=other, code="B-01", title="Лазер")
        cls.me = Member.objects.create_user(username="me", name="Пользователь")
        cls.peer = Member.objects.create_user(username="other", name="Скрытое имя")
        cls.tech = Member.objects.create_user(username="staff", role="tech")
        cls.tech.labs.add(cls.lab)
        cls.day = timezone.localdate() + 2 * DAY
        cls.start = midnight(cls.day) + 10 * HOUR
        cls.end = cls.start + 2 * HOUR
        cls.action = reverse("calendar-action")

    def setUp(self):
        self.client.force_login(self.me)

    def hold(self, asset=None, **extra):
        data = dict(
            asset=asset or self.a,
            user=self.peer,
            start=self.start,
            end=self.end,
            state=S.READY,
            purpose="Чужая цель",
        )
        return Booking.objects.create(**(data | extra))

    def submit(self, action="watch", items=None, **extra):
        data = {
            "asset": [str(a.pk) for a in items or [self.a]],
            "action": action,
            "start": stamp(self.start),
            "end": stamp(self.end),
            "purpose": "Практикум",
            "key": str(uuid4()),
        }
        return self.client.post(self.action, data | extra)

    def pulse(self):
        return self.client.get(reverse("updates"), {"calendar": 1}).json()

    def month(self, **params):
        response = self.client.get(reverse("calendar"), {"date": self.day, **params})
        return response.context["panel"]

    def test_month_uses_full_scope_and_hides_other_borrowers(self):
        for i in range(14):
            Asset.objects.create(lab=self.lab, code=f"X-{i}", title="Микроскоп")
        self.hold(self.c)
        self.hold(Asset.objects.get(code="X-9"))
        # The number of queries does not grow with the number of dates or instruments.
        with self.assertNumQueries(3):
            panel = date_panel(self.me, self.day, assets=assets_for(self.me))
        self.assertEqual(panel["total"], 17)
        self.assertEqual(panel["selected"]["free"], 15)
        self.assertEqual(panel["markers"], set())
        scoped = self.month(q="микроскоп", page=2)
        self.assertEqual((scoped["total"], scoped["selected"]["busy"]), (14, 1))
        self.client.force_login(self.tech)
        self.assertEqual(self.month()["selected"]["free"], 15)
        self.assertEqual(self.month(q=self.c.code)["total"], 0)

    def test_month_counts_instruments_once_and_uses_half_open_intervals(self):
        left = midnight(self.day)
        self.hold(start=left, end=self.start)
        self.hold(start=self.start, end=left + DAY)
        self.hold(self.b, user=self.me, state=S.WAIT)
        self.hold(self.c, state=S.CANCEL)
        panel = self.month()
        self.assertEqual(panel["markers"], {self.day})
        cell = panel["selected"]
        self.assertEqual((cell["free"], cell["busy"], cell["partial"]), (2, 1, 0))
        single = self.month(q=self.a.code)
        self.assertEqual(single["selected"]["kind"], "full")
        self.assertEqual(single["markers"], set())
        following = self.month(q=self.a.code, date=self.day + DAY)
        self.assertEqual(following["selected"]["kind"], "clear")

    def test_month_checks_each_date_against_time_and_maintenance(self):
        self.hold()
        self.hold(self.a, start=self.start + DAY, end=self.start + DAY + HOUR)
        Work.objects.create(asset=self.b, reason="Проверка")
        self.hold(self.b)
        self.assertEqual(self.month()["unavailable"], 1)
        self.assertEqual(self.month()["selected"]["free"], 1)
        self.assertEqual(self.month(q=self.a.code)["selected"]["period"], "10:00–12:00")
        panel = self.month(**{"from": "11:00", "to": "13:00"})
        self.assertEqual(panel["selected"]["free"], 1)
        cells = {c["day"]: c for row in panel["rows"] for c in row}
        if self.day + DAY in cells:
            self.assertEqual(cells[self.day + DAY]["free"], 2)
        self.assertEqual(
            self.month(q=self.a.code, **{"from": "12:00", "to": "13:00"})["selected"][
                "free"
            ],
            1,
        )

    def test_month_overdue_return_and_actual_usage(self):
        old = timezone.localdate() - 3 * DAY
        issued = midnight(old) + HOUR
        self.hold(state=S.OUT, issued=issued, start=issued, end=issued + HOUR)
        self.hold(
            self.b,
            state=S.DONE,
            issued=issued,
            returned=issued + HOUR,
            start=issued,
            end=self.end,
        )
        self.assertEqual(self.month()["selected"]["busy"], 1)
        self.assertEqual(self.month(q=self.a.code)["selected"]["kind"], "full")
        past = self.month(date=old)["selected"]
        self.assertEqual((past["kind"], past["busy"]), ("past", 2))

    def test_month_filter_on_secondary_kit_instrument_keeps_one_agenda_entry(self):
        root = self.hold(user=self.me)
        self.hold(self.b, user=self.me, parent=root)
        panel = self.month(q=self.b.code)
        self.assertEqual(panel["count"], 1)
        self.assertEqual(panel["agenda"][0]["booking"], root)
        self.assertEqual(panel["selected"]["partial"], 1)

    def test_default_view_shows_real_days_and_keeps_alternate_views(self):
        url = reverse("calendar")
        page = self.client.get(url, {"date": "2028-02-29", "q": self.a.code})
        self.assertTrue(page.context["by_date"])
        self.assertContains(page, 'data-day="2028-02-29"')
        self.assertContains(page, 'aria-current="date"', count=1)
        self.assertContains(page, 'id="date-panel"', count=1)
        self.assertContains(page, 'data-duration="90"')
        self.assertNotContains(page, 'class="week-table week-view"')
        for view in ("hours", "week"):
            view_page = self.client.get(url, {"date": self.day, "view": view})
            self.assertFalse(view_page.context["by_date"])
            self.assertNotContains(view_page, 'id="date-panel"')
            self.assertContains(view_page, 'id="day-board"')
        fragment = self.client.get(url, {"date": self.day}, HTTP_X_CALENDAR="schedule")
        self.assertContains(fragment, 'id="date-panel"', count=1)
        self.assertContains(fragment, 'id="schedule"', count=1)

    def test_month_navigation_handles_month_lengths_and_year_rollover(self):
        self.assertEqual(month_step(date(2028, 1, 31), 1), date(2028, 2, 29))
        self.assertEqual(month_step(date(2027, 3, 31), -1), date(2027, 2, 28))
        self.assertEqual(month_step(date(2026, 12, 31), 1), date(2027, 1, 31))
        self.assertEqual(month_step(date(2027, 1, 1), -1), date(2026, 12, 1))
        for value in ("0001-01-21", "9999-12-10", "bad"):
            self.assertEqual(
                self.client.get(reverse("calendar"), {"date": value}).status_code, 200
            )

    def test_panel_marks_only_own_dates_and_clips_at_midnight(self):
        mine = self.hold(user=self.me, end=midnight(self.day + DAY))
        self.hold(self.b, user=self.me, parent=mine, end=midnight(self.day + DAY))
        self.hold(self.c, start=self.start + DAY, end=self.end + DAY)
        self.hold(
            self.a,
            user=self.me,
            start=self.start + DAY,
            end=self.end + DAY,
            state=S.CANCEL,
        )
        with self.assertNumQueries(1):
            panel = date_panel(self.me, self.day)
            self.assertEqual(panel["agenda"][0]["booking"].summary, mine.summary)
        self.assertEqual(panel["count"], 1)
        self.assertEqual(panel["agenda"][0]["end"], "24:00")
        self.assertEqual(panel["markers"], {self.day})
        self.assertEqual(date_panel(self.me, self.day + DAY)["count"], 0)
        self.assertNotIn(
            self.day + DAY, date_panel(self.tech, self.day + DAY)["markers"]
        )

    def test_staff_agenda_respects_labs_and_one_multi_day_booking(self):
        self.hold(self.a, start=self.start - DAY, end=self.end + DAY)
        self.hold(self.c)
        panel = date_panel(self.tech, self.day)
        self.assertEqual(panel["count"], 1)
        self.assertEqual(
            (panel["agenda"][0]["start"], panel["agenda"][0]["end"]), ("00:00", "24:00")
        )
        self.tech.labs.add(self.c.lab)
        self.assertEqual(date_panel(self.tech, self.day)["count"], 2)
        self.assertEqual(date_panel(self.tech, self.day, self.c.lab)["count"], 1)

    def test_cancel_awakens_watch_and_rebooking_rechecks_it(self):
        b = self.hold()
        watch_id = self.submit().json()["watch"]
        self.assertFalse(self.submit().json()["created"])
        self.assertEqual(self.pulse()["watching"], [watch_id])
        self.assertFalse(self.pulse()["available"])
        version = self.pulse()["version"]
        apply_booking(self.peer, b.pk, "withdraw", {})
        self.assertNotEqual(version, self.pulse()["version"])
        self.assertEqual(self.pulse()["available"][0]["id"], watch_id)
        self.assertContains(self.client.get(reverse("waiting")), "К заявке")
        self.assertEqual(self.submit().status_code, 409)
        other = self.hold()
        self.assertFalse(self.pulse()["available"])
        self.assertEqual(self.submit("book").status_code, 409)
        self.assertEqual(Watch.objects.count(), 1)
        apply_booking(self.peer, other.pk, "withdraw", {})
        self.assertEqual(self.submit("book").status_code, 200)
        self.assertFalse(Watch.objects.exists())

    def test_later_start_does_not_cancel_a_longer_watch(self):
        now = timezone.localtime().replace(second=0, microsecond=0)
        loan = self.hold(start=now - HOUR, end=now + 3 * HOUR)
        sub = self.submit(start=stamp(now), end=stamp(now + 2 * HOUR)).json()["watch"]
        apply_booking(self.peer, loan.pk, "withdraw", {})
        result = self.submit("book", start=stamp(now + HOUR), end=stamp(now + 2 * HOUR))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.pulse()["watching"], [sub])

    def test_repair_blocks_early_return_until_finished(self):
        now = timezone.localtime().replace(second=0, microsecond=0)
        loan = self.hold(
            start=now - HOUR, end=now + 3 * HOUR, issued=now - HOUR, state=S.OUT
        )
        self.submit(start=stamp(now), end=stamp(now + HOUR))
        apply_booking(
            self.tech, loan.pk, "return", QueryDict("result=defect&note=probe")
        )
        self.assertEqual(len(watch_rows(self.me)), 1)
        self.assertFalse(self.pulse()["available"])
        service_asset(self.tech, self.a, "Проверен", finish=True, result="good")
        self.assertTrue(self.pulse()["available"])

    def test_early_return_offers_only_remaining_time(self):
        now = timezone.localtime().replace(second=0, microsecond=0)
        b = self.hold(
            start=now - 2 * HOUR, end=now + HOUR, state=S.OUT, issued=now - HOUR
        )
        w = Watch.objects.create(
            user=self.me, start=now - HOUR, end=now + HOUR, item_key=str(self.a.pk)
        )
        w.items.set([self.a])
        self.assertFalse(self.pulse()["available"])
        apply_booking(self.tech, b.pk, "return", QueryDict("result=good"))
        self.assertTrue(self.pulse()["available"])
        initial = self.client.get(reverse("calendar"), {"watch": w.pk}).context[
            "current"
        ]["initial"]
        self.assertEqual(initial["start"], stamp(now))
        self.assertEqual(
            self.submit("book", start=initial["start"], end=initial["end"]).status_code,
            200,
        )
        self.assertFalse(Watch.objects.exists())

    def test_kit_watch_ignores_order_waiting_and_adjacent_holds(self):
        self.hold(state=S.WAIT)
        self.hold(start=self.end, end=self.end + HOUR)
        b = self.hold(self.b, start=self.start + HOUR)
        self.assertEqual(self.submit(items=[self.b, self.a]).status_code, 200)
        self.assertFalse(self.submit(items=[self.a, self.b]).json()["created"])
        self.assertFalse(self.pulse()["available"])
        service_asset(self.tech, self.a, "Калибровка")
        apply_booking(self.peer, b.pk, "withdraw", {})
        self.assertFalse(self.pulse()["available"])
        service_asset(self.tech, self.a, "Исправен", True, "good")
        self.assertEqual(len(self.pulse()["available"]), 1)
        self.assertEqual(self.submit("book", items=[self.a, self.b]).status_code, 200)
        self.assertEqual(Booking.objects.filter(user=self.me).count(), 2)
        self.assertFalse(Watch.objects.exists())

    def test_expired_entries_are_hidden_and_not_fulfillable(self):
        b = self.hold()
        self.submit()
        w = Watch.objects.get()
        w.start, w.end = timezone.now() - 2 * HOUR, timezone.now() - HOUR
        w.save()
        self.assertFalse(self.pulse()["watching"])
        self.assertIsNone(
            self.client.get(reverse("calendar"), {"watch": w.pk}).context["current"][
                "initial"
            ]
        )
        self.assertEqual(
            self.submit("book", start=stamp(w.start), end=stamp(w.end)).status_code, 409
        )
        self.assertEqual(Booking.objects.get().pk, b.pk)

    def test_leave_and_privacy(self):
        self.hold()
        pk = self.submit().json()["watch"]
        url = reverse("unwatch", args=[pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.force_login(self.peer)
        self.assertFalse(self.pulse()["watching"])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertIsNone(
            self.client.get(reverse("calendar"), {"watch": pk}).context["current"][
                "initial"
            ]
        )
        self.client.force_login(self.me)
        self.assertRedirects(self.client.post(url), reverse("waiting"))
        self.assertFalse(Watch.objects.exists())

    def test_employee_scope_and_csrf(self):
        self.client.force_login(self.tech)
        self.assertEqual(self.client.get(reverse("waiting")).status_code, 403)
        for action in ["check", "watch", "move", "book"]:
            self.assertEqual(self.submit(action).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("compare"), {"asset": self.c.pk}).status_code, 400
        )
        self.assertNotContains(self.client.get(reverse("calendar")), self.c.title)
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.me)
        self.assertEqual(guarded.post(self.action, {"action": "book"}).status_code, 403)
        self.assertEqual(Client().get(reverse("updates")).status_code, 302)

    def test_live_fragments_private_and_no_cache(self):
        b = self.hold()
        p = self.client.get(
            reverse("calendar"), {"date": self.day}, HTTP_X_CALENDAR="schedule"
        )
        self.assertContains(p, 'id="day-data"')
        self.assertNotContains(p, "<html")
        self.assertNotContains(p, self.peer.name)
        self.assertNotContains(p, b.number)
        self.assertNotContains(p, b.purpose)
        self.assertContains(p, "Уведомить")
        self.assertIn("no-store", p.headers["Cache-Control"])
        pending = self.hold(self.b, user=self.me, state=S.WAIT)
        rows = self.client.post(
            reverse("compare"), {"asset": [self.a.pk, self.b.pk], "date": self.day}
        ).json()["rows"]
        self.assertNotIn(b.number, str(rows))
        self.assertIn(pending.number, str(rows))
        self.assertEqual(
            next(block for block in rows[1]["blocks"] if block["type"] == "pending")[
                "move"
            ]["id"],
            pending.pk,
        )

    def test_booking_idempotency_scope_and_corrupt_input(self):
        key = str(uuid4())
        for _ in range(2):
            self.assertEqual(
                self.submit("book", items=[self.a, self.b], key=key).status_code, 200
            )
        self.assertEqual(Booking.objects.count(), 2)
        self.assertEqual(self.submit("book", key=key).status_code, 409)
        self.client.force_login(self.peer)
        self.assertEqual(self.submit("book", key=key).status_code, 409)
        self.assertEqual(self.submit("book", items=[self.a, self.c]).status_code, 409)
        for bad in [
            {"start": "2028-02-31T12:15"},
            {"start": stamp(self.end)},
            {"asset": "bogus"},
            {"asset": []},
            {"key": "not-valid"},
            {"purpose": " "},
        ]:
            self.assertEqual(self.submit("book", **bad).status_code, 409)
        self.assertEqual(Booking.objects.count(), 2)

    def test_move_is_atomic_requires_new_approval_and_releases_old_time(self):
        b = self.hold(user=self.me, bundle_name="Набор")
        line = self.hold(self.b, user=self.me, parent=b)
        busy = self.hold(self.b, start=self.end, end=self.end + HOUR)
        self.client.force_login(self.peer)
        self.submit()
        data = dict(
            move=b.pk,
            original=snapshot(b),
            start=stamp(self.start + HOUR),
            end=stamp(self.end + HOUR),
        )
        self.assertEqual(self.submit("move", **data).status_code, 409)
        self.client.force_login(self.me)
        self.assertEqual(self.submit("move", **data).status_code, 409)
        self.assertEqual(
            self.submit("move", **(data | {"move": line.pk})).status_code, 409
        )
        self.assertFalse(b.events.exists())
        b.refresh_from_db()
        self.assertEqual(b.state, S.READY)
        apply_booking(self.peer, busy.pk, "withdraw", {})
        self.assertEqual(self.submit("move", **data).status_code, 200)
        self.assertEqual(self.submit("move", **data).status_code, 409)
        for entry in [b, line]:
            entry.refresh_from_db()
            self.assertEqual(entry.state, S.WAIT)
            self.assertEqual(entry.start, self.start + HOUR)
            self.assertEqual(entry.end, self.end + HOUR)
            self.assertIn("Перенос", entry.events.get().text)
        self.assertTrue(watch_rows(self.peer)[0].ready)

    def test_overdue_service_and_nonmovable_rows(self):
        held = self.hold(
            state=S.OUT, start=timezone.now() - 2 * HOUR, end=timezone.now() - HOUR
        )
        self.assertEqual(self.submit("book").status_code, 409)
        self.assertEqual(self.submit().status_code, 200)
        self.assertFalse(self.pulse()["available"])
        other = self.hold(self.b, user=self.me, state=S.WAIT)
        Work.objects.create(asset=self.b, reason="Проверка")
        self.assertEqual(
            self.submit(
                "move",
                move=other.pk,
                original=snapshot(other),
                start=stamp(self.end),
                end=stamp(self.end + HOUR),
            ).status_code,
            409,
        )
        self.client.force_login(self.peer)
        self.assertEqual(
            self.submit("move", move=held.pk, original=snapshot(held)).status_code, 409
        )

    def test_list_queries_do_not_grow_per_subscription(self):
        self.hold()
        for minute in range(8):
            self.submit(start=stamp(self.start + timedelta(minutes=minute)))
        with self.assertNumQueries(4):
            rows = watch_rows(self.me)
        self.assertEqual(len(rows), 8)
