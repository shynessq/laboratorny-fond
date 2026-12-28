from urllib.parse import urlencode
from uuid import UUID

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Exists, OuterRef, When
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .availability import selected_date, service_reason
from .bundles import (
    check_lab,
    selection_for,
    shared_schedule,
    submit_selection,
    update_selection,
)
from .domain import assets_for, bookings_for, labs_for
from .finder import FREE, by_lab, find_assets, find_kits, with_status
from .forms import BookingForm
from .models import Asset, Kit
from .planner import only_available, read_window


def presets_for(user):
    return Kit.objects.filter(lab__in=labs_for(user)).select_related("lab")


def tray(user):
    if user.employee:
        return {}
    draft, items = selection_for(user)
    return {
        "selection": items,
        "chosen": [str(item.pk) for item in items],
        "revision": str(draft.revision) if items else "",
        "selection_title": draft.title if draft else "",
        # Only count when rendering the empty selection, never load example rows here.
        "available_kits": presets_for(user).filter(active=True),
    }


def time_filter(params):
    raw = params.get("date", "")
    day = selected_date(raw)
    start, end = params.get("from", ""), params.get("to", "")
    window, error = read_window(day, start, end)
    if raw and raw != day.isoformat():
        error = "Проверьте дату."
    if day != timezone.localdate() and not (start or end):
        error = "Для выбранной даты укажите часы выдачи и возврата."
    return {
        "day": day,
        "today": timezone.localdate(),
        "start_time": start,
        "end_time": end,
        "window": window if not error else None,
        "time_error": error,
    }


def visible_kits(user):
    rows = presets_for(user)
    return (
        rows
        if user.employee
        else rows.filter(active=True).annotate(
            saved=Exists(user.favorite_kits.filter(pk=OuterRef("pk")))
        )
    )


@login_required
def kits(request):
    params = request.GET
    query = params.get("q", "").strip()[:160]
    lab_id = params.get("lab", "")
    rows = by_lab(visible_kits(request.user), lab_id)
    period = time_filter(params)
    free_only = params.get("free") == "1"
    rows = find_kits(rows, query, period["window"], free_only)
    if period["time_error"]:
        rows = rows.none()
    page = Paginator(rows, 10).get_page(params.get("page"))
    for kit in page:
        kit.names = list(dict.fromkeys(item.title for item in kit.sample))[:3]
        kit.extra = kit.size - len(kit.names)
        if kit.blocked and kit.sample:
            status = kit.sample[0].display_status
            kit.problem = "Занят" if status in ("На руках", "Забронирован") else status
    return render(
        request,
        "kits.html",
        {
            "kits": page,
            "query": query,
            "free_only": free_only,
            "lab_id": lab_id,
            "labs": labs_for(request.user).order_by("room"),
            "nav": "catalog",
            **period,
            **tray(request.user),
        },
    )


@login_required
def contents(request, pk):
    kit = get_object_or_404(visible_kits(request.user), pk=pk)
    period = time_filter(request.GET)
    query = request.GET.get("member", "").strip()[:160]
    inventory = with_status(kit.items.all(), period["window"])
    kit.blocked = inventory.exclude(display_status=FREE).exists()
    rows = find_assets(inventory, query, storage=request.user.employee).order_by(
        Case(When(display_status=FREE, then=1), default=0), "code"
    )
    page = Paginator(rows, 24).get_page(request.GET.get("part"))
    return render(
        request,
        "kit-contents.html",
        {
            "kit": kit,
            "members": page,
            "member": query,
            "nav": "catalog",
            **period,
            **tray(request.user),
        },
    )


def picker_data(user, lab, query="", page=None):
    rows = assets_for(user).filter(lab=lab) if lab else Asset.objects.none()
    rows = with_status(find_assets(rows, query, storage=True)).order_by("code")
    return {"devices": Paginator(rows, 12).get_page(page), "search": query, "lab": lab}


@login_required
def picker(request):
    if not request.user.employee:
        raise PermissionDenied
    raw = request.GET.get("lab", "")
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 18:
        raise Http404
    lab = get_object_or_404(labs_for(request.user), pk=raw)
    return render(
        request,
        "picker.html",
        picker_data(
            request.user,
            lab,
            request.GET.get("q", "").strip()[:160],
            request.GET.get("page"),
        ),
    )


