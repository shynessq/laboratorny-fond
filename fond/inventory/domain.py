from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import Asset, Booking, Event, Lab, Ticket, Work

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


def unavailable(asset, start, end, exclude=None):
    if asset.condition != Asset.Condition.GOOD:
        return asset.get_condition_display()
    if asset.works.filter(finished__isnull=True).exists():
        return "Прибор на обслуживании"
    held = asset.bookings.exclude(pk=exclude).filter(state__in=[S.READY, S.OUT])
    if held.filter(state=S.OUT, end__lte=timezone.now()).exists():
        return "Предыдущую выдачу ещё не закрыли"
    if held.filter(start__lt=end, end__gt=start).exists():
        return "На это время уже есть бронь или выдача"
    return ""


def log(user, asset, text, booking=None):
    Event.objects.create(author=user, asset=asset, text=text, booking=booking)


@transaction.atomic
def apply_booking(user, booking_id, action, data):
    b = bookings_for(user).get(pk=booking_id)
    asset, now = b.asset, timezone.now()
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
