"""Filter in SQL before paging. Reservations overlap only on half-open intervals."""

import re
from datetime import timedelta

from django.db.models import (
    Case,
    CharField,
    Count,
    Exists,
    OuterRef,
    Prefetch,
    Q,
    Value,
    When,
)
from django.db.models.functions import Concat
from django.utils import timezone

from .availability import holding
from .models import Asset, Booking, Work

PAGE_ITEMS = 24
PREVIEW = 5
FREE = "Доступен"
STATUSES = (
    FREE,
    "На руках",
    "Забронирован",
    "Требует проверки",
    "Неисправен",
    "На обслуживании",
)


def words(term):
    # The SQLite backend supports case-insensitive Cyrillic via its REGEXP function.
    return [re.escape(part) for part in term[:160].split(maxsplit=11)]


def asset_text(*extra):
    fields = ["code", "title", "model", *extra]
    return Concat(
        *(part for name in fields for part in (name, Value(" "))),
        output_field=CharField(),
    )


def find_assets(rows, term, *, storage=False):
    if not term:
        return rows
    extra = ["purpose", "lab__room", "lab__title"]
    if storage:
        extra.append("location")
    rows = rows.alias(search_text=asset_text(*extra))
    for part in words(term):
        rows = rows.filter(search_text__iregex=part)
    return rows


def by_lab(rows, raw):
    if raw.isascii() and raw.isdecimal() and len(raw) <= 18:
        return rows.filter(lab_id=raw)
    return rows


def with_status(rows, window=None):
    now = timezone.now()
    start, end = window or (now, now + timedelta(microseconds=1))
    holds = holding(Booking.objects.filter(asset_id=OuterRef("pk")), start, end, now)
    service = Work.objects.filter(asset_id=OuterRef("pk"), finished=None)
    return rows.annotate(
        display_status=Case(
            When(Q(condition="check"), then=Value("Требует проверки")),
            When(Q(condition="broken"), then=Value("Неисправен")),
            When(Exists(service), then=Value("На обслуживании")),
            When(Exists(holds.filter(state=Booking.State.OUT)), then=Value("На руках")),
            When(Exists(holds), then=Value("Забронирован")),
            default=Value(FREE),
        )
    )


def find_kits(rows, term, window, free_only):
    # Each word may match a different item. EXISTS keeps each kit unique.
    linked = Asset.objects.filter(kits=OuterRef("pk"))
    if term:
        rows = rows.alias(
            kit_text=Concat("title", Value(" "), "lab__room", Value(" "), "lab__title")
        )
        members = linked.alias(item_text=asset_text())
        for part in words(term):
            rows = rows.filter(
                Q(kit_text__iregex=part)
                | Exists(members.filter(item_text__iregex=part))
            )
        phrase = re.escape(term)
        rows = rows.alias(
            rank=Case(
                When(title__iregex=f"^{phrase}$", then=0),
                When(Exists(linked.filter(code__iexact=term)), then=1),
                When(title__iregex=phrase, then=2),
                default=3,
            )
        ).order_by("rank", "pk")
    else:
        rows = rows.order_by("pk")
    blocked = with_status(linked, window).exclude(display_status=FREE)
    rows = rows.annotate(blocked=Exists(blocked), size=Count("items"))
    if free_only:
        rows = rows.filter(blocked=False, size__gte=2)
    sample = with_status(Asset.objects.all(), window).order_by(
        Case(When(display_status=FREE, then=1), default=0), "code"
    )[:PREVIEW]
    return rows.prefetch_related(Prefetch("items", queryset=sample, to_attr="sample"))