class KitForm(forms.ModelForm):
    class Meta:
        model = Kit
        fields = ["title", "items", "active"]
        widgets = {"items": forms.CheckboxSelectMultiple}

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["items"].queryset = assets_for(user).order_by("lab__room", "code")

    def clean(self):
        data = super().clean()
        items = data.get("items")
        if items is None:
            return data
        if len(items) < 2:
            raise ValidationError("Выберите хотя бы два прибора.")
        check_lab(items)
        self.instance.lab = items[0].lab
        duplicates = Kit.objects.filter(lab=self.instance.lab, title=data.get("title"))
        if duplicates.exclude(pk=self.instance.pk).exists():
            self.add_error("title", "Такой комплект уже есть в лаборатории.")
        return data


@login_required
@transaction.atomic
def kit_edit(request, pk=None):
    if not request.user.employee:
        raise PermissionDenied
    kit = get_object_or_404(presets_for(request.user), pk=pk) if pk else None
    form = KitForm(
        request.user, request.POST if request.method == "POST" else None, instance=kit
    )
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(
            request, "Комплект сохранён. Состав уже поданных заявок остался прежним."
        )
        if presets_for(request.user)[10:11].exists():
            location = reverse("kits") + "?" + urlencode({"q": saved.title})
            return redirect(f"{location}#kit-{saved.pk}")
        return redirect("kits")
    labs = list(labs_for(request.user).order_by("room"))
    values = form["items"].value() or []
    ids = []
    for value in values:
        try:
            ids.append(UUID(str(value)))
        except ValueError:
            continue
    chosen = list(assets_for(request.user).filter(pk__in=ids).order_by("code"))
    initial = next(
        (lab for lab in labs if str(lab.pk) == request.POST.get("lab")), None
    )
    lab = chosen[0].lab if chosen else initial or (labs[0] if labs else None)
    return render(
        request,
        "kit-edit.html",
        {
            "form": form,
            "nav": "catalog",
            "kit": kit,
            "labs": labs,
            "chosen_items": chosen,
            **picker_data(request.user, lab),
        },
    )


def selection_command(request):
    data = request.POST
    action, assets, title = data.get("action"), [], ""
    if action in ("add", "remove"):
        asset = get_object_or_404(assets_for(request.user), pk=data.get("asset"))
        if action == "add" and service_reason(asset):
            raise ValidationError(f"{asset.code} сейчас недоступен для бронирования.")
        assets = [asset]
    elif action == "replace":
        if data.get("preset"):
            preset = get_object_or_404(
                presets_for(request.user), pk=int(data["preset"]), active=True
            )
            assets, title = list(preset.items.all()), preset.title
        else:
            b = get_object_or_404(
                bookings_for(request.user), pk=int(data.get("repeat", "")), parent=None
            )
            assets, title = [line.asset for line in b.lines], b.bundle_name
    update_selection(request.user, data.get("revision", ""), action, assets, title)


@login_required
@require_POST
@transaction.atomic
def change_selection(request):
    if request.user.employee:
        raise PermissionDenied
    error = ""
    try:
        selection_command(request)
    except ValidationError as exc:
        error = exc.messages[0]
    except (ValueError, OverflowError) as exc:
        raise Http404 from exc
    if request.headers.get("Accept") == "application/json":
        data = tray(request.user)
        return JsonResponse(
            {
                "error": error,
                "chosen": data["chosen"],
                "revision": data["revision"],
                "html": render_to_string("tray.html", data, request=request),
            }
        )
    if error:
        messages.error(request, error)
    if (
        request.POST.get("next") == "checkout"
        or request.POST.get("action") == "replace"
    ):
        if not error and request.POST.get("preset"):
            period = time_filter(request.POST)
            if period["window"]:
                start, end = period["window"]
                params = urlencode(
                    {
                        "date": start.date(),
                        "start": start.strftime("%Y-%m-%dT%H:%M"),
                        "end": end.strftime("%Y-%m-%dT%H:%M"),
                    }
                )
                return redirect(f"{reverse('checkout')}?{params}")
        return redirect("checkout")
    return redirect("catalog")


def desired_window(params):
    start, end = params.get("start", ""), params.get("end", "")
    day = selected_date(params.get("date"))
    if start[:11] == end[:11] == day.isoformat() + "T":
        return read_window(day, start[11:], end[11:])[0]
    return None


