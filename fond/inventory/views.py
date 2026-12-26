from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from .domain import (
    S,
    apply_booking,
    assets_for,
    bookings_for,
    employee,
    labs_for,
    log,
    service_asset,
    tickets_for,
    unavailable,
)
from .forms import AssetForm, BookingForm, LabForm, SignIn, SignUp, TicketForm
from .models import Asset, Member, Reply, Work


def entry(request, register=False):
    if request.user.is_authenticated:
        return redirect("home")
    form = (SignUp if register else SignIn)(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if register:
            try:
                with transaction.atomic():
                    member = Member.objects.create_user(
                        username=data["email"],
                        email=data["email"],
                        password=data["password"],
                        name=data["name"],
                    )
            except IntegrityError:
                form.add_error("email", "Этот адрес уже зарегистрирован.")
            else:
                login(request, member)
                return redirect("catalog")
        else:
            member = authenticate(
                request, username=data["email"], password=data["password"]
            )
            if member:
                login(request, member)
                return redirect("home")
            form.add_error(None, "Проверьте адрес и пароль для Лабфонда.")
    return render(
        request,
        "entry.html",
        {
            "form": form,
            "register": register,
        },
    )


@require_POST
def signout(request):
    logout(request)
    return redirect("login")


@login_required
def home(request):
    return redirect("bookings" if request.user.employee else "catalog")


def asset_status(asset):
    if asset.condition != Asset.Condition.GOOD:
        return asset.get_condition_display()
    if any(b.state == S.OUT for b in asset.bookings.all()):
        return "На руках"
    now = timezone.now()
    if any(b.state == S.READY and b.start <= now < b.end for b in asset.bookings.all()):
        return "Забронирован"
    return "Доступен"


@login_required
def catalog(request):
    rows = assets_for(request.user).prefetch_related("bookings").order_by("code")
    labs = labs_for(request.user)
    term = request.GET.get("q", "").strip().casefold()
    lab_id = request.GET.get("lab", "")
    if lab_id.isdecimal():
        rows = rows.filter(lab_id=lab_id)
    status = request.GET.get("status", "")
    assets = []
    for asset in rows:
        # SQLite's default case-insensitive comparison covers ASCII only.
        if (
            term
            and term
            not in " ".join(
                (asset.code, asset.title, asset.model, asset.purpose)
            ).casefold()
        ):
            continue
        asset.display_status = asset_status(asset)
        if not status or asset.display_status == status:
            assets.append(asset)
    return render(
        request,
        "catalog.html",
        {
            "assets": assets,
            "labs": labs,
            "term": term,
            "lab_id": lab_id,
            "status": status,
            "statuses": [
                "Доступен",
                "На руках",
                "Забронирован",
                "Требует проверки",
                "Неисправен",
            ],
            "nav": "catalog",
        },
    )


def render_asset(request, asset, form=None, work_error=None):
    now = timezone.localtime().replace(second=0, microsecond=0)
    history = asset.events.select_related("author")
    if not request.user.employee:
        history = history.filter(booking__user=request.user)
    schedule = asset.bookings.filter(
        Q(state=S.OUT) | Q(state=S.READY, end__gt=now)
    ).order_by("start")
    return render(
        request,
        "asset.html",
        {
            "item": asset,
            "display_status": asset_status(asset),
            "form": form,
            "schedule": schedule,
            "events": history[:30],
            "work": asset.works.filter(finished__isnull=True).first(),
            "work_error": work_error,
            "nav": "catalog",
        },
    )


@login_required
def asset_detail(request, pk):
    asset = get_object_or_404(assets_for(request.user), pk=pk)
    now = timezone.localtime().replace(second=0, microsecond=0)
    form = BookingForm(
        request.POST or None, initial={"start": now, "end": now + timedelta(hours=2)}
    )
    if request.method == "POST":
        if request.user.employee:
            raise PermissionDenied
        if form.is_valid():
            with transaction.atomic():
                asset.refresh_from_db()
                existing = asset.bookings.filter(
                    user=request.user,
                    state__in=[S.WAIT, S.READY, S.OUT],
                    start=form.cleaned_data["start"],
                    end=form.cleaned_data["end"],
                    purpose=form.cleaned_data["purpose"],
                ).first()
                if existing:
                    return redirect("booking", existing.pk)
                conflict = unavailable(
                    asset, form.cleaned_data["start"], form.cleaned_data["end"]
                )
                if conflict:
                    form.add_error(None, conflict)
                else:
                    b = form.save(commit=False)
                    b.user, b.asset = request.user, asset
                    b.save()
                    log(request.user, asset, "Заявка отправлена", b)
                    messages.success(
                        request, "Заявка отправлена сотруднику лаборатории."
                    )
                    return redirect("booking", b.pk)
    return render_asset(request, asset, form)


@login_required
def asset_edit(request, pk=None):
    if not request.user.employee:
        raise PermissionDenied
    asset = get_object_or_404(assets_for(request.user), pk=pk) if pk else None
    form = AssetForm(request.user, request.POST or None, instance=asset)
    if asset:
        form.fields["lab"].disabled = True
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                old_location = Asset.objects.get(pk=pk).location if pk else ""
                asset = form.save()
                log(
                    request.user,
                    asset,
                    f"Место хранения: {old_location} → {asset.location}"
                    if pk and old_location != asset.location
                    else "Паспорт обновлён"
                    if pk
                    else "Добавлен прибор",
                )
        except IntegrityError:
            form.add_error("code", "Этот номер уже занят.")
        else:
            return redirect("asset", asset.pk)
    return render(
        request,
        "edit.html",
        {
            "form": form,
            "title": "Паспорт прибора" if pk else "Новый прибор",
            "nav": "catalog",
        },
    )


@login_required
def bookings(request):
    rows = bookings_for(request.user)
    if request.GET.get("q"):
        term = request.GET["q"].strip().casefold()
        rows = [
            r
            for r in rows
            if term
            in f"{r.number} {r.asset.code} {r.asset.title} {r.user.name}".casefold()
        ]
    else:
        rows = list(rows)
    states = [
        ("all", "Все"),
        ("wait", "На согласовании"),
        ("ready", "Согласованы"),
        ("out", "На руках"),
        ("late", "Просрочены"),
        ("history", "История"),
    ]
    selected = request.GET.get("state", "all")

    def matches(r, k):
        if k == "late":
            return r.state == S.OUT and r.end < timezone.now()
        if k == "history":
            return r.state in (S.DONE, S.NO, S.CANCEL) or r.label == "Срок истёк"
        return k == "all" or r.state == k and r.label != "Срок истёк"

    tabs = [(k, label, sum(matches(b, k) for b in rows)) for k, label in states]
    return render(
        request,
        "bookings.html",
        {
            "rows": [b for b in rows if matches(b, selected)],
            "tabs": tabs,
            "selected": selected,
            "nav": "bookings",
        },
    )


@login_required
def booking_detail(request, pk):
    b = get_object_or_404(bookings_for(request.user), pk=pk)
    error = None
    if request.method == "POST":
        try:
            apply_booking(request.user, b.pk, request.POST.get("action"), request.POST)
        except ValidationError as err:
            error = err.messages[0]
            b.refresh_from_db()
        else:
            messages.success(request, "Изменения сохранены.")
            return redirect("booking", pk)
    return render(
        request,
        "booking.html",
        {
            "b": b,
            "events": b.events.select_related("author"),
            "nav": "bookings",
            "error": error,
            "submitted": request.POST,
            "selected_kit": request.POST.getlist("kit") if error else b.issued_kit,
        },
    )


@login_required
def laboratories(request):
    labs = labs_for(request.user).annotate(total=Count("asset")).order_by("room")
    return render(request, "labs.html", {"labs": labs, "nav": "labs"})


@login_required
def lab_edit(request, pk=None):
    if not request.user.head:
        raise PermissionDenied
    lab = get_object_or_404(labs_for(request.user), pk=pk) if pk else None
    form = LabForm(request.POST or None, instance=lab)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            lab = form.save()
            request.user.labs.add(lab)
        return redirect("labs")
    return render(
        request,
        "edit.html",
        {
            "form": form,
            "title": "Лаборатория" if pk else "Новая лаборатория",
            "nav": "labs",
        },
    )


@login_required
def maintenance(request):
    if not request.user.employee:
        raise PermissionDenied
    rows = (
        Work.objects.filter(asset__lab__in=labs_for(request.user))
        .select_related("asset", "asset__lab")
        .order_by("-opened")
    )
    done = request.GET.get("state") == "done"
    return render(
        request,
        "maintenance.html",
        {
            "works": rows.filter(finished__isnull=not done),
            "done": done,
            "nav": "maintenance",
        },
    )


@require_POST
@login_required
def work_change(request, pk):
    asset = get_object_or_404(assets_for(request.user), pk=pk)
    try:
        service_asset(
            request.user,
            asset,
            request.POST.get("reason", ""),
            request.POST.get("action") == "finish",
            request.POST.get("result"),
        )
    except ValidationError as err:
        return render_asset(request, asset, work_error=err.messages[0])
    else:
        messages.success(request, "Состояние и история прибора обновлены.")
    return redirect("asset", pk)


@login_required
def tickets(request):
    return render(
        request,
        "tickets.html",
        {"tickets": tickets_for(request.user), "nav": "tickets"},
    )


@login_required
def ticket_new(request):
    item_id = request.GET.get("asset")
    try:
        asset = (
            get_object_or_404(assets_for(request.user), pk=item_id) if item_id else None
        )
    except ValidationError as error:
        raise Http404 from error
    form = TicketForm(
        request.user,
        request.POST or None,
        initial={"lab": asset.lab_id if asset else None},
    )
    if asset:
        form.fields["lab"].disabled = True
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            ticket = form.save(commit=False)
            ticket.user, ticket.asset = request.user, asset
            ticket.save()
            Reply.objects.create(
                ticket=ticket, author=request.user, body=form.cleaned_data["body"]
            )
        return redirect("ticket", ticket.pk)
    return render(
        request,
        "edit.html",
        {
            "form": form,
            "title": "Новое обращение",
            "subtitle": str(asset)
            if asset
            else "Сообщение увидят сотрудники выбранной лаборатории.",
            "nav": "tickets",
            "submit": "Отправить",
        },
    )


@login_required
def ticket_detail(request, pk):
    ticket = get_object_or_404(tickets_for(request.user), pk=pk)
    reply_error = None
    if request.method == "GET" and "after" in request.GET:
        cursor = request.GET["after"]
        if not cursor.isascii() or not cursor.isdecimal() or len(cursor) > 18:
            return HttpResponse(status=400)
        replies = list(
            ticket.replies.filter(pk__gt=int(cursor)).select_related("author")
        )
        if not replies and not ticket.closed:
            return HttpResponse(status=204)
        fragment = render_to_string(
            "replies.html", {"replies": replies}, request=request
        )
        return JsonResponse({"html": fragment, "closed": ticket.closed})
    if request.method == "POST":
        with transaction.atomic():
            ticket = get_object_or_404(tickets_for(request.user), pk=pk)
            if request.POST.get("action") == "close":
                employee(request.user, ticket.lab)
                ticket.closed = True
            else:
                body = request.POST.get("body", "").strip()
                if ticket.closed or not 1 <= len(body) <= 2000:
                    reply_error = (
                        "Обращение уже закрыто."
                        if ticket.closed
                        else "Введите сообщение длиной от 1 до 2000 символов."
                    )
                else:
                    Reply.objects.create(ticket=ticket, author=request.user, body=body)
            if not reply_error:
                ticket.updated = timezone.now()
                ticket.save()
                return redirect("ticket", pk)
    return render(
        request,
        "ticket.html",
        {
            "ticket": ticket,
            "reply_error": reply_error,
            "replies": ticket.replies.select_related("author"),
            "nav": "tickets",
        },
    )


@login_required
def team(request):
    if not request.user.head:
        raise PermissionDenied
    labs = labs_for(request.user)
    assignment_error = None
    if request.method == "POST":
        if not request.POST.get("lab", "").isdecimal():
            raise Http404
        lab = get_object_or_404(labs, pk=request.POST.get("lab"))
        member = Member.objects.filter(
            username=request.POST.get("email", "").strip().lower()
        ).first()
        if not member:
            assignment_error = "Пользователь должен сначала зарегистрироваться."
        elif member.head:
            assignment_error = "У пользователя уже есть права заведующего."
        elif request.POST.get("action") not in {"add", "remove"}:
            assignment_error = "Выберите действие."
        else:
            with transaction.atomic():
                if request.POST.get("action") == "remove":
                    member.labs.remove(lab)
                else:
                    member.labs.add(lab)
                member.role = (
                    Member.Role.TECH if member.labs.exists() else Member.Role.STUDENT
                )
                member.save(update_fields=["role"])
            messages.success(request, "Права обновлены.")
            return redirect("team")
    staff = (
        Member.objects.filter(labs__in=labs)
        .distinct()
        .prefetch_related("labs")
        .order_by("name")
    )
    return render(
        request,
        "team.html",
        {
            "staff": staff,
            "labs": labs,
            "nav": "team",
            "assignment_error": assignment_error,
        },
    )
