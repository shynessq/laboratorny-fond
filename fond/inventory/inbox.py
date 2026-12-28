"""One inbox per account. Scheduled reminders become visible without a worker."""

from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .models import Member, Notification

K = Notification.Kind
ICONS = {
    K.APPROVED: "circle-check",
    K.DECLINED: "circle-x",
    K.CANCELED: "circle-x",
    K.REPLY: "messages-square",
    K.QUESTION: "messages-square",
    K.EXTENDED: "circle-check",
    K.REFUSED: "circle-x",
    K.LATE: "clock-3",
    K.DUE: "clock-3",
    K.EXTEND: "calendar-days",
}


def deadline(value):
    return timezone.localtime(value).strftime("%d.%m.%Y в %H:%M")


def visible(user):
    now = timezone.now()
    # A new reminder replaces the earlier one for this loan, even when unread.
    newer = Notification.objects.filter(
        booking_id=OuterRef("booking_id"),
        recipient_id=user.pk,
        kind__in=(K.DUE, K.LATE),
        visible_at__gt=OuterRef("visible_at"),
        visible_at__lte=now,
    )
    entries = user.notifications.filter(visible_at__lte=now).exclude(
        Q(kind=K.DUE), Exists(newer)
    )
    if not user.employee:
        return entries.filter(staff_lab=None)
    return entries.filter(
        Q(staff_lab__in=user.labs.all())
        | Q(staff_lab=None, ticket__user=user)
        | Q(staff_lab=None, booking__asset__lab__in=user.labs.all())
    )


def header(request):
    if not request.user.is_authenticated:
        return {}
    return {"unread_count": visible(request.user).filter(read_at=None).count()}


def student_notice(b, kind, text):
    Notification.objects.create(recipient=b.user, booking=b, kind=kind, text=text)


def to_staff(lab_id, kind, text, **target):
    staff = Member.objects.filter(
        labs=lab_id, role__in=(Member.Role.TECH, Member.Role.HEAD), is_active=True
    ).values_list("pk", flat=True)
    Notification.objects.bulk_create(
        [
            Notification(
                recipient_id=pk, staff_lab_id=lab_id, kind=kind, text=text, **target
            )
            for pk in staff
        ]
    )


def on_message(ticket, author, body):
    preview = body[:175] + ("…" if len(body) > 175 else "")
    if author.employee and author.pk != ticket.user_id:
        Notification.objects.create(
            recipient=ticket.user,
            ticket=ticket,
            kind=K.REPLY,
            text=f"{author.name} · {preview}",
        )
    elif not author.employee:
        to_staff(ticket.lab_id, K.QUESTION, f"{author.name} · {preview}", ticket=ticket)


def clear_reminders(b):
    # Old deadlines must not remain actionable after a return or extension.
    Notification.objects.filter(booking=b, kind__in=(K.DUE, K.LATE)).delete()


def schedule_reminders(b, now):
    clear_reminders(b)
    due = deadline(b.end)
    left = b.end - now
    moments = [b.end - timedelta(hours=h) for h in (24, 1) if left > timedelta(hours=h)]
    if not moments and left > timedelta(0):
        moments = [b.end - min(timedelta(minutes=15), left / 2)]
    entries = [
        Notification(
            recipient_id=b.user_id,
            booking=b,
            kind=K.DUE,
            visible_at=at,
            text=f"Вернуть до {due} · {b.asset.lab.room}",
        )
        for at in moments
    ]
    entries.append(
        Notification(
            recipient_id=b.user_id,
            booking=b,
            kind=K.LATE,
            visible_at=b.end,
            text=f"Срок возврата — {due}. Свяжитесь с лабораторией {b.asset.lab.room}.",
        )
    )
    Notification.objects.bulk_create(entries)


def on_booking(b, action, note, now):
    # Called once for the parent inside the same transaction as the handover.
    if action == "issue":
        schedule_reminders(b, now)
    elif action == "return":
        clear_reminders(b)
        finish_review(b, now)
    elif action == "approve":
        student_notice(
            b, K.APPROVED, f"Получение {deadline(b.start)} · {b.asset.lab.room}"
        )
    elif action in ("reject", "cancel"):
        student_notice(b, K.DECLINED if action == "reject" else K.CANCELED, note)


def finish_review(b, now):
    Notification.objects.filter(booking=b, kind=K.EXTEND, read_at=None).update(
        read_at=now
    )


@login_required
@never_cache
def center(request):
    entries = visible(request.user).select_related("booking__asset", "ticket")
    only_new = request.GET.get("show") == "new"
    if only_new:
        entries = entries.filter(read_at=None)
    page = Paginator(entries, 24).get_page(request.GET.get("page"))
    for entry in page:
        entry.icon = ICONS.get(entry.kind, "bell")
    return render(
        request,
        "notifications.html",
        {"page": page, "only_new": only_new, "nav": "notifications"},
    )


@login_required
@require_POST
def read_notice(request, pk=None):
    entries = visible(request.user)
    if pk is None:
        entries.filter(read_at=None).update(read_at=timezone.now())
        return redirect("notifications")
    entry = get_object_or_404(entries, pk=pk)
    entries.filter(pk=pk, read_at=None).update(read_at=timezone.now())
    if entry.ticket_id:
        return redirect("ticket", entry.ticket_id)
    return redirect("booking", entry.booking_id)
