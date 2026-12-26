from datetime import timedelta
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import Asset, Booking, Lab, Member, Ticket
from .domain import labs_for


class SignIn(forms.Form):
    email = forms.EmailField(
        label="Почта",
        max_length=150,
        widget=forms.EmailInput(
            attrs={"autocomplete": "username", "placeholder": "name@sfedu.ru"}
        ),
    )
    password = forms.CharField(
        label="Пароль",
        max_length=128,
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class SignUp(SignIn):
    name = forms.CharField(
        label="Имя и фамилия",
        max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    password = forms.CharField(
        label="Пароль для Лабфонда",
        min_length=8,
        max_length=128,
        strip=False,
        help_text="От 8 символов. Придумайте отдельный пароль для этого сайта.",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    field_order = ["name", "email", "password"]

    def clean_email(self):
        email = super().clean_email()
        if email.rpartition("@")[2] != "sfedu.ru":
            raise ValidationError("Используйте адрес в домене @sfedu.ru.")
        if Member.objects.filter(username=email).exists():
            raise ValidationError("Этот адрес уже зарегистрирован.")
        return email


class AssetForm(forms.ModelForm):
    class Meta:
        model = Asset
        fields = ["code", "title", "model", "purpose", "lab", "location", "kit"]
        labels = {"title": "Тип или название прибора"}

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lab"].queryset = labs_for(user)

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        if (
            Asset.objects.filter(code__iexact=code)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise ValidationError("Этот номер уже занят.")
        return code

    def clean_kit(self):
        parts = [p.strip() for p in self.cleaned_data["kit"].split(",")]
        if not all(parts) or len(parts) != len(set(parts)):
            raise ValidationError("Укажите каждую позицию один раз через запятую.")
        return ", ".join(parts)


class LabForm(forms.ModelForm):
    class Meta:
        model = Lab
        fields = ["title", "room", "pickup"]


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["start", "end", "purpose"]
        widgets = {
            name: forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            )
            for name in ("start", "end")
        }
        widgets["purpose"] = forms.Textarea(
            attrs={
                "rows": 2,
                "placeholder": "Например, измерить напряжение на лабораторной работе",
            }
        )

    def clean(self):
        data = super().clean()
        start, end = data.get("start"), data.get("end")
        if start and end and end <= start:
            self.add_error("end", "Возврат должен быть позже получения.")
        if start and start < timezone.now() - timedelta(minutes=10):
            self.add_error("start", "Выберите текущее или будущее время.")
        if end and end <= timezone.now():
            self.add_error("end", "Период уже закончился.")
        return data


class TicketForm(forms.ModelForm):
    body = forms.CharField(
        label="Сообщение", max_length=2000, widget=forms.Textarea(attrs={"rows": 4})
    )

    class Meta:
        model = Ticket
        fields = ["lab", "subject"]
        labels = {"lab": "Лаборатория"}

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lab"].queryset = labs_for(user)
