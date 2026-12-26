from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .availability import midnight
from .models import Asset, Booking, Lab, Member, Work
from .planner import PAGE_SIZE, planner, read_window


class PlannerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lab = Lab.objects.create(title="Электроника", room="А-103")
        cls.other = Lab.objects.create(title="Оптика", room="В-205")
        cls.student = Member.objects.create_user(username="a@sfedu.ru", name="Студент")
        cls.tech = Member.objects.create_user(username="t@sfedu.ru", role="tech")
        cls.tech.labs.add(cls.lab)
        cls.head = Member.objects.create_user(username="h@sfedu.ru", role="head")
        cls.head.labs.add(cls.lab, cls.other)
        cls.day = timezone.localdate() + timedelta(days=1)
        cls.date = cls.day.isoformat()
        cls.start = midnight(cls.day) + timedelta(hours=9)
        cls.asset = Asset.objects.create(
            lab=cls.lab, title="Мультиметр", model="UT61E", code="EQ-041"
        )
        cls.private = Asset.objects.create(
            lab=cls.other, title="Спектрометр", code="OPT-01"
        )
        cls.url = reverse("calendar")

    def book(self, start, end, state=Booking.State.READY):
        return Booking.objects.create(
            user=self.head,
            asset=self.asset,
            start=start,
            end=end,
            purpose="Только участникам",
            state=state,
        )

    def test_scoped_navigation_and_theme_controls(self):
        for user in [self.student, self.tech, self.head]:
            self.client.force_login(user)
            page = self.client.get(self.url)
            self.assertContains(page, "data-theme-picker", count=2)
            self.assertNotContains(page, "Системная")
            self.assertNotContains(page, ">Ещё<")
            self.assertContains(page, reverse("labs"))
            self.assertContains(page, reverse("tickets"))
            labs = self.client.get(reverse("labs"))
            self.assertEqual(reverse("team") in labs.content.decode(), user.head)
            self.assertEqual(
                reverse("maintenance") in labs.content.decode(), user.employee
            )

    def test_pagination_is_bounded_and_search_runs_before_slicing(self):
        Asset.objects.bulk_create(
            [
                Asset(
                    lab=self.lab, title="Генератор", model=f"Л-{i}", code=f"MAC-{i:04d}"
                )
                for i in range(310)
            ]
        )
        with self.assertNumQueries(5):
            out = planner(self.tech, {"page": "25", "date": self.date})
        self.assertEqual(len(out["cal"]["rows"]), PAGE_SIZE)
        self.assertEqual(out["page"].paginator.count, 311)
        out = planner(self.tech, {"q": "гЕнеРатор MAC-0309"})
        self.assertEqual(out["cal"]["rows"][0]["asset"].code, "MAC-0309")
        self.assertEqual(out["page"].paginator.count, 1)
        self.assertFalse(planner(self.tech, {"q": "OPT-01"})["cal"]["rows"])
        self.assertFalse(planner(self.tech, {"q": "спектрометр"})["cal"]["rows"])
        self.assertFalse(planner(self.tech, {"q": ".*"})["cal"]["rows"])

    def test_time_filter_handles_touching_ranges_and_service(self):
        q = {"q": "UT61E", "date": self.date, "from": "10:00", "to": "11:45"}
        self.book(self.start, self.start + timedelta(hours=1))
        self.book(
            self.start + timedelta(hours=2, minutes=45), self.start + timedelta(hours=4)
        )
        self.book(self.start, self.start + timedelta(hours=3), Booking.State.WAIT)
        self.assertFalse(planner(self.student, dict(q, to="11:46"))["cal"]["rows"])
        left = planner(self.student, q)["cal"]["rows"][0]["cells"][0]
        self.assertEqual(
            (left["start"], left["end"]), (self.date + "T10:00", self.date + "T11:45")
        )
        self.client.force_login(self.student)
        page = self.client.get(self.url, q)
        self.assertContains(page, f"start={self.date}T10:00&amp;end={self.date}T11:45")
        Work.objects.create(asset=self.asset, reason="Проверка")
        self.assertFalse(planner(self.student, q)["cal"]["rows"])

    def test_invalid_times_and_overdue(self):
        for a, b in [
            ("11:00", "10:59"),
            ("", "10:00"),
            ("25:40", "26:00"),
            ("12:30", "12:30"),
            ("08:٠١", "10:00"),
        ]:
            self.assertTrue(read_window(self.day, a, b)[1])
        self.assertTrue(read_window(self.day - timedelta(days=2), "10:00", "11:00")[1])
        now = timezone.now()
        self.book(now - timedelta(hours=2), now - timedelta(hours=1), Booking.State.OUT)
        query = {"q": "EQ-041", "date": self.date, "from": "10:00", "to": "11:00"}
        self.assertFalse(planner(self.student, query)["cal"]["rows"])

    def test_busy_day_preserves_the_full_schedule_and_privacy(self):
        for i in range(6):
            start = self.start + timedelta(hours=i)
            self.book(start, start + timedelta(minutes=30))
        query = {"q": "EQ-041", "date": self.date}
        self.client.force_login(self.student)
        page = self.client.get(self.url, query)
        self.assertNotContains(page, "Только участникам")
        self.assertNotContains(
            page, reverse("booking", args=[Booking.objects.first().pk])
        )
        cell = page.context["cal"]["rows"][0]["cells"][0]
        self.assertEqual(cell["kind"], "partial")
        self.assertEqual(len(cell["slots"]), 13)
        self.assertContains(page, 'class="day-detail"', count=1)
        self.assertContains(page, 'class="slot busy"', count=6)
        self.client.force_login(self.tech)
        page = self.client.get(self.url, query)
        self.assertContains(page, reverse("booking", args=[Booking.objects.first().pk]))
