from uuid import uuid4

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Lab(models.Model):
    title = models.CharField(max_length=100, unique=True, verbose_name="Название")
    room = models.CharField(max_length=60, verbose_name="Аудитория")
    pickup = models.CharField(max_length=180, verbose_name="Пункт получения")

    def __str__(self):
        return f"{self.title} · {self.room}"


class Member(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Студент"
        TECH = "tech", "Лаборант"
        HEAD = "head", "Заведующий"

    role = models.CharField(max_length=10, choices=Role, default=Role.STUDENT)
    labs = models.ManyToManyField(Lab, blank=True)
    name = models.CharField(max_length=100)
    favorite_assets = models.ManyToManyField(
        "Asset", blank=True, related_name="saved_by"
    )
    favorite_kits = models.ManyToManyField("Kit", blank=True, related_name="saved_by")

    @property
    def employee(self):
        return self.role in (self.Role.TECH, self.Role.HEAD)

    @property
    def head(self):
        return self.role == self.Role.HEAD

    def __str__(self):
        return self.name


class Asset(models.Model):
    class Condition(models.TextChoices):
        GOOD = "good", "Исправен"
        CHECK = "check", "Требует проверки"
        BROKEN = "broken", "Неисправен"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    code = models.CharField(
        max_length=30, unique=True, verbose_name="Инвентарный номер"
    )
    title = models.CharField(max_length=100, verbose_name="Название")
    model = models.CharField(max_length=100, verbose_name="Модель")
    purpose = models.CharField(max_length=250, verbose_name="Назначение")
    lab = models.ForeignKey(Lab, on_delete=models.PROTECT, verbose_name="Лаборатория")
    location = models.CharField(max_length=100, verbose_name="Место хранения")
    kit = models.CharField(max_length=300, verbose_name="Комплект через запятую")
    condition = models.CharField(
        max_length=10, choices=Condition, default=Condition.GOOD
    )

    @property
    def parts(self):
        return [s.strip() for s in self.kit.split(",") if s.strip()]

    def __str__(self):
        return f"{self.code} · {self.title} {self.model}"


class Kit(models.Model):
    title = models.CharField(max_length=80, verbose_name="Название комплекта")
    lab = models.ForeignKey(Lab, on_delete=models.PROTECT, verbose_name="Лаборатория")
    items = models.ManyToManyField(Asset, related_name="kits", verbose_name="Приборы")
    active = models.BooleanField(default=True, verbose_name="Доступен в каталоге")

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["lab", "title"], name="kit_per_lab")
        ]


class Selection(models.Model):
    """A cross-device draft. Any change invalidates previously opened checkouts."""

    user = models.OneToOneField(Member, on_delete=models.CASCADE)
    items = models.ManyToManyField(Asset)
    title = models.CharField(max_length=80, blank=True)
    revision = models.UUIDField(default=uuid4)


class Booking(models.Model):
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="companions",
    )
    bundle_name = models.CharField(max_length=80, blank=True, default="", db_default="")
    request_key = models.UUIDField(null=True, unique=True, editable=False)

    class State(models.TextChoices):
        WAIT = "wait", "На согласовании"
        READY = "ready", "Согласована"
        OUT = "out", "На руках"
        DONE = "done", "Возвращено"
        NO = "no", "Отклонена"
        CANCEL = "cancel", "Отменена"

    user = models.ForeignKey(Member, on_delete=models.PROTECT)
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="bookings")
    start = models.DateTimeField(verbose_name="Получение")
    end = models.DateTimeField(verbose_name="Возврат до")
    purpose = models.CharField(max_length=400, verbose_name="Для какой работы")
    state = models.CharField(
        max_length=10, choices=State, default=State.WAIT, db_index=True
    )
    created = models.DateTimeField(default=timezone.now)
    issued = models.DateTimeField(null=True)
    returned = models.DateTimeField(null=True)
    issued_kit = models.JSONField(default=list)
    returned_kit = models.JSONField(default=list)
    note = models.CharField(max_length=600, blank=True)

    @property
    def number(self):
        return f"З-{self.parent_id or self.pk:04d}"

    @property
    def lines(self):
        return [self, *self.companions.all()] if self.bundle_name else [self]

    @property
    def summary(self):
        return self.bundle_name or f"{self.asset.title} {self.asset.model}"

    @property
    def label(self):
        if (
            self.state in (self.State.WAIT, self.State.READY)
            and self.end <= timezone.now()
        ):
            return "Срок истёк"
        if self.state == self.State.OUT and self.end < timezone.now():
            return "Просрочено"
        return self.get_state_display()

    class Meta:
        ordering = ["-created", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")),
                name="booking_positive_period",
            ),
            models.UniqueConstraint(
                fields=["asset"], condition=models.Q(state="out"), name="one_open_loan"
            ),
        ]


