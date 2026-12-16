"""Одноразовые коды на почту, доверенные устройства и защита от перебора паролей.

Схема входа:
1. пароль (или имя пользователя / email + пароль);
2. если это устройство не доверенное — код из письма (6 цифр, 10 минут, 5 попыток);
3. после кода браузер получает подписанную метку «доверенное устройство» на 30 дней.

Сессия живёт 90 дней и продлевается при каждом запросе (SESSION_SAVE_EVERY_REQUEST),
поэтому вход нужен редко. Смена пароля сбрасывает и сессии, и доверенные устройства.
"""
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext as _

from .models import EmailCode

CODE_TTL = timedelta(minutes=10)
CODE_ATTEMPTS = 5
RESEND_AFTER = timedelta(seconds=60)
TRUSTED_DAYS = 30
TRUSTED_SALT = "accounts.trusted-device"
LOGIN_FAILS = 10  # неудачных паролей подряд
LOGIN_LOCK = 15 * 60  # блокировка, секунд


class TooSoon(Exception):
    """Код уже отправлен меньше минуты назад."""

    def __init__(self, wait):
        super().__init__(wait)
        self.wait = wait


def _hash(code_id_seed, code):
    return salted_hmac("accounts.email-code", f"{code_id_seed}:{code}").hexdigest()


def issue_code(user, email, purpose):
    """Создаёт и отправляет новый код. Прежние неиспользованные коды того же назначения гаснут."""
    now = timezone.now()
    last = EmailCode.objects.filter(user=user, purpose=purpose).first()
    if last and now - last.created < RESEND_AFTER:
        raise TooSoon(int((RESEND_AFTER - (now - last.created)).total_seconds()) + 1)
    EmailCode.objects.filter(user=user, purpose=purpose, used=False).update(used=True)
    code = f"{secrets.randbelow(10 ** 6):06d}"
    seed = secrets.token_hex(8)
    EmailCode.objects.create(
        user=user, email=email, purpose=purpose,
        code_hash=f"{seed}${_hash(seed, code)}", expires=now + CODE_TTL,
    )
    _send(email, code, purpose)
    return code


def check_code(user, purpose, code):
    """True, если код верный. Каждая попытка считается; после 5 неверных код сгорает."""
    entry = EmailCode.objects.filter(user=user, purpose=purpose, used=False, expires__gt=timezone.now()).first()
    if entry is None or entry.attempts >= CODE_ATTEMPTS:
        return False
    entry.attempts += 1
    seed, digest = entry.code_hash.split("$", 1)
    ok = hmac.compare_digest(digest, _hash(seed, str(code).strip()))
    if ok:
        entry.used = True
    entry.save(update_fields=["attempts", "used"])
    return ok


def code_email(user, purpose):
    entry = EmailCode.objects.filter(user=user, purpose=purpose, used=False).first()
    return entry.email if entry else user.email


SUBJECTS = {
    EmailCode.SIGNUP: lambda: _("EasyEng: код подтверждения регистрации"),
    EmailCode.LOGIN: lambda: _("EasyEng: код для входа"),
    EmailCode.VERIFY_EMAIL: lambda: _("EasyEng: подтверждение почты"),
    EmailCode.RESET: lambda: _("EasyEng: сброс пароля"),
}


def _send(email, code, purpose):
    body = _(
        "Ваш код: %(code)s\n\n"
        "Код действует 10 минут. Если вы не запрашивали его, просто проигнорируйте это письмо — "
        "без кода в аккаунт не войти."
    ) % {"code": code}
    send_mail(SUBJECTS[purpose](), body, settings.DEFAULT_FROM_EMAIL, [email])


# ---------------------------------------------------------------- доверенное устройство

def _cookie_name(user):
    return f"ee_trusted_{user.pk}"


def _device_token(user):
    # Привязка к хэшу пароля: смена пароля гасит все доверенные устройства
    return salted_hmac(TRUSTED_SALT, user.password).hexdigest()[:24]


def is_trusted_device(request, user):
    value = request.COOKIES.get(_cookie_name(user))
    if not value:
        return False
    try:
        data = signing.loads(value, salt=TRUSTED_SALT, max_age=TRUSTED_DAYS * 24 * 3600)
    except signing.BadSignature:
        return False
    return data.get("u") == user.pk and hmac.compare_digest(str(data.get("t", "")), _device_token(user))


def remember_device(response, user):
    value = signing.dumps({"u": user.pk, "t": _device_token(user)}, salt=TRUSTED_SALT)
    response.set_cookie(
        _cookie_name(user), value, max_age=TRUSTED_DAYS * 24 * 3600,
        httponly=True, samesite="Lax", secure=settings.SESSION_COOKIE_SECURE,
    )


# ---------------------------------------------------------------- защита от перебора паролей

def _fail_key(identifier):
    return f"login-fails:{identifier.strip().lower()}"


def login_locked(identifier):
    return cache.get(_fail_key(identifier), 0) >= LOGIN_FAILS


def register_failure(identifier):
    key = _fail_key(identifier)
    cache.set(key, cache.get(key, 0) + 1, LOGIN_LOCK)


def reset_failures(identifier):
    cache.delete(_fail_key(identifier))
