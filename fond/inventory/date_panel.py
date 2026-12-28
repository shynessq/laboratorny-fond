"""One month of markers and the selected day's agenda, scoped like the booking list."""

from calendar import Calendar, monthrange
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .availability import DAY, midnight
from .domain import bookings_for
from .models import Booking
from .month import month_summary


def month_step(day, delta):
    year, month = divmod(day.year * 12 + day.month - 1 + delta, 12)
    return day.replace(
        year=year, month=month + 1, day=min(day.day, monthrange(year, month + 1)[1])
    )


def date_panel(user, day, lab=None, assets=None, window=None):
    weeks = Calendar().monthdatescalendar(day.year, day.month)
    first, last = weeks[0][0], weeks[-1][-1]
    # A kit has one agenda entry, irrespective of how many instruments it contains.
    bookings = (
        bookings_for(user)
        .select_related(None)
        .select_related("asset")
        .filter(
            parent__isnull=True,
            state__in=[Booking.State.WAIT, Booking.State.READY, Booking.State.OUT],
            start__lt=midnight(last + DAY),
            end__gt=midnight(first),
        )
        .order_by("start", "pk")
    )
    if user.employee and lab:
        bookings = bookings.filter(asset__lab=lab)
    month = {}
    if assets is not None:
        month = month_summary(assets, weeks, day, window)
        companions = Booking.objects.filter(asset__in=assets, parent__isnull=False)
        bookings = bookings.filter(
            Q(asset__in=assets) | Q(pk__in=companions.values("parent_id"))
        )
    markers = set()
    agenda = []
    for booking in bookings:
        start = timezone.localtime(booking.start)
        end = timezone.localtime(booking.end)
        left = max(first, start.date())
        right = min(last, (end - timedelta(microseconds=1)).date())
        if left <= day <= right:
            agenda.append(
                {
                    "booking": booking,
                    "start": start.strftime("%H:%M")
                    if start.date() == day
                    else "00:00",
                    "end": end.strftime("%H:%M") if end.date() == day else "24:00",
                }
            )
        while left <= right:
            markers.add(left)
            left += DAY
    return {
        **month,
        "weeks": weeks,
        "markers": markers,
        "count": len(agenda),
        "agenda": agenda[:4],
        "more": len(agenda) > 4,
        "prev": month_step(day, -1),
        "next": month_step(day, 1),
    }
