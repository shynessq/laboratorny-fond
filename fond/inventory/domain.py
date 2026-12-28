from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.datastructures import MultiValueDict

from .availability import unavailable
from .inbox import on_booking
from .models import Asset, Booking, Event, Extension, Lab, Ticket, Work

S = Booking.State


def labs_for(user):
    return user.labs.all() if user.employee else Lab.objects.all()


def assets_for(user):
    return Asset.objects.select_related("lab").filter(lab__in=labs_for(user))


def bookings_for(user):
    rows = Booking.objects.select_related("user", "asset", "asset__lab")
    return (
        rows.filter(asset__lab__in=labs_for(user))
        if user.employee
        else rows.filter(user=user)
    )


def tickets_for(user):
    rows = Ticket.objects.select_related("lab", "user", "asset")
    return (
        rows.filter(Q(user=user) | Q(lab__in=user.labs.all()))
        if user.employee
        else rows.filter(user=user)
    )


def employee(user, lab):
    if not user.employee or not user.labs.filter(pk=lab.pk).exists():
        raise PermissionDenied


def log(user, asset, text, booking=None):
    Event.objects.create(author=user, asset=asset, text=text, booking=booking)


@transaction.atomic
def apply_booking(user, booking_id, action, data):
    b = bookings_for(user).get(pk=booking_id, parent__isnull=True)
    now = timezone.now()
    group = [b, *b.companions.select_related("asset__lab").order_by("pk")]
    for item in group:
        if (item.asset.lab_id, item.user_id, item.start, item.end, item.state) != (
            b.asset.lab_id,
            b.user_id,
            b.start,
            b.end,
            b.state,
        ):
            raise ValidationError(
                "Состав или статус заявки изменился. Обновите страницу."
            )
    for item in group:
        row = data
        if b.bundle_name and action in ("issue", "return"):
            row = MultiValueDict()
            for field in ("kit", "code", "result", "note"):
                row.setlist(field, data.getlist(f"{field}_{item.pk}"))
            row["recipient"] = data.get("recipient", "")
        try:
            _transition(user, item, action, row, now)
        except ValidationError as error:
            raise ValidationError(f"{item.asset.code} · {error.messages[0]}") from error
    if action == "return":
        b.extensions.filter(state=Extension.State.PENDING).update(
            state=Extension.State.CANCELED,
            decided=now,
            reviewer=user,
            note="Оборудование возвращено",
        )
    on_booking(b, action, data.get("note", "").strip(), now)
    return b


def _transition(user, b, action, data, now):
    asset = b.asset
    note = data.get("note", "").strip()
    if len(note) > 600:
        raise ValidationError("Комментарий должен быть короче 601 символа.")
    if action == "withdraw":
        if user.pk != b.user_id:
            raise PermissionDenied
    else:
        employee(user, asset.lab)
    transitions = {
        "approve": ([S.WAIT], S.READY),
        "reject": ([S.WAIT], S.NO),
        "cancel": ([S.READY], S.CANCEL),
        "withdraw": ([S.WAIT, S.READY], S.CANCEL),
        "issue": ([S.READY], S.OUT),
        "return": ([S.OUT], S.DONE),
    }
    if action not in transitions or b.state not in transitions[action][0]:
        raise ValidationError("Операция уже обработана. Проверьте текущий статус.")
    if action in ("reject", "cancel") and not note:
        raise ValidationError("Укажите причину решения.")
    text = ""
    if action in ("approve", "issue"):
        conflict = unavailable(asset, b.start, b.end, b.pk)
        if conflict or b.end <= now:
            raise ValidationError(conflict or "Период заявки уже закончился.")
    if action == "issue":
        if now < b.start or asset.bookings.filter(state=S.OUT).exists():
            raise ValidationError(
                "Проверьте время начала и фактический возврат прибора."
            )
        if data.get("code", "").strip().upper() != asset.code or not data.get(
            "recipient"
        ):
            raise ValidationError("Сверьте номер на приборе и получателя.")
        if set(data.getlist("kit")) != set(asset.parts):
            raise ValidationError("Перед выдачей проверьте каждую позицию комплекта.")
        b.issued, b.issued_kit = now, asset.parts
    if action == "return":
        actual = set(data.getlist("kit"))
        if not actual.issubset(b.issued_kit):
            raise ValidationError("Неизвестная позиция комплекта.")
        b.returned, b.returned_kit = now, [p for p in b.issued_kit if p in actual]
        if data.get("result") not in ("good", "defect"):
            raise ValidationError("Укажите результат осмотра.")
        if data.get("result") == "defect" or set(b.issued_kit) != actual:
            if not note:
                raise ValidationError("Опишите повреждение или недостачу.")
            asset.condition = Asset.Condition.CHECK
            asset.save(update_fields=["condition"])
            Work.objects.get_or_create(
                asset=asset, finished=None, defaults={"reason": note, "source": b}
            )
            text = " · назначена проверка"
    b.state = transitions[action][1]
    if note:
        b.note = note
    b.save()
    log(user, asset, b.get_state_display() + text + (" · " + note if note else ""), b)
    return b


@transaction.atomic
def service_asset(user, asset, reason, finish=False, result=None):
    asset = Asset.objects.get(pk=asset.pk)
    employee(user, asset.lab)
    if not reason.strip() or len(reason) > 600:
        raise ValidationError("Введите описание до 600 символов.")
    if finish:
        work = asset.works.filter(finished__isnull=True).first()
        if not work or result not in (Asset.Condition.GOOD, Asset.Condition.BROKEN):
            raise ValidationError("Проверьте открытые работы и выбранное состояние.")
        work.finished, work.result = timezone.now(), reason
        work.save()
        asset.condition = result
    else:
        if asset.bookings.filter(state=S.OUT).exists():
            raise ValidationError("Сначала примите прибор у получателя.")
        if asset.works.filter(finished__isnull=True).exists():
            raise ValidationError("Проверка уже открыта.")
        Work.objects.create(asset=asset, reason=reason)
        asset.condition = Asset.Condition.CHECK
    asset.save(update_fields=["condition"])
    log(
        user,
        asset,
        ("Проверка завершена" if finish else "Назначена проверка") + " · " + reason,
    )
