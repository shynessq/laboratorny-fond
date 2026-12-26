from getpass import getpass
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from inventory.models import Lab, Member


class Command(BaseCommand):
    help = "Создать учётную запись сотрудника. Пароль вводится в терминале."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--name", required=True)
        parser.add_argument("--role", choices=["tech", "head"], required=True)
        parser.add_argument("--room", nargs="+")

    @transaction.atomic
    def handle(self, *args, **opts):
        email = opts["email"].strip().lower()
        if (
            not email.endswith("@sfedu.ru")
            or Member.objects.filter(username=email).exists()
        ):
            raise CommandError("Укажите новый адрес @sfedu.ru.")
        labs = (
            Lab.objects.filter(room__in=opts["room"])
            if opts["room"]
            else Lab.objects.all()
        )
        if not labs.exists():
            raise CommandError("Сначала создайте лабораторию.")
        secret = getpass("Пароль для сайта: ")
        if len(secret) < 8:
            raise CommandError("Нужно не менее восьми символов.")
        m = Member.objects.create_user(
            username=email,
            email=email,
            name=opts["name"],
            role=opts["role"],
            password=secret,
        )
        m.labs.set(labs)
        self.stdout.write("Учётная запись создана.")
