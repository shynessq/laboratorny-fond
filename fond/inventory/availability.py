"""Shared Moscow-time availability for the calendar, catalog and writes."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import Asset, Booking

DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
MINUTE = timedelta(minutes=1)
S = Booking.State


def selected_date(raw):
    try:
        day = parse_date(raw or "")
    except ValueError:
        day = None
    if day and date.min + 14 * DAY < day < date.max - 14 * DAY:
        return day
    return timezone.localdate()


def midnight(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def holding(queryset, start, end, now):
    overlap = Q(start__lt=end, end__gt=start)
    overdue = Q(state=S.OUT, end__lte=now, start__lt=end)
    return queryset.filter(overlap | overdue, state__in=[S.OUT, S.READY])


def service_reason(asset):
    if asset.condition != Asset.Condition.GOOD:
        return asset.get_condition_display()
    if hasattr(asset, "open_works"):
        open_work = bool(asset.open_works)
    else:
        open_work = asset.works.filter(finished__isnull=True).exists()
    return "На обслуживании" if open_work else ""


def unavailable(asset, start, end, exclude=None):
    reason = service_reason(asset)
    if reason:
        return reason
    now = timezone.now()
    rows = holding(asset.bookings.exclude(pk=exclude), start, end, now)
    if rows.filter(state=S.OUT, end__lte=now).exists():
        return "Предыдущую выдачу ещё не закрыли"
    return "На это время уже есть бронь или выдача" if rows.exists() else ""


def current_status(asset, now):
    reason = service_reason(asset)
    if reason:
        return reason
    bookings = (
        asset.current_holds
        if hasattr(asset, "current_holds")
        else holding(asset.bookings.all(), now, now + timedelta(microseconds=1), now)
    )
    if any(b.state == S.OUT for b in bookings):
        return "На руках"
    return "Забронирован" if bookings else "Доступен"


def free_period(start, end):
    if start.second or start.microsecond:
        start = start.replace(second=0, microsecond=0) + MINUTE
    end = end.replace(second=0, microsecond=0)
    if start >= end:
        return None
    morning = start.replace(hour=9, minute=0)
    suggest = morning if start.time() == time.min and start <= morning < end else start
    return {
        "kind": "free",
        "label": "Свободно",
        "start": start,
        "end": end,
        "all_day": end - start == DAY,
        "suggest_start": suggest.isoformat(timespec="minutes")[:16],
        "suggest_end": min(suggest + HOUR, end).isoformat(timespec="minutes")[:16],
    }


def day_slots(day, bookings, reason, user, now):
    left, right = midnight(day), midnight(day + DAY)
    cursor = max(left, now.replace(second=0, microsecond=0))
    parts = []
    for booking in bookings:
        overdue = booking.state == S.OUT and booking.end <= now
        completed = booking.state == S.DONE
        begins = booking.issued if completed else booking.start
        finishes = booking.returned if completed else booking.end
        start = max(left, timezone.localtime(begins))
        end = right if overdue else min(right, timezone.localtime(finishes))
        if completed:
            end = end.replace(second=0, microsecond=0)

        if start >= end or start >= right:
            continue
        if not reason and cursor < start:
            parts.append(free_period(cursor, start))
        parts.append(
            {
                "kind": "used" if completed else "busy",
                "label": "Ожидает возврата" if overdue else booking.get_state_display(),
                "start": start,
                "end": end,
                "booking": booking
                if user.employee or user.pk == booking.user_id
                else None,
            }
        )
        cursor = max(cursor, end)
    if not reason and cursor < right:
        parts.append(free_period(cursor, right))
    if reason:
        parts.insert(0, {"kind": "service", "label": reason})
    parts = [part for part in parts if part]
    if not parts:
        parts.append({"kind": "past", "label": "Прошло"})
    for part in parts:
        if part["kind"] == "free" and part["start"] == now.replace(
            second=0, microsecond=0
        ):
            part["immediate"] = True
        if "start" in part:
            finish = "24:00" if part["end"] == right else part["end"].strftime("%H:%M")
            part["times"] = f"{part['start']:%H:%M}–{finish}"
    return parts


def timetable(assets, day, user, *, rolling=False):
    now = timezone.localtime()
    first = day if rolling else day - timedelta(days=day.weekday())
    days = [first + i * DAY for i in range(7)]
    by_asset = defaultdict(list)
    left, right = midnight(first), midnight(first + 7 * DAY)
    source = Booking.objects.filter(asset__in=assets)
    active = holding(source, left, right, now)
    completed = source.filter(state=S.DONE, issued__lt=right, returned__gt=left)
    for booking in (active | completed).order_by("start", "pk"):
        by_asset[booking.asset_id].append(booking)
    roster = []
    for a in assets:
        reason = service_reason(a)
        week = [
            day_slots(d, by_asset[a.pk], reason if d >= now.date() else "", user, now)
            for d in days
        ]
        roster.append({"asset": a, "week": week, "slots": week[days.index(day)]})
    return {
        "day": day,
        "today": now.date(),
        "days": days,
        "rows": roster,
        "prev_week": day - 7 * DAY,
        "next_week": day + 7 * DAY,
        "prev_day": day - DAY,
        "next_day": day + DAY,
    }
