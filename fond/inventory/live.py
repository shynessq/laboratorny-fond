"""Calendar read models, student actions and availability notifications."""

import re
from collections import defaultdict
from datetime import datetime, timedelta
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .availability import (
    DAY,
    holding,
    midnight,
    selected_date,
    service_reason,
    timetable,
)
from .bundles import book_items, check_lab, selection_for
from .date_panel import date_panel
from .domain import assets_for, bookings_for, log
from .forms import BookingForm
from .inbox import visible
from .models import Booking, Event, Work
from .planner import planner
from .waiting import fulfilled, subscribe, watch_rows

S = Booking.State


def stamp(value):
    return timezone.localtime(value).strftime("%Y-%m-%dT%H:%M")


def clock():
    return timezone.localtime().replace(second=0, microsecond=0)


def revision(user):
    # All booking, equipment and maintenance writes append an event atomically.
    latest = Event.objects.order_by("-pk").values_list("pk", flat=True).first()
    scope = (
        list(user.labs.order_by("pk").values_list("pk", flat=True))
        if user.employee
        else []
    )
    return salted_hmac(
        "schedule", f"{user.pk}/{user.role}/{scope}/{latest}/{stamp(clock())}"
    ).hexdigest()


def snapshot(booking):
    return f"{booking.state}/{stamp(booking.start)}/{stamp(booking.end)}"


def movable(booking, user):
    return (
        not user.employee
        and booking.user_id == user.pk
        and booking.state in (S.WAIT, S.READY)
        and booking.start > timezone.now()
    )


def move_info(booking):
    return {
        "id": booking.parent_id or booking.pk,
        "url": reverse("booking", args=[booking.parent_id or booking.pk]),
        "number": booking.number,
        "state": booking.state,
        "original": snapshot(booking),
        "start": stamp(booking.start),
        "end": stamp(booking.end),
    }


def describe(asset):
    return {
        "id": str(asset.pk),
        "name": f"{asset.title} {asset.model}".strip(),
        "code": asset.code,
        "room": asset.lab.room,
        "lab": asset.lab_id,
        "url": reverse("asset", args=[asset.pk]),
    }


