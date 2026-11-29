from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from dictionary.languages import LANGUAGES
from dictionary.providers.registry import DEFAULT_PROVIDER_ORDER
from django.utils.translation import gettext_lazy as _


def default_providers():
    return list(DEFAULT_PROVIDER_ORDER)


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    source_lang = models.CharField(_("Язык текстов"), max_length=8, choices=LANGUAGES, default="en")
    target_lang = models.CharField(_("Язык перевода"), max_length=8, choices=LANGUAGES, default="ru")
    # Порядок опроса словарей: ключи провайдеров из реестра
    providers = models.JSONField(_("Словари"), default=default_providers)
    auto_add_pinned = models.BooleanField(
        _("Добавлять закреплённые слова в словарик"), default=True,
        help_text=_("Закрепили перевод над словом — значит, слово незнакомое: оно сразу попадёт на карточки."),
    )
    session_size = models.PositiveSmallIntegerField(
        _("Карточек за одно повторение"), default=20,
        validators=[MinValueValidator(5), MaxValueValidator(200)],
    )
    # Почта подтверждена кодом из письма — без этого вход не завершается (см. accounts/otp.py)
    email_verified = models.BooleanField(default=False, editable=False)

    def __str__(self):
        return f"Профиль {self.user}"


class EmailCode(models.Model):
    """Одноразовый код из письма: подтверждение почты, второй шаг входа, сброс пароля.

    Хранится только HMAC кода; код действует недолго, число попыток ограничено.
    """

    SIGNUP, LOGIN, VERIFY_EMAIL, RESET = "signup", "login", "verify_email", "reset"
    PURPOSE_CHOICES = [
        (SIGNUP, "Регистрация"),
        (LOGIN, "Вход"),
        (VERIFY_EMAIL, "Подтверждение почты"),
        (RESET, "Сброс пароля"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_codes")
    email = models.EmailField()
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    code_hash = models.CharField(max_length=64)
    created = models.DateTimeField(auto_now_add=True)
    expires = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created"]
        indexes = [models.Index(fields=["user", "purpose", "-created"])]

    def __str__(self):
        return f"{self.user} · {self.purpose} · {self.created:%Y-%m-%d %H:%M}"
