"""Shared windows and atomic booking of a student's equipment selection."""

from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone

from .availability import DAY, free_period, midnight, timetable, unavailable
from .domain import assets_for, log
from .models import Booking, Selection, Work
from .waiting import fulfilled


def common_periods(columns):
    """Intersect sorted, non-overlapping free intervals with a linear merge."""
    common = None
    for slots in columns:
        free = [(s["start"], s["end"]) for s in slots if s["kind"] == "free"]
        if common is None:
            common = free
            continue
        i = j = 0
        result = []
        while i < len(common) and j < len(free):
            a, b = common[i]
            c, d = free[j]
            if max(a, c) < min(b, d):
                result.append((max(a, c), min(b, d)))
            if b <= d:
                i += 1
            if d <= b:
                j += 1
        common = result
    return common or []


def shared_schedule(items, day, user):
    cal = timetable(items, day, user)
    now = timezone.localtime().replace(second=0, microsecond=0)
    cal["open_days"] = []
    slots = []
    for i, date in enumerate(cal["days"]):
        intervals = common_periods(row["week"][i] for row in cal["rows"])
        if intervals:
            cal["open_days"].append(date)
        if date == day:
            for start, end in intervals:
                slot = free_period(start, end)
                finish = (
                    "24:00" if end == midnight(day + DAY) else end.strftime("%H:%M")
                )
                slot.update(times=f"{start:%H:%M}–{finish}", immediate=start == now)
                slots.append(slot)
    cal["next_open"] = next((d for d in cal["open_days"] if d > day), None)
    if not slots and not cal["next_open"] and day >= now.date():
        following = timetable(items, cal["days"][-1] + DAY, user, rolling=True)
        for i, date in enumerate(following["days"]):
            if common_periods(row["week"][i] for row in following["rows"]):
                cal["next_open"] = date
                break
    return cal, slots


def selection_for(user):
    draft = Selection.objects.filter(user=user).first()
    items = (
        list(
            draft.items.select_related("lab")
            .prefetch_related(
                Prefetch(
                    "works",
                    queryset=Work.objects.filter(finished=None),
                    to_attr="open_works",
                )
            )
            .order_by("code")
        )
        if draft
        else []
    )
    return draft, items


def check_lab(items):
    if len({a.lab_id for a in items}) != 1:
        raise ValidationError(
            "Выберите приборы из одной лаборатории, чтобы забрать всё вместе."
        )


@transaction.atomic
def update_selection(user, revision, action, assets, title=""):
    draft, _ = Selection.objects.get_or_create(user=user)
    if (str(draft.revision) if draft.items.exists() else "") != revision:
        raise ValidationError("Состав изменился на другом устройстве. Проверьте выбор.")
    if action == "add":
        assets = [*draft.items.exclude(pk=assets[0].pk), *assets]
    elif action == "remove":
        assets = list(draft.items.exclude(pk=assets[0].pk))
    elif action == "clear":
        assets = []
    elif action != "replace":
        raise ValidationError("Неизвестная операция.")
    if assets:
        check_lab(assets)
    draft.items.set(assets)
    draft.title = title
    draft.revision = uuid4()
    draft.save(update_fields=["title", "revision"])


@transaction.atomic
def submit_selection(user, revision, data):
    # Re-check all holds inside the same IMMEDIATE transaction as the writes.
    existing = Booking.objects.filter(user=user, request_key=revision).first()
    if existing:
        return existing
    draft = Selection.objects.filter(user=user, revision=revision).first()
    if not draft or not draft.items.exists():
        raise ValidationError("Состав изменился. Проверьте приборы и время ещё раз.")
    items = list(assets_for(user).filter(selection=draft).order_by("code"))
    primary = book_items(user, items, data, revision, draft.title or "Свой комплект")
    draft.delete()
    return primary


@transaction.atomic
def book_items(user, items, data, revision, title):
    check_lab(items)
    for asset in items:
        reason = unavailable(asset, data["start"], data["end"])
        if reason:
            raise ValidationError(f"{asset.code} · {asset.title}. {reason}.")
    primary = None
    for asset in items:
        line = Booking.objects.create(
            user=user,
            asset=asset,
            parent=primary,
            request_key=None if primary else revision,
            bundle_name=title if len(items) > 1 and not primary else "",
            **data,
        )
        log(user, asset, "Заявка отправлена", line)
        if primary is None:
            primary = line
    fulfilled(user, items, data["start"], data["end"])
    return primary
