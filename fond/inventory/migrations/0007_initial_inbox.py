"""Preserve recent decisions and replies as read history. Schedule existing loans."""

from datetime import timedelta

from django.db import migrations
from django.utils import timezone


def populate(apps, schema_editor):
    Booking = apps.get_model("inventory", "Booking")
    Event = apps.get_model("inventory", "Event")
    Reply = apps.get_model("inventory", "Reply")
    Notice = apps.get_model("inventory", "Notification")
    now = timezone.now()
    cutoff = now - timedelta(days=90)
    kinds = {"Согласована": "approved", "Отклонена": "declined", "Отменена": "canceled"}
    events = Event.objects.select_related("booking").filter(
        at__gte=cutoff,
        booking__isnull=False,
        booking__parent=None,
        author__role__in=["head", "tech"],
    )
    for event in events.iterator():
        kind = kinds.get(event.text.split(" · ", 1)[0])
        if kind and event.author_id != event.booking.user_id:
            Notice.objects.create(
                booking_id=event.booking_id,
                recipient_id=event.booking.user_id,
                kind=kind,
                text=event.text.partition(" · ")[2],
                visible_at=event.at,
                read_at=now,
            )
    replies = Reply.objects.select_related("ticket", "author").filter(
        at__gte=cutoff,
        author__role__in=["head", "tech"],
    )
    for reply in replies.iterator():
        if reply.author_id != reply.ticket.user_id:
            Notice.objects.create(
                ticket_id=reply.ticket_id,
                recipient_id=reply.ticket.user_id,
                kind="reply",
                text=f"{reply.author.name} · {reply.body[:175]}",
                visible_at=reply.at,
                read_at=now,
            )
    for loan in Booking.objects.select_related("asset__lab").filter(
        state="out", parent=None
    ):
        due = timezone.localtime(loan.end).strftime("%d.%m.%Y в %H:%M")
        if loan.end > now:
            for hours in (24, 1):
                at = loan.end - timedelta(hours=hours)
                if hours == 24 and loan.end - now <= timedelta(hours=1):
                    continue
                Notice.objects.create(
                    recipient_id=loan.user_id,
                    booking=loan,
                    kind="due",
                    text=f"Вернуть до {due} · {loan.asset.lab.room}",
                    visible_at=max(now, at),
                )
        Notice.objects.create(
            recipient_id=loan.user_id,
            booking=loan,
            kind="late",
            text=f"Срок возврата — {due}. Свяжитесь с лабораторией {loan.asset.lab.room}.",
            visible_at=loan.end,
        )


class Migration(migrations.Migration):
    dependencies = [("inventory", "0006_student_tools")]
    operations = [migrations.RunPython(populate, migrations.RunPython.noop)]
