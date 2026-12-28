"""Filter before pagination. Only build schedules for the visible instruments."""

import re
from datetime import datetime, time
from uuid import UUID

from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef, Prefetch, Value
from django.db.models.functions import Concat
from django.utils import timezone

from .availability import holding, selected_date, timetable
from .domain import assets_for, labs_for
from .models import Asset, Booking, Work

PAGE_SIZE = 12


def read_window(day, start, end):
    if not start and not end:
        return None, ""
    if not all(
        re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", t) for t in (start, end)
    ):
        return None, "Укажите время начала и возврата."
    left, right = [
        timezone.make_aware(datetime.combine(day, time.fromisoformat(t)))
        for t in (start, end)
    ]
    if left >= right:
        return None, "Возврат должен быть позже начала в тот же день."
    if left < timezone.localtime().replace(second=0, microsecond=0):
        return (
            None,
            "Это время уже прошло. Выберите более позднее начало или другую дату.",
        )
    return (left, right), ""


def only_available(assets, start, end):
    conflicts = holding(
        Booking.objects.filter(asset_id=OuterRef("pk")), start, end, timezone.now()
    )
    servicing = Work.objects.filter(asset_id=OuterRef("pk"), finished__isnull=True)
    return assets.filter(
        ~Exists(conflicts), ~Exists(servicing), condition=Asset.Condition.GOOD
    )


def search(assets, term):
    # Django's SQLite REGEXP supports Cyrillic case folding, unlike SQLite LIKE.
    assets = assets.alias(
        phrase=Concat("title", Value(" "), "model", Value(" "), "code")
    )
    for word in term.split():
        assets = assets.filter(phrase__iregex=re.escape(word))
    return assets


def summarize(day, slots, window=None):
    """The week stays one row per item, even on days with many bookings."""
    cell = {"date": day, "slots": slots}
    free = [s for s in slots if s["kind"] == "free"]
    busy = [s for s in slots if s["kind"] == "busy"]
    if window:
        start, end = window
        for slot in free:
            if slot["start"] <= start and end <= slot["end"]:
                return dict(
                    cell,
                    kind="free",
                    start=start.strftime("%Y-%m-%dT%H:%M"),
                    end=end.strftime("%Y-%m-%dT%H:%M"),
                    label=f"{start:%H:%M}–{end:%H:%M}",
                    detail="Свободно",
                )
    if len(slots) == 1 and free:
        slot = free[0]
        return dict(
            cell,
            kind="free",
            start=slot["suggest_start"],
            end=slot["suggest_end"],
            label="Свободно",
            all_day=slot["all_day"],
            detail="" if slot["all_day"] else slot["times"],
        )
    if len(slots) == 1 and slots[0]["kind"] == "past":
        return dict(cell, kind="past", label="Прошло")
    if slots[0]["kind"] == "service":
        return dict(
            cell,
            kind="service",
            label="На проверке" if "проверки" in slots[0]["label"] else "Недоступен",
            detail="",
        )
    if free:
        return dict(
            cell,
            kind="partial",
            label="Есть время" if busy else "Свободно",
            detail=free[0]["times"] if len(free) == 1 else f"Интервалов: {len(free)}",
        )
    if busy:
        label = (
            "На руках"
            if any(s["label"] in ("На руках", "Ожидает возврата") for s in busy)
            else "Занято"
        )
        return dict(
            cell,
            kind="busy",
            label=label,
            detail=busy[0]["times"] if len(busy) == 1 else f"Броней: {len(busy)}",
        )
    return dict(cell, kind="used", label="Возвращено", detail=slots[0].get("times"))


def planner(user, params):
    day = selected_date(params.get("date"))
    if not 1000 <= day.year <= 9998:
        day = timezone.localdate()
    labs = list(labs_for(user).order_by("room", "pk"))
    lab = next((l for l in labs if str(l.pk) == params.get("lab")), None)
    assets = assets_for(user).order_by("lab__room", "code")
    if lab:
        assets = assets.filter(lab=lab)
    term = params.get("q", "").strip()[:100]
    # Old bookmarks can still point directly at an equipment UUID.
    if params.get("asset") and not term:
        try:
            item_id = UUID(params["asset"])
        except ValueError:
            pass
        else:
            code = assets.filter(pk=item_id).values_list("code", flat=True).first()
            if code:
                assets = assets.filter(pk=item_id)
                term = code
    if term:
        assets = search(assets, term)
    start, end = (params.get(k, "")[:8] for k in ("from", "to"))
    month_assets = assets
    window, error = read_window(day, start, end)
    if error:
        assets = assets.none()
    if window:
        assets = only_available(assets, *window)

    rows = assets.prefetch_related(
        Prefetch(
            "works",
            queryset=Work.objects.filter(finished__isnull=True),
            to_attr="open_works",
        )
    )
    paginator = Paginator(rows, PAGE_SIZE)
    page = paginator.get_page(params.get("page", 1))
    cal = timetable(list(page), day, user, rolling=True)
    for row in cal["rows"]:
        row["cells"] = [
            dict(index=i, **summarize(d, slots, window if d == day else None))
            for i, (d, slots) in enumerate(zip(cal["days"], row["week"]))
        ]
        row["service_week"] = all(
            c["kind"] == "service" and len(c["slots"]) == 1 for c in row["cells"]
        )
        row["details"] = [
            cell
            for cell in row["cells"]
            if cell["kind"] not in ("free", "past")
            and (not row["service_week"] or cell["index"] == 0)
        ]
    return {
        "cal": cal,
        "month_assets": month_assets,
        "labs": labs,
        "selected_lab": lab,
        "term": term,
        "duration_start": start,
        "duration_end": end,
        "window": window,
        "window_error": error,
        "filtered": bool(lab or term or window or error),
        "page": page,
        "page_numbers": paginator.get_elided_page_range(
            page.number, on_each_side=1, on_ends=1
        ),
        "day_view": params.get("view") == "day",
        "nav": "calendar",
    }
