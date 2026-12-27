from uuid import UUID

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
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
from .forms import BookingForm
from .models import Kit


def presets_for(user):
    return (
        Kit.objects.filter(lab__in=labs_for(user))
        .select_related("lab")
        .prefetch_related("items")
    )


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


def matching_kits(rows, query):
    # SQLite's default case-insensitive search doesn't fold Cyrillic.
    words = query.casefold().split()
    if not words:
        return rows
    matched = []
    for kit in rows.iterator(chunk_size=100):
        fields = [kit.title, str(kit.lab), *(str(a) for a in kit.items.all())]
        haystack = " ".join(fields).casefold()
        if all(word in haystack for word in words):
            matched.append(kit)
    return matched


@login_required
def kits(request):
    rows = presets_for(request.user)
    if not request.user.employee:
        rows = rows.filter(active=True)
    query = request.GET.get("q", "").strip()
    page = Paginator(matching_kits(rows, query), 10).get_page(request.GET.get("page"))
    return render(
        request,
        "kits.html",
        {"kits": page, "query": query, "nav": "catalog", **tray(request.user)},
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
        form.save()
        messages.success(
            request, "Комплект сохранён. Состав уже поданных заявок остался прежним."
        )
        return redirect("kits")
    return render(
        request, "kit-edit.html", {"form": form, "nav": "catalog", "kit": kit}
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
        return redirect("checkout")
    return redirect("catalog")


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
    if slots and not form.is_bound:
        chosen = next(
            (s for s in slots if s["suggest_start"] == request.GET.get("start")),
            slots[0],
        )
        form.initial.update(start=chosen["suggest_start"], end=chosen["suggest_end"])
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
