"""Student shortcuts, current handovers and cross-device bookmarks."""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Min, Prefetch
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .domain import assets_for, bookings_for
from .finder import find_assets, find_kits, with_status
from .kit_views import tray, visible_kits
from .live import revision
from .models import Booking, Extension


def shortcuts(user):
    if user.employee:
        return {}
    loans = user.booking_set.filter(state=Booking.State.OUT).aggregate(
        loan_count=Count("pk"), first_due=Min("end")
    )
    return {
        **loans,
        "is_late": bool(loans["first_due"] and loans["first_due"] <= timezone.now()),
        "saved_count": user.favorite_assets.count()
        + user.favorite_kits.filter(active=True).count(),
    }


@login_required
@never_cache
def my_devices(request):
    user = request.user
    if user.employee:
        raise PermissionDenied
    version = revision(user)
    now = timezone.localtime()
    loans = (
        bookings_for(user)
        .filter(parent=None, state=Booking.State.OUT)
        .prefetch_related(
            "companions__asset",
            Prefetch(
                "extensions",
                queryset=Extension.objects.filter(state=Extension.State.PENDING),
                to_attr="pending",
            ),
        )
        .order_by("end", "pk")
    )
    for item in loans:
        item.late = item.end <= now
        item.soon = not item.late and item.end <= now + timedelta(hours=24)
        item.parts_list = item.lines
    return render(
        request,
        "my-devices.html",
        {
            "nav": "bookings",
            "loans": loans,
            "version": version,
            "now": now,
            **shortcuts(user),
        },
    )


@login_required
@never_cache
def favorites(request):
    user = request.user
    if user.employee:
        raise PermissionDenied
    query = request.GET.get("q", "").strip()[:160]
    assets = with_status(
        find_assets(user.favorite_assets.select_related("lab"), query)
    ).order_by("title", "code")
    kits = find_kits(
        user.favorite_kits.select_related("lab").filter(active=True), query, None, False
    )
    return render(
        request,
        "favorites.html",
        {
            "nav": "catalog",
            "term": query,
            "assets": Paginator(assets, 20).get_page(request.GET.get("devices")),
            "kits": Paginator(kits, 10).get_page(request.GET.get("sets")),
            **tray(user),
            **shortcuts(user),
        },
    )


@login_required
@require_POST
def save_favorite(request, asset_id=None, kit_id=None):
    user = request.user
    if user.employee:
        raise PermissionDenied
    if asset_id:
        obj = get_object_or_404(assets_for(user), pk=asset_id)
        collection = user.favorite_assets
    else:
        obj = get_object_or_404(visible_kits(user), pk=kit_id)
        collection = user.favorite_kits
    action = request.POST.get("save")
    if action not in ("1", "0"):
        return HttpResponseBadRequest()
    if action == "1":
        collection.add(obj)
    else:
        collection.remove(obj)
    if request.headers.get("X-Favorite"):
        return JsonResponse(
            {
                "saved": action == "1",
                "count": user.favorite_assets.count()
                + user.favorite_kits.filter(active=True).count(),
            }
        )
    messages.success(
        request, "Добавлено в избранное." if action == "1" else "Удалено из избранного."
    )
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        target, {request.get_host()}, require_https=request.is_secure()
    ):
        target = reverse("favorites")
    return redirect(target)
