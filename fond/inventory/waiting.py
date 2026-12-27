"""One watch can cover several instruments. Readiness derives from live holds."""

from collections import defaultdict

from django.db.models import Prefetch
from django.utils import timezone

from .availability import holding, service_reason
from .models import Asset, Booking, Watch, Work


def item_key(items):
    return ",".join(sorted(str(a.pk) for a in items))


def fulfilled(user, items, start, end):
    # A late return can leave just the remainder of today's requested period.
    matches = user.watches.filter(item_key=item_key(items), end=end)
    minute = timezone.now().replace(second=0, microsecond=0)
    if start == minute:
        matches.filter(start__lte=start).delete()
    else:
        matches.filter(start=start).delete()


def subscribe(user, items, start, end):
    watch, created = Watch.objects.get_or_create(
        user=user, item_key=item_key(items), start=start, end=end
    )
    if created:
        watch.items.set(items)
    return watch, created


def watch_rows(user):
    """Use one batch of holds even when a student follows many periods."""
    if user.employee:
        return []
    now = timezone.localtime()
    minute = now.replace(second=0, microsecond=0)
    assets = (
        Asset.objects.select_related("lab")
        .order_by("code")
        .prefetch_related(
            Prefetch(
                "works",
                queryset=Work.objects.filter(finished=None),
                to_attr="open_works",
            )
        )
    )
    rows = list(
        user.watches.filter(end__gt=now).prefetch_related(
            Prefetch("items", queryset=assets, to_attr="instruments")
        )
    )
    if not rows:
        return []
    ids = {a.pk for row in rows for a in row.instruments}
    holds = holding(
        Booking.objects.filter(asset_id__in=ids),
        minute,
        max(row.end for row in rows),
        now,
    )
    schedule = defaultdict(list)
    for hold in holds.only("asset_id", "state", "start", "end"):
        schedule[hold.asset_id].append(hold)
    for row in rows:
        row.begins = max(row.start, minute)
        row.blocked = []
        for asset in row.instruments:
            if service_reason(asset) or any(
                hold.start < row.end
                and (
                    hold.end > row.begins
                    or hold.state == Booking.State.OUT
                    and hold.end <= now
                )
                for hold in schedule[asset.pk]
            ):
                row.blocked.append(asset.code)
        row.ready = bool(row.instruments) and not row.blocked
        row.label = (
            str(row.instruments[0])
            if len(row.instruments) == 1
            else f"Комплект · {len(row.instruments)} приб."
        )
    return sorted(rows, key=lambda row: not row.ready)
