from datetime import timedelta

from django.core.exceptions import ValidationError
from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .bundles import common_periods, shared_schedule, submit_selection, update_selection
from .domain import apply_booking
from .models import Asset, Booking, Event, Kit, Lab, Member, Selection, Work


class KitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lab = Lab.objects.create(title="Физика", room="А-1")
        other = Lab.objects.create(title="Химия", room="Б-2")
        cls.student = Member.objects.create_user(username="student", name="Аня")
        cls.tech = Member.objects.create_user(username="tech", role="tech", name="Олег")
        cls.tech.labs.add(cls.lab)
        cls.outside = Member.objects.create_user(username="outside", role="head")
        cls.outside.labs.add(other)
        cls.a, cls.b, cls.c, cls.foreign = [
            Asset.objects.create(
                lab=lab, title=name, code=f"EQ-{i}", kit="Прибор, чехол"
            )
            for i, (lab, name) in enumerate(
                [
                    (cls.lab, "Осциллограф"),
                    (cls.lab, "Мультиметр"),
                    (cls.lab, "Датчик"),
                    (other, "Весы"),
                ]
            )
        ]
        cls.preset = Kit.objects.create(title="Измерения", lab=cls.lab)
        cls.preset.items.set([cls.a, cls.b])

    def setUp(self):
        self.client.force_login(self.student)
        self.now = timezone.localtime().replace(second=0, microsecond=0)
        self.data = {
            "start": self.now,
            "end": self.now + timedelta(hours=1),
            "purpose": "Опыт",
        }
        update_selection(
            self.student, "", "replace", [self.a, self.b], self.preset.title
        )
        self.rev = Selection.objects.get(user=self.student).revision

    def send(self):
        return submit_selection(self.student, self.rev, self.data)

    def advance(self, b, action, data=None):
        return apply_booking(self.tech, b.pk, action, data or QueryDict())

    def checklist(self, b):
        data = QueryDict(mutable=True)
        data["recipient"] = "on"
        for line in b.lines:
            data[f"code_{line.pk}"] = line.asset.code
            data.setlist(f"kit_{line.pk}", line.asset.parts)
            data[f"result_{line.pk}"] = "good"
        return data

    def test_intersection_boundaries_and_busy_days(self):
        def window(a, b):
            return {"kind": "free", "start": a, "end": b}

        self.assertEqual(
            common_periods([[window(1, 3), window(4, 7)], [window(3, 5)]]), [(4, 5)]
        )
        day = self.now.date() + timedelta(days=2)
        start = self.now.replace(hour=0, minute=0) + timedelta(days=2)
        for asset, left, right in [(self.a, 9, 12), (self.b, 11, 17)]:
            Booking.objects.create(
                asset=asset,
                user=self.student,
                state="ready",
                start=start + timedelta(hours=left),
                end=start + timedelta(hours=right),
            )
        _, slots = shared_schedule([self.a, self.b], day, self.student)
        self.assertEqual([s["times"] for s in slots], ["00:00–09:00", "17:00–24:00"])
        Work.objects.create(asset=self.b, reason="Проверка")
        _, slots = shared_schedule([self.a, self.b], day, self.student)
        self.assertFalse(slots)

    def test_checkout_is_idempotent_and_search_includes_companions(self):
        b = self.send()
        self.assertEqual(self.send().pk, b.pk)
        self.assertFalse(Selection.objects.exists())
        self.assertEqual(b.companions.get().number, b.number)
        self.assertEqual(Booking.objects.count(), 2)
        for query in ("", "мультиметр", "EQ-1", "измерения"):
            response = self.client.get(reverse("bookings"), {"q": query})
            self.assertEqual(response.context["rows"], [b])
        self.assertRedirects(
            self.client.get(reverse("booking", args=[b.companions.get().pk])),
            reverse("booking", args=[b.pk]),
        )

    def test_draft_is_atomic_across_tabs_and_labs(self):
        with self.assertRaises(ValidationError):
            update_selection(self.student, str(self.rev), "add", [self.foreign])
        update_selection(self.student, str(self.rev), "add", [self.c])
        with self.assertRaises(ValidationError):
            self.send()
        self.assertEqual(Selection.objects.get().items.count(), 3)
        self.assertFalse(Booking.objects.exists())

    def test_conflict_mid_submission_preserves_draft(self):
        Work.objects.create(asset=self.b, reason="Проверка")
        with self.assertRaisesMessage(ValidationError, self.b.code):
            self.send()
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(Selection.objects.get().items.count(), 2)

    def test_approval_and_issue_fail_as_a_unit(self):
        b = self.send()
        rival = Booking.objects.create(
            asset=self.b, state="ready", user=self.student, **self.data
        )
        with self.assertRaisesMessage(ValidationError, self.b.code):
            self.advance(b, "approve")
        self.assertEqual(Booking.objects.filter(state="wait").count(), 2)
        self.assertEqual(Event.objects.count(), 2)
        rival.delete()
        self.advance(b, "approve")
        checks = self.checklist(b)
        del checks[f"code_{b.companions.get().pk}"]
        with self.assertRaisesMessage(ValidationError, self.b.code):
            self.advance(b, "issue", checks)
        self.assertEqual(Booking.objects.filter(state="ready", issued=None).count(), 2)
        self.assertEqual(Event.objects.count(), 4)

    def test_missing_part_requires_note_and_only_blocks_one_asset(self):
        b = self.send()
        self.advance(b, "approve")
        checks = self.checklist(b)
        self.advance(b, "issue", checks)
        second = b.companions.get()
        checks.setlist(f"kit_{second.pk}", ["Прибор"])
        with self.assertRaisesMessage(ValidationError, second.asset.code):
            self.advance(b, "return", checks)
        self.assertEqual(Booking.objects.filter(state="out", returned=None).count(), 2)
        checks[f"note_{second.pk}"] = "Нет чехла"
        self.advance(b, "return", checks)
        self.assertEqual(Booking.objects.filter(state="done").count(), 2)
        self.assertEqual(Work.objects.get().asset, self.b)
        self.assertEqual(Work.objects.get().source, second)
        self.assertEqual(Asset.objects.get(pk=self.a.pk).condition, "good")
        self.assertEqual(Asset.objects.get(pk=self.b.pk).condition, "check")

    def test_permissions_and_withdrawal(self):
        b = self.send()
        self.assertEqual(self.client.get(reverse("kit-new")).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse("booking", args=[b.companions.get().pk]), {"action": "withdraw"}
            ).status_code,
            403,
        )
        self.client.force_login(self.outside)
        self.assertEqual(
            self.client.get(reverse("booking", args=[b.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.get(reverse("kit-edit", args=[self.preset.pk])).status_code, 404
        )
        self.assertEqual(self.client.get(reverse("checkout")).status_code, 403)
        apply_booking(self.student, b.pk, "withdraw", QueryDict())
        self.assertEqual(Booking.objects.filter(state="cancel").count(), 2)

    def test_editing_preset_preserves_old_bookings(self):
        b = self.send()
        self.client.force_login(self.tech)
        edit = reverse("kit-edit", args=[self.preset.pk])
        for bad in ([self.foreign.pk, self.a.pk], [self.b.pk]):
            response = self.client.post(edit, {"title": "Новый", "items": bad})
            self.assertTrue(response.context["form"].errors)
        self.assertRedirects(
            self.client.post(edit, {"title": "Новый", "items": [self.a.pk, self.c.pk]}),
            reverse("kits"),
        )
        b.refresh_from_db()
        self.assertEqual(b.bundle_name, "Измерения")
        self.assertEqual(b.companions.get().asset, self.b)
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse("kits")), "Новый")
        response = self.client.post(
            reverse("selection"), {"action": "replace", "preset": self.preset.pk}
        )
        self.assertEqual(response.status_code, 404)

    def test_sidebar_is_independent_of_sample_kits(self):
        Selection.objects.all().delete()
        response = self.client.get(reverse("catalog"))
        self.assertNotContains(response, self.preset.title)
        self.assertContains(response, 'class="kit-signature"')
        self.assertContains(response, 'class="cover-link" href="/kits/"')
        Kit.objects.update(active=False)
        response = self.client.get(reverse("catalog"))
        self.assertNotContains(response, "Готовые комплекты")
        self.assertContains(response, 'class="cover-link" href="#devices"')
        self.assertContains(response, "Собрать комплект")

    def test_kit_search_respects_visibility_and_combines_fields(self):
        private = Kit.objects.create(title="Скрытый набор", lab=self.lab, active=False)
        private.items.set([self.a, self.b])
        another = Kit.objects.create(
            title="Набор другой лаборатории", lab=self.foreign.lab
        )
        another.items.set([self.foreign])
        path = reverse("kits")
        for query in ("иЗмЕреНИЯ", "МУЛЬТИМЕТР", "Физика eq-1", "А-1"):
            response = self.client.get(path, {"q": query})
            self.assertEqual(list(response.context["kits"]), [self.preset])
        self.client.force_login(self.tech)
        response = self.client.get(path, {"q": "набор"})
        self.assertEqual(list(response.context["kits"]), [private])
        self.assertNotContains(response, another.title)
        response = self.client.get(path, {"q": "несуществующий"})
        self.assertContains(response, "Сбросить поиск")

    def test_more_than_ten_kits_keep_query_and_page(self):
        for i in range(12):
            kit = Kit.objects.create(title=f"Стенд {i}", lab=self.lab)
            kit.items.set([self.a, self.c])
        path = reverse("kits")
        first = self.client.get(path, {"q": "eq-2"})
        self.assertEqual(len(first.context["kits"]), 10)
        self.assertContains(first, "q=eq-2&amp;page=2")
        result = self.client.get(path, {"q": "eq-2", "page": "2"})
        self.assertEqual(len(result.context["kits"]), 2)
        self.assertContains(result, "Стенд 11")
        self.assertNotContains(result, self.preset.title)

    def test_selected_window_excludes_busy_and_serviced_sets(self):
        day = self.now.date() + timedelta(days=2)
        start = self.now.replace(hour=10, minute=0) + timedelta(days=2)
        hold = Booking.objects.create(
            user=self.student,
            asset=self.b,
            start=start,
            end=start + timedelta(hours=1),
            state="ready",
        )
        url = reverse("kits")
        params = {"date": day, "from": "09:30", "to": "10:30", "free": "1"}
        self.assertEqual(
            self.client.get(url, params).context["kits"].paginator.count, 0
        )
        params["to"] = "10:00"
        response = self.client.get(url, params)
        self.assertEqual(response.context["kits"].paginator.count, 1)
        hold.delete()
        work = Work.objects.create(asset=self.a, reason="Проверка")
        self.assertEqual(
            self.client.get(url, params).context["kits"].paginator.count, 0
        )
        work.delete()
        self.assertContains(
            self.client.get(url, dict(params, to="09:00")), "Возврат должен быть позже"
        )
        self.assertContains(
            self.client.get(url, dict(params, date="bad")), "Проверьте дату"
        )
        self.assertFalse(
            self.client.get(url, dict(params, lab=self.foreign.lab_id)).context["kits"]
        )

    def test_period_goes_to_checkout_and_swap_preserves_original(self):
        day = self.now.date() + timedelta(days=3)
        response = self.client.post(
            reverse("selection"),
            {
                "action": "replace",
                "preset": self.preset.pk,
                "revision": str(self.rev),
                "date": day,
                "from": "13:15",
                "to": "14:45",
            },
            follow=True,
        )
        self.assertEqual(response.context["form"].initial["start"], f"{day}T13:15")
        self.assertEqual(response.context["form"].initial["end"], f"{day}T14:45")
        chosen = response.context["slots"][0]
        self.assertEqual(chosen["suggest_start"], f"{day}T13:15")
        self.assertEqual(chosen["suggest_end"], f"{day}T14:45")
        self.assertFalse(chosen["immediate"])
        url = reverse("swap", args=[self.b.pk]) + "?" + response.request["QUERY_STRING"]
        rev = str(Selection.objects.get().revision)
        self.assertEqual(list(self.client.get(url).context["items"]), [self.c])
        for bad in (self.a, self.foreign):
            self.client.post(url, {"asset": bad.pk, "revision": rev})
            self.assertEqual(str(Selection.objects.get().revision), rev)
        result = self.client.post(
            url, {"asset": self.c.pk, "revision": rev}, follow=True
        )
        self.assertEqual(result.context["form"].initial["end"], f"{day}T14:45")
        self.assertSetEqual(set(Selection.objects.get().items.all()), {self.a, self.c})
        self.assertSetEqual(set(self.preset.items.all()), {self.a, self.b})

    def test_swap_rechecks_hold_when_posted(self):
        url = reverse("swap", args=[self.b.pk])
        self.assertContains(self.client.get(url), self.c.code)
        Booking.objects.create(
            user=self.student, asset=self.c, state="ready", **self.data
        )
        self.client.post(url, {"asset": self.c.pk, "revision": str(self.rev)})
        self.assertSetEqual(set(Selection.objects.get().items.all()), {self.a, self.b})

    def test_paginated_catalog_and_secure_picker(self):
        assets = [
            Asset.objects.create(
                title=f"Датчик {i}",
                model="Модель",
                code=f"NEW-{i:02}",
                lab=self.lab,
                location="Закрытая полка",
                kit="Коробка",
            )
            for i in range(32)
        ]
        url = reverse("catalog")
        first = self.client.get(url, {"q": "датчик"})
        self.assertEqual(len(first.context["assets"]), 24)
        self.assertEqual(first.context["assets"].paginator.count, 33)
        self.assertNotContains(first, assets[-1].code)
        self.assertContains(
            self.client.get(url, {"q": "датчик", "page": "2"}), assets[-1].code
        )
        self.assertNotContains(self.client.get(url, {"q": "Закрытая"}), assets[0].code)
        picker_url = reverse("kit-picker")
        self.assertEqual(
            self.client.get(picker_url, {"lab": self.lab.pk}).status_code, 403
        )
        self.client.force_login(self.tech)
        self.assertEqual(
            self.client.get(picker_url, {"lab": self.foreign.lab.pk}).status_code, 404
        )
        page = self.client.get(picker_url, {"lab": self.lab.pk, "q": "закрытая"})
        self.assertEqual(page.context["devices"].paginator.count, 32)
        self.assertEqual(len(page.context["devices"]), 12)
        self.assertNotContains(self.client.get(reverse("kit-new")), assets[-1].code)
        self.assertContains(
            self.client.get(picker_url, {"lab": self.lab.pk, "q": "NEW-31"}),
            assets[-1].code,
        )
        self.assertRedirects(
            self.client.post(
                reverse("kit-new"),
                {
                    "title": "Разные страницы",
                    "items": [assets[0].pk, assets[-1].pk],
                    "active": "on",
                },
            ),
            reverse("kits"),
        )
        self.assertEqual(Kit.objects.get(title="Разные страницы").items.count(), 2)

    def test_long_kit_is_previewed_and_has_a_private_searchable_contents_page(self):
        many = [
            Asset.objects.create(title="Блок", code=f"LONG-{i:02}", lab=self.lab)
            for i in range(30)
        ]
        self.preset.items.add(*many)
        kit = self.client.get(reverse("kits")).context["kits"][0]
        self.assertEqual((kit.size, len(kit.sample)), (32, 5))
        url = reverse("kit-contents", args=[self.preset.pk])
        self.assertEqual(len(self.client.get(url).context["members"]), 24)
        self.assertEqual(
            list(self.client.get(url, {"member": "long-29"}).context["members"]),
            [many[-1]],
        )
        Kit.objects.update(active=False)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.outside)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_catalog_filters_before_page_and_keeps_real_time_status(self):
        Booking.objects.create(
            user=self.student, asset=self.b, state="ready", **self.data
        )
        self.assertEqual(
            list(
                self.client.get(reverse("catalog"), {"status": "Забронирован"}).context[
                    "assets"
                ]
            ),
            [self.b],
        )
        self.assertEqual(
            len(self.client.get(reverse("kits"), {"free": "1"}).context["kits"]), 0
        )
        self.assertEqual(len(self.client.get(reverse("kits")).context["kits"]), 1)

    def test_exact_name_beats_matches_in_component_numbers(self):
        target = Kit.objects.create(title="Измерения 1", lab=self.lab)
        target.items.set([self.a, self.c])
        page = self.client.get(reverse("kits"), {"q": "измерения 1"}).context["kits"]
        self.assertEqual(list(page), [target, self.preset])
