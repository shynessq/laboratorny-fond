from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name):
    return format_html(
        '<img class="icon" src="{}" width="20" height="20" alt="">',
        static("icons/" + name + ".svg"),
    )


@register.simple_tag
def badge(value):
    good = {
        "Свободен",
        "Свободен сейчас",
        "Доступен",
        "Исправен",
        "Согласована",
        "Возвращено",
        "Закрыто",
    }
    warn = {
        "Занят",
        "На обслуживании",
        "Требует проверки",
        "На согласовании",
        "На руках",
        "Забронирован",
        "Открыто",
    }
    bad = {"Просрочено", "Неисправен", "Отклонена"}
    color = (
        "good"
        if value in good
        else "warn"
        if value in warn
        else "bad"
        if value in bad
        else "neutral"
    )
    return format_html('<span class="badge {}">{}</span>', color, value)
