from django.urls import path

from . import kit_views as kits
from . import live
from . import views as v

urlpatterns = [
    path("", v.home, name="home"),
    path("login/", v.entry, name="login"),
    path("register/", v.entry, {"register": True}, name="register"),
    path("logout/", v.signout, name="logout"),
    path("calendar/", live.calendar, name="calendar"),
    path("calendar/action/", live.calendar_action, name="calendar-action"),
    path("calendar/compare/", live.compare, name="compare"),
    path("updates/", live.updates, name="updates"),
    path("waiting/", live.waiting, name="waiting"),
    path("waiting/<int:pk>/leave/", live.unwatch, name="unwatch"),
    path("kits/", kits.kits, name="kits"),
    path("kits/picker/", kits.picker, name="kit-picker"),
    path("kits/<int:pk>/", kits.contents, name="kit-contents"),
    path("kits/new/", kits.kit_edit, name="kit-new"),
    path("kits/<int:pk>/edit/", kits.kit_edit, name="kit-edit"),
    path("selection/", kits.change_selection, name="selection"),
    path("checkout/change/<uuid:pk>/", kits.swap, name="swap"),
    path("checkout/", kits.checkout, name="checkout"),
    path("catalog/", v.catalog, name="catalog"),
    path("equipment/new/", v.asset_edit, name="asset-new"),
    path("equipment/<uuid:pk>/", v.asset_detail, name="asset"),
    path("equipment/<uuid:pk>/edit/", v.asset_edit, name="asset-edit"),
    path("equipment/<uuid:pk>/work/", v.work_change, name="work"),
    path("bookings/", v.bookings, name="bookings"),
    path("bookings/<int:pk>/", v.booking_detail, name="booking"),
    path("labs/", v.laboratories, name="labs"),
    path("labs/new/", v.lab_edit, name="lab-new"),
    path("labs/<int:pk>/edit/", v.lab_edit, name="lab-edit"),
    path("maintenance/", v.maintenance, name="maintenance"),
    path("support/", v.tickets, name="tickets"),
    path("support/new/", v.ticket_new, name="ticket-new"),
    path("support/<int:pk>/", v.ticket_detail, name="ticket"),
    path("team/", v.team, name="team"),
]