class Work(models.Model):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="works")
    reason = models.CharField(max_length=600)
    opened = models.DateTimeField(default=timezone.now)
    finished = models.DateTimeField(null=True)
    result = models.CharField(max_length=600, blank=True)
    source = models.ForeignKey(Booking, null=True, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["asset"],
                condition=models.Q(finished__isnull=True),
                name="one_open_work",
            )
        ]


class Event(models.Model):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="events")
    booking = models.ForeignKey(
        Booking, null=True, on_delete=models.PROTECT, related_name="events"
    )
    author = models.ForeignKey(Member, on_delete=models.PROTECT)
    text = models.CharField(max_length=800)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-at", "-pk"]


class Ticket(models.Model):
    user = models.ForeignKey(Member, on_delete=models.PROTECT)
    lab = models.ForeignKey(Lab, on_delete=models.PROTECT)
    subject = models.CharField(max_length=140, verbose_name="Тема")
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.PROTECT)
    booking = models.ForeignKey(
        Booking, null=True, blank=True, on_delete=models.PROTECT
    )
    closed = models.BooleanField(default=False)
    updated = models.DateTimeField(default=timezone.now)

    @property
    def number(self):
        return f"О-{self.pk:04d}"

    class Meta:
        ordering = ["-updated"]


class Reply(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="replies")
    author = models.ForeignKey(Member, on_delete=models.PROTECT)
    body = models.CharField(max_length=2000)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "pk"]


class Watch(models.Model):
    """A student's request for a notification. Never a hold on inventory."""

    user = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="watches")
    items = models.ManyToManyField(Asset)
    item_key = models.TextField()
    start = models.DateTimeField()
    end = models.DateTimeField(db_index=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")),
                name="watch_positive_period",
            ),
            models.UniqueConstraint(
                fields=["user", "item_key", "start", "end"], name="watch_unique_window"
            ),
        ]


class Extension(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "На согласовании"
        APPROVED = "approved", "Согласовано"
        DECLINED = "declined", "Отклонено"
        CANCELED = "canceled", "Отменено"

    booking = models.ForeignKey(
        Booking, related_name="extensions", on_delete=models.CASCADE
    )
    original_end = models.DateTimeField()
    requested_end = models.DateTimeField()
    reason = models.CharField(max_length=400, blank=True)
    created = models.DateTimeField(default=timezone.now)
    state = models.CharField(max_length=12, choices=State, default=State.PENDING)
    decided = models.DateTimeField(null=True)
    reviewer = models.ForeignKey(Member, null=True, on_delete=models.PROTECT)
    note = models.CharField(max_length=400, blank=True)

    class Meta:
        ordering = ["-created", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["booking"],
                condition=models.Q(state="pending"),
                name="single_pending_extension",
            ),
            models.CheckConstraint(
                condition=models.Q(requested_end__gt=models.F("original_end")),
                name="extension_adds_time",
            ),
        ]


class Notification(models.Model):
    class Kind(models.TextChoices):
        APPROVED = "approved", "Заявка согласована"
        DECLINED = "declined", "Заявка отклонена"
        CANCELED = "canceled", "Бронь отменена"
        DUE = "due", "Скоро возврат"
        LATE = "late", "Срок возврата прошёл"
        REPLY = "reply", "Ответ на обращение"
        QUESTION = "question", "Сообщение студента"
        EXTEND = "extend", "Запрос на продление"
        EXTENDED = "extended", "Срок возврата продлён"
        REFUSED = "refused", "Продление отклонено"

    recipient = models.ForeignKey(
        Member, related_name="notifications", on_delete=models.CASCADE
    )
    # Staff inbox entries disappear if access to the laboratory is revoked.
    staff_lab = models.ForeignKey(Lab, null=True, on_delete=models.CASCADE)
    booking = models.ForeignKey(Booking, null=True, on_delete=models.CASCADE)
    ticket = models.ForeignKey(Ticket, null=True, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, choices=Kind)
    text = models.TextField()
    visible_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-visible_at", "-pk"]
        indexes = [
            models.Index(
                fields=["recipient", "read_at", "visible_at"], name="personal_inbox"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(booking__isnull=False, ticket__isnull=True)
                    | models.Q(ticket__isnull=False, booking__isnull=True)
                ),
                name="notification_one_target",
            )
        ]