def period_query(day, window):
    data = {"date": day.isoformat()}
    if window:
        data.update(
            start=window[0].strftime("%Y-%m-%dT%H:%M"),
            end=window[1].strftime("%Y-%m-%dT%H:%M"),
        )
    return "?" + urlencode(data)


@login_required
def swap(request, pk):
    if request.user.employee:
        raise PermissionDenied
    draft, items = selection_for(request.user)
    old = next((a for a in items if a.pk == pk), None)
    if not old:
        messages.error(request, "Состав изменился. Проверьте выбранные приборы.")
        return redirect("checkout")
    day = selected_date(request.GET.get("date"))
    window = desired_window(request.GET)
    back = reverse("checkout") + period_query(day, window)
    rows = (
        assets_for(request.user)
        .filter(lab=old.lab, condition=Asset.Condition.GOOD)
        .exclude(pk__in=[i.pk for i in items])
    )
    if window:
        rows = only_available(rows, *window)
    else:
        rows = with_status(rows).filter(display_status=FREE)
    if request.method == "POST":
        try:
            with transaction.atomic():
                replacement = rows.filter(pk=request.POST.get("asset")).first()
                if not replacement:
                    raise ValidationError("Прибор уже недоступен. Выберите другой.")
                updated = [replacement if item.pk == pk else item for item in items]
                update_selection(
                    request.user, request.POST.get("revision", ""), "replace", updated
                )
        except ValidationError as err:
            messages.error(request, err.messages[0])
        else:
            messages.success(request, f"{old.code} заменён на {replacement.code}.")
        return redirect(back)
    term = request.GET.get("q", "").strip()[:160]
    rows = find_assets(rows, term).order_by(
        Case(
            When(title=old.title, model=old.model, then=0),
            When(title=old.title, then=1),
            default=2,
        ),
        "code",
    )
    page = Paginator(rows, 16).get_page(request.GET.get("page"))
    return render(
        request,
        "swap.html",
        {
            "old": old,
            "nav": "catalog",
            "revision": draft.revision,
            "back": back,
            "query": term,
            "items": page,
            "window": window,
        },
    )


@login_required
def checkout(request):
    if request.user.employee:
        raise PermissionDenied
    form = BookingForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            revision = UUID(request.POST.get("revision", ""))
            b = submit_selection(request.user, revision, form.cleaned_data)
        except ValueError as exc:
            raise Http404 from exc
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Заявка отправлена в лабораторию.")
            return redirect("booking", b.pk)
    data = tray(request.user)
    if not data["selection"]:
        if form.is_bound:
            messages.error(request, "Выбор изменился. Проверьте раздел «Заявки».")
        return redirect("kits")
    day = selected_date(request.POST.get("start", "")[:10] or request.GET.get("date"))
    cal, slots = shared_schedule(data["selection"], day, request.user)
    interval = desired_window(request.GET)
    data["period_query"] = period_query(day, interval)
    if not form.is_bound:
        if interval:
            form.initial.update(start=request.GET["start"], end=request.GET["end"])
            slot = next(
                (
                    s
                    for s in slots
                    if s["start"] <= interval[0] and interval[1] <= s["end"]
                ),
                None,
            )
            if slot:
                slot["immediate"] = slot["immediate"] and interval[0] == slot["start"]
                slot.update(
                    suggest_start=request.GET["start"], suggest_end=request.GET["end"]
                )
                data["chosen_window"] = interval
            else:
                messages.warning(
                    request,
                    "На это время доступны не все приборы. Замените занятые или выберите другое время.",
                )
        elif slots:
            form.initial.update(
                start=slots[0]["suggest_start"], end=slots[0]["suggest_end"]
            )
    for row in cal["rows"]:
        if interval:
            free = any(
                slot["kind"] == "free"
                and slot["start"] <= interval[0]
                and interval[1] <= slot["end"]
                for slot in row["slots"]
            )
        else:
            free = any(slot["kind"] == "free" for slot in row["slots"])
        if not free:
            row["asset"].block_reason = next(
                (slot["label"] for slot in row["slots"] if slot["kind"] == "service"),
                "Нет свободного времени" if not interval else "Занят в это время",
            )
    data["selection"].sort(key=lambda asset: not getattr(asset, "block_reason", ""))
    return render(
        request,
        "checkout.html",
        {
            **data,
            "form": form,
            "cal": cal,
            "slots": slots,
            "nav": "catalog",
            "lab": data["selection"][0].lab,
        },
    )
