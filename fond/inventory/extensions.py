"""One decision for the entire issued set. Pending requests never hold a slot."""

from datetime import datetime, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from . import inbox
from .availability import unavailable
from .domain import bookings_for, employee, log
from .models import Booking, Extension

S = Booking.State
E = Extension.State
FORMAT = "%Y-%m-%dT%H:%M"


def next_hold(lines, end):
    return (
        Booking.objects.filter(
            asset_id__in=[line.asset_id for line in lines],
            state=S.READY,
            end__gt=end,
        )
        .order_by("start")
        .values_list("start", flat=True)
        .first()
    )


def extension_info(b, lines):
    if b.state != S.OUT:
        return {}
    pending = b.extensions.filter(state=E.PENDING).first()
    limit = next_hold(lines, b.end)
    now = timezone.localtime()
    earliest = max(timezone.localtime(b.end), now).replace(
        second=0, microsecond=0
    ) + timedelta(minutes=1)
    start = earliest - timedelta(minutes=1)
    options = [
        (label, start + timedelta(hours=h))
        for label, h in [("+1 час", 1), ("+3 часа", 3), ("+1 день", 24)]
        if not limit or start + timedelta(hours=h) <= limit
    ]
    return {
        "pending_extension": pending,
        "extension_limit": limit,
        "extension_min": earliest,
        "extension_choices": options,
        "extension_initial": options[0][1] if options else limit,
        "extension_conflict": bool(
            limit and (limit < earliest or (pending and pending.requested_end > limit))
        ),
        "extension_expired": bool(pending and pending.requested_end <= now),
    }


def check_period(lines, end, now):
    if end <= max(lines[0].end, now):
        raise ValidationError(
            "Новый срок должен быть позже текущего срока возврата и настоящего времени."
        )
    limit = next_hold(lines, lines[0].end)
    if limit and end > limit:
        raise ValidationError(
            f"Дальше уже есть бронь. Прибор нужно вернуть до {inbox.deadline(limit)}."
        )
    for line in lines:
        conflict = unavailable(line.asset, line.end, end, exclude=line.pk)
        if conflict:
            raise ValidationError(f"{line.asset.code} · {conflict}.")


@transaction.atomic
def change_extension(user, pk, action, data):
    b = bookings_for(user).select_for_update().get(pk=pk, parent=None)
    if b.state != S.OUT:
        raise ValidationError("Продление доступно только для оборудования на руках.")
    if action in ("extend", "withdraw-extension"):
        if user.employee or b.user_id != user.pk:
            raise PermissionDenied
    else:
        employee(user, b.asset.lab)
    lines = [b, *b.companions.select_related("asset").select_for_update()]
    if any(
        (l.state, l.user_id, l.asset.lab_id, l.end)
        != (S.OUT, b.user_id, b.asset.lab_id, b.end)
        for l in lines
    ):
        raise ValidationError("Состав или сроки выдачи изменились. Обновите страницу.")
    now = timezone.now()
    existing = b.extensions.filter(state=E.PENDING).first()
    if action == "extend":
        if existing:
            raise ValidationError("Вы уже отправили запрос на продление.")
        if data.get("original") != timezone.localtime(b.end).strftime(FORMAT):
            raise ValidationError("Срок уже изменился. Проверьте новое время возврата.")
        reason = data.get("reason", "").strip()
        if len(reason) > 400:
            raise ValidationError("Сократите комментарий до 400 символов.")
        try:
            end = timezone.make_aware(datetime.strptime(data.get("until", ""), FORMAT))
            if not 1000 <= end.year <= 9998:
                raise ValueError
        except (ValueError, OverflowError):
            raise ValidationError("Проверьте дату и время возврата.") from None
        check_period(lines, end, now)
        existing = Extension.objects.create(
            booking=b, original_end=b.end, requested_end=end, reason=reason
        )
        text = f"Запрошено продление до {inbox.deadline(end)}"
        inbox.to_staff(
            b.asset.lab_id,
            inbox.K.EXTEND,
            f"{b.user.name} · до {inbox.deadline(end)}",
            booking=b,
        )
    else:
        if (
            not existing
            or str(existing.pk) != data.get("extension")
            or existing.original_end != b.end
        ):
            raise ValidationError(
                "Запрос уже обработан или срок изменился. Проверьте заявку."
            )
        note = data.get("decision_note", "").strip()
        if action == "approve-extension":
            end = existing.requested_end
            check_period(lines, end, now)
            text = f"Срок возврата продлён с {inbox.deadline(b.end)} до {inbox.deadline(end)}"
            Booking.objects.filter(pk__in=[line.pk for line in lines]).update(end=end)
            b.end = end
            existing.state = E.APPROVED
            inbox.schedule_reminders(b, now)
            inbox.student_notice(
                b, inbox.K.EXTENDED, f"Новый срок возврата — {inbox.deadline(end)}"
            )
        elif action == "decline-extension":
            if not 1 <= len(note) <= 400:
                raise ValidationError("Укажите причину отказа до 400 символов.")
            text = f"В продлении отказано · {note}"
            existing.state, existing.note = E.DECLINED, note
            inbox.student_notice(
                b, inbox.K.REFUSED, f"{note} · Вернуть до {inbox.deadline(b.end)}"
            )
        elif action == "withdraw-extension":
            text = "Запрос на продление отозван"
            existing.state = E.CANCELED
        else:
            raise ValidationError("Проверьте действие.")
        existing.reviewer, existing.decided = user, now
        existing.save()
        inbox.finish_review(b, now)
    for line in lines:
        log(user, line.asset, text, line)
    return text