def minutes(value, left):
    return max(0, min(1440, int((value - left).total_seconds() // 60)))


def tracks(user, cal):
    left = midnight(cal["day"])
    pending = defaultdict(list)
    if not user.employee:
        for b in user.booking_set.filter(
            asset_id__in=[r["asset"].pk for r in cal["rows"]],
            state=S.WAIT,
            start__lt=left + DAY,
            end__gt=max(left, timezone.now()),
        ):
            pending[b.asset_id].append(b)
    rows = []
    for row in cal["rows"]:
        a = row["asset"]
        blocks = []
        for slot in row["slots"]:
            if slot["kind"] not in ("busy", "free", "used"):
                continue
            block = {
                "a": minutes(slot["start"], left),
                "b": minutes(slot["end"], left),
                "type": slot["kind"],
                "label": slot["label"],
            }
            b = slot.get("booking")
            if b:
                block["url"] = reverse("booking", args=[b.parent_id or b.pk])
                block["number"] = b.number
                if movable(b, user):
                    block["move"] = move_info(b)
            blocks.append(block)
        for b in pending[a.pk]:
            blocks.append(
                {
                    "a": minutes(b.start, left),
                    "b": minutes(b.end, left),
                    "type": "pending",
                    "label": "На согласовании",
                    "number": b.number,
                    "url": reverse("booking", args=[b.parent_id or b.pk]),
                    "move": move_info(b) if movable(b, user) else None,
                }
            )
        rows.append(dict(describe(a), service=service_reason(a), blocks=blocks))
    return rows


def booking_group(user, raw):
    if not raw or not re.fullmatch(r"[0-9]{1,18}", str(raw)):
        raise ValidationError("Заявка не найдена.")
    b = bookings_for(user).filter(pk=raw, parent=None, user=user).first()
    if not b or not movable(b, user):
        raise ValidationError(
            "Перенос недоступен. Проверьте владельца, время и статус заявки."
        )
    lines = [b, *b.companions.select_related("asset__lab").order_by("pk")]
    if any(
        (l.state, l.user_id, l.start, l.end) != (b.state, b.user_id, b.start, b.end)
        for l in lines
    ):
        raise ValidationError("Состав заявки изменился. Откройте её заново.")
    return lines


def requested_items(user, ids):
    try:
        keys = {UUID(key) for key in ids}
    except (ValueError, TypeError):
        raise ValidationError("Проверьте выбранные приборы.") from None
    if not keys:
        raise ValidationError("Выберите хотя бы один прибор.")
    items = list(
        assets_for(user)
        .filter(pk__in=keys)
        .prefetch_related(
            Prefetch(
                "works",
                queryset=Work.objects.filter(finished=None),
                to_attr="open_works",
            )
        )
        .order_by("code")
    )
    if len(items) != len(keys):
        raise ValidationError("Состав недоступен. Выберите приборы заново.")
    return items


def open_from_link(request, day):
    user, params = request.user, request.GET
    if user.employee:
        return
    now = clock()
    start = max(
        midnight(day).replace(hour=9), now if day == now.date() else midnight(day)
    )
    data = {}
    if params.get("move"):
        lines = booking_group(user, params["move"])
        items = [b.asset for b in lines]
        data["move"] = move_info(lines[0])
        start, end = lines[0].start, lines[0].end
    elif params.get("watch"):
        value = params["watch"]
        watch = (
            user.watches.filter(pk=value, end__gt=timezone.now()).first()
            if re.fullmatch(r"[0-9]{1,18}", value)
            else None
        )
        if not watch:
            raise ValidationError("Это ожидание завершено. Проверьте расписание.")
        items = list(watch.items.select_related("lab").order_by("code"))
        start, end = max(now, watch.start), watch.end
        data["watch"] = watch.pk
    else:
        if params.get("watch_asset"):
            items = requested_items(user, [params["watch_asset"]])
        elif params.get("watch_set"):
            draft, items = selection_for(user)
            if not draft or str(draft.revision) != params["watch_set"] or not items:
                raise ValidationError("Состав изменился. Откройте комплект заново.")
        else:
            return
        end = start + timedelta(hours=1)
        if params.get("start") and params.get("end"):
            start, end = parse_time(params["start"]), parse_time(params["end"])
            start = max(now, start)
            if end <= start:
                raise ValidationError("Интервал закончился. Выберите другое время.")
    return dict(
        data, items=[describe(a) for a in items], start=stamp(start), end=stamp(end)
    )


@login_required
@require_GET
@never_cache
def calendar(request):
    version = revision(request.user)
    ctx = planner(request.user, request.GET)
    cal = ctx["cal"]
    initial = None
    partial = request.headers.get("X-Calendar") == "schedule"
    if not partial:
        try:
            initial = open_from_link(request, cal["day"])
        except ValidationError as error:
            messages.error(request, error.messages[0])
    by_date = request.GET.get("view") not in ("hours", "week")
    ctx.update(
        by_date=by_date,
        fragment=partial,
        panel=date_panel(
            request.user,
            cal["day"],
            ctx["selected_lab"],
            ctx["month_assets"],
            ctx["window"],
        )
        if by_date
        else None,
        now=clock(),
        day_view=request.GET.get("view") != "week",
        current={
            "version": version,
            "now": stamp(clock()),
            "day": cal["day"].isoformat(),
            "rows": tracks(request.user, cal),
            "initial": initial,
            "employee": request.user.employee,
            "owner": request.user.pk,
        },
    )
    return render(request, "schedule.html" if partial else "calendar.html", ctx)


@login_required
@require_POST
@never_cache
def compare(request):
    try:
        items = requested_items(request.user, request.POST.getlist("asset"))
    except ValidationError as exc:
        return JsonResponse({"error": exc.messages[0]}, status=400)
    cal = timetable(
        items, selected_date(request.POST.get("date")), request.user, rolling=True
    )
    return JsonResponse({"rows": tracks(request.user, cal)})


def parse_time(raw):
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", raw or ""):
            raise ValueError
        value = datetime.fromisoformat(raw)
        if not 1000 <= value.year <= 9998:
            raise ValueError
        return timezone.make_aware(value)
    except ValueError:
        raise ValidationError("Укажите дату и время.") from None


def conflict_codes(items, start, end, lines):
    holds = holding(
        Booking.objects.filter(asset__in=items).exclude(pk__in=[b.pk for b in lines]),
        start,
        end,
        timezone.now(),
    )
    busy = set(holds.values_list("asset_id", flat=True))
    return [a.code for a in items if a.pk in busy or service_reason(a)]


def reschedule(user, lines, start, end):
    previous = f"{timezone.localtime(lines[0].start):%d.%m.%Y %H:%M} – {timezone.localtime(lines[0].end):%d.%m.%Y %H:%M}"
    if start == lines[0].start and end == lines[0].end:
        raise ValidationError("Выберите другое время для переноса.")
    for b in lines:
        b.start, b.end, b.state = start, end, S.WAIT
        b.save(update_fields=["start", "end", "state"])
        log(
            user,
            b.asset,
            f"Перенос с {previous} на {timezone.localtime(start):%d.%m.%Y %H:%M} – {timezone.localtime(end):%d.%m.%Y %H:%M}. На согласовании.",
            b,
        )
    return lines[0]


def act(user, data):
    action = data.get("action")
    if action not in ("check", "watch", "book", "move"):
        raise ValidationError("Неизвестная операция.")
    start, end = parse_time(data.get("start")), parse_time(data.get("end"))
    if start < clock() or end <= start:
        raise ValidationError(
            "Выберите время в будущем. Возврат должен быть позже получения."
        )
    lines = booking_group(user, data.get("move")) if data.get("move") else []
    if lines:
        if action not in ("check", "move") or snapshot(lines[0]) != data.get(
            "original"
        ):
            raise ValidationError("Заявка изменилась. Откройте её заново.")
        items = [b.asset for b in lines]
    else:
        if action == "move":
            raise ValidationError("Выберите свою заявку.")
        items = requested_items(user, data.getlist("asset"))
    check_lab(items)
    blocked = conflict_codes(items, start, end, lines)
    if action == "check":
        return {"blocked": blocked, "items": [describe(a) for a in items]}
    if action == "watch":
        if not blocked:
            raise ValidationError("Это время уже свободно. Можно подать заявку.")
        watch, created = subscribe(user, items, start, end)
        return {"watch": watch.pk, "created": created, "url": reverse("waiting")}
    if blocked:
        raise ValidationError(
            "Время уже занято. Выберите другой интервал или встаньте в лист ожидания."
        )
    if lines:
        booking = reschedule(user, lines, start, end)
        fulfilled(user, items, start, end)
    else:
        form = BookingForm(data)
        if not form.is_valid():
            raise ValidationError(next(iter(form.errors.values()))[0])
        try:
            key = UUID(data.get("key", ""))
        except ValueError:
            raise ValidationError("Обновите календарь и повторите отправку.") from None
        booking = Booking.objects.filter(request_key=key).first()
        if booking:
            if (
                booking.user_id != user.pk
                or booking.start != start
                or booking.end != end
                or booking.purpose != form.cleaned_data["purpose"]
                or {line.asset_id for line in booking.lines} != {a.pk for a in items}
            ):
                raise ValidationError("Заявка изменилась. Откройте календарь заново.")
        else:
            booking = book_items(
                user, items, form.cleaned_data, key, "Комплект из календаря"
            )
    return {"url": reverse("booking", args=[booking.pk])}


@login_required
@require_POST
@never_cache
def calendar_action(request):
    if request.user.employee:
        raise PermissionDenied
    try:
        if request.POST.get("action") == "check":
            return JsonResponse(act(request.user, request.POST))
        with transaction.atomic():
            result = act(request.user, request.POST)
    except ValidationError as error:
        return JsonResponse({"error": error.messages[0]}, status=409)
    return JsonResponse(result)


@login_required
@never_cache
def waiting(request):
    if request.user.employee:
        raise PermissionDenied
    watches = watch_rows(request.user)
    return render(
        request,
        "watch-rows.html"
        if request.headers.get("X-Calendar") == "waiting"
        else "waiting.html",
        {"watches": watches, "nav": "bookings"},
    )


@login_required
@require_POST
def unwatch(request, pk):
    if request.user.employee:
        raise PermissionDenied
    watch = get_object_or_404(request.user.watches, pk=pk)
    watch.delete()
    messages.success(request, "Уведомление отключено.")
    return redirect("waiting")


@login_required
@require_GET
@never_cache
def updates(request):
    rows = watch_rows(request.user)
    return JsonResponse(
        {
            "version": revision(request.user) if "calendar" in request.GET else "",
            "owner": request.user.pk,
            "unread": visible(request.user).filter(read_at=None).count(),
            "now": stamp(clock()),
            "watching": [w.pk for w in rows],
            "blocked": [w.blocked for w in rows] if "waiting" in request.GET else [],
            "available": [{"id": w.pk, "name": w.label} for w in rows if w.ready],
        }
    )
