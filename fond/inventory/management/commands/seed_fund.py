from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
from inventory.models import Asset, Booking, Event, Lab, Member, Work


class Command(BaseCommand):
    help = "Добавить исходный набор вымышленных приборов в пустой фонд."

    @transaction.atomic
    def handle(self, *args, **options):
        if Asset.objects.exists():
            self.stdout.write("Фонд уже заполнен.")
            return
        labs = [
            Lab.objects.create(title=n, room=r, pickup=p)
            for n, r, p in [
                ("Измерительная техника", "Б-214", "Корпус Б, 2 этаж, стойка Б-214"),
                ("Радиоэлектроника", "Б-216", "Корпус Б, 2 этаж, стойка Б-216"),
            ]
        ]
        samples = [
            (
                "EQ-041",
                "Мультиметр",
                "UT61E",
                "Измерение напряжения, сопротивления и тока.",
                0,
                "Шкаф А · полка 2",
                "Прибор, щупы, чехол",
            ),
            (
                "EQ-042",
                "Мультиметр",
                "UT61E",
                "Измерение напряжения, сопротивления и тока.",
                0,
                "Шкаф А · полка 2",
                "Прибор, щупы, чехол",
            ),
            (
                "EQ-017",
                "Осциллограф",
                "DS1054Z",
                "Наблюдение формы электрического сигнала.",
                0,
                "Стеллаж Б · полка 1",
                "Прибор, пробник, кабель питания",
            ),
            (
                "EQ-033",
                "Блок питания",
                "DP832",
                "Питание лабораторных схем постоянным током.",
                0,
                "Стеллаж Б · полка 2",
                "Прибор, кабель питания",
            ),
            (
                "EQ-054",
                "Термометр",
                "UT320A",
                "Контактная термометрия.",
                0,
                "Шкаф А · полка 1",
                "Прибор, термопара",
            ),
            (
                "EQ-065",
                "Измеритель RLC",
                "UT612",
                "Измерение ёмкости и индуктивности.",
                0,
                "Шкаф А · полка 3",
                "Прибор, зажимы",
            ),
            (
                "EQ-071",
                "Генератор сигналов",
                "DG1022",
                "Генерация периодических сигналов.",
                1,
                "Стеллаж В · полка 1",
                "Прибор, кабель BNC",
            ),
            (
                "EQ-072",
                "Паяльная станция",
                "FX-888D",
                "Монтаж и пайка учебных плат.",
                1,
                "Шкаф Г · полка 2",
                "Станция, паяльник, подставка",
            ),
            (
                "EQ-073",
                "Частотомер",
                "FC250",
                "Измерение частоты сигнала.",
                1,
                "Стеллаж В · полка 2",
                "Прибор, кабель BNC",
            ),
            (
                "EQ-074",
                "Логический анализатор",
                "LA-16",
                "Анализ цифровых сигналов.",
                1,
                "Шкаф Г · полка 1",
                "Прибор, щупы, USB-кабель",
            ),
            (
                "EQ-075",
                "Мультиметр",
                "UT139C",
                "Измерение напряжения и проверка цепи.",
                1,
                "Шкаф Г · полка 3",
                "Прибор, щупы",
            ),
            (
                "EQ-076",
                "Датчик давления",
                "MPX10",
                "Измерение перепада давления.",
                1,
                "Шкаф Г · полка 1",
                "Датчик, переходник",
            ),
        ]
        for code, title, model, purpose, lab_index, location, kit in samples:
            Asset.objects.create(
                code=code,
                title=title,
                model=model,
                purpose=purpose,
                lab=labs[lab_index],
                location=location,
                kit=kit,
            )
        from importlib import import_module
        from django.apps import apps

        import_module("inventory.migrations.0004_starter_kits").starter_kits(apps, None)
        student = Member.objects.create_user(
            username="sample-student",
            name="Анна Соколова",
            password=None,
            is_active=False,
        )
        tech = Member.objects.create_user(
            username="sample-technician",
            name="Олег Миронов",
            password=None,
            is_active=False,
            role="tech",
        )
        now = timezone.now()
        asset = Asset.objects.get(code="EQ-033")
        b = Booking.objects.create(
            user=student,
            asset=asset,
            start=now - timedelta(hours=1),
            end=now + timedelta(days=2),
            state="out",
            purpose="Проверка питания учебного стенда",
            issued=now,
            issued_kit=asset.parts,
        )
        Event.objects.create(asset=asset, booking=b, author=tech, text="Прибор выдан")
        item = Asset.objects.get(code="EQ-065")
        item.condition = "check"
        item.save(update_fields=["condition"])
        Work.objects.create(
            asset=item, reason="Проверить контакт измерительных зажимов."
        )
        self.stdout.write("Добавлены 12 приборов в двух лабораториях.")
