"""Aggregate a whole month independently of the selected day's pagination."""

from collections import defaultdict

from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from .availability import DAY, holding, midnight
from .models import Asset, Booking, Work


def _bounds(day, window, now):
    left = midnight(day)
    if window:
        start, end = [left.replace(hour=t.hour, minute=t.minute) for t in window]
    else:
        start, end = left, left + DAY
    if day == now.date():
        start = max(start, now)
    return start, end


def _has_gap(intervals, start, end):
    """Touching reservations can occupy a whole day together."""
    cursor = start
    for left, right in sorted(intervals):
        if left > cursor:
            return True
        cursor = max(cursor, right)
    return cursor < end


def month_summary(assets, weeks, selected, window=None):
    now = timezone.localtime().replace(second=0, microsecond=0)
    servicing = Work.objects.filter(asset_id=OuterRef("pk"), finished=None)
    ready = Q(condition=Asset.Condition.GOOD) & ~Exists(servicing)
    counts = assets.aggregate(total=Count("pk"), available=Count("pk", filter=ready))

    # Only materialise intervals, never a cross product of instruments and days.
    first, last = weeks[0][0], weeks[-1][-1]
    bounds = {d: _bounds(d, window, now) for week in weeks for d in week}
    start, end = midnight(first), midnight(last + DAY)
    source = Booking.objects.filter(asset__in=assets)
    held = holding(source, start, end, now)
    done = source.filter(state=Booking.State.DONE, issued__lt=end, returned__gt=start)
    bookings = (
        (held | done)
        .order_by()
        .values_list(
            "asset_id",
            "state",
            "start",
            "end",
            "issued",
            "returned",
            "asset__condition",
            Exists(Work.objects.filter(asset_id=OuterRef("asset_id"), finished=None)),
        )
    )
    periods = defaultdict(lambda: defaultdict(list))
    for (
        asset,
        state,
        left,
        right,
        issued,
        returned,
        condition,
        in_service,
    ) in bookings.iterator():
        if state == Booking.State.DONE:
            left, right = issued, returned
        elif state == Booking.State.OUT and right <= now:
            right = end
        d = max(first, timezone.localdate(left))
        while d <= last and midnight(d) < right:
            a, b = bounds[d]
            if d >= now.date() and (condition != Asset.Condition.GOOD or in_service):
                break
            if left < b and right > a and a < b:
                periods[d][asset].append((max(left, a), min(right, b)))
            d += DAY

    def cell(day):
        a, b = bounds[day]
        past = day < now.date() or a >= b
        busy = len(periods[day])
        partial = sum(_has_gap(slots, a, b) for slots in periods[day].values())
        free = counts["available"] - busy if not past else None
        total = counts["total"]
        if not total:
            kind = "empty"
        elif past:
            kind = "past"
        elif free and not busy:
            kind = "clear"
        elif free or (partial and not window):
            kind = "mixed"
        else:
            kind = "full"
        period = ""
        if total == 1 and partial and not window:
            intervals = next(iter(periods[day].values()))
            if len(intervals) == 1:
                left, right = intervals[0]
                finish = (
                    "24:00"
                    if right == midnight(day + DAY)
                    else timezone.localtime(right).strftime("%H:%M")
                )
                period = f"{timezone.localtime(left):%H:%M}–{finish}"
        if past:
            label = f"Были заняты: {busy} из {total}"
        else:
            label = f"Свободно: {free} из {total}. Занято: {busy}, из них с окнами: {partial}. Недоступно: {total - counts['available']}"
        return {
            "day": day,
            "free": free,
            "busy": busy,
            "partial": partial,
            "kind": kind,
            "label": label,
            "period": period,
            "percent": 100 * (free or 0) // total if total else 0,
        }

    rows = [[cell(d) for d in week] for week in weeks]
    return {
        "rows": rows,
        "total": counts["total"],
        "unavailable": counts["total"] - counts["available"],
        "selected": next(c for row in rows for c in row if c["day"] == selected),
    }
