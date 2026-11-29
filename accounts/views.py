from django.contrib import messages
from django.contrib.auth import get_user_model, login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.core.mail import BadHeaderError
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from . import otp
from .forms import CodeForm, EmailForm, LoginForm, ProfileForm, ResetRequestForm, SignupForm
from .models import EmailCode

User = get_user_model()
FLOW = "auth_flow"  # {"uid": id, "purpose": signup|login|verify_email|reset, "next": url}


# ---------------------------------------------------------------- общие шаги

def _safe_next(request, url):
    if url and url_has_allowed_host_and_scheme(url, {request.get_host()}, require_https=request.is_secure()):
        return url
    return reverse("library:list")


def _start_flow(request, user, purpose, email, next_url=""):
    """Отправляет код и ведёт на страницу ввода кода."""
    request.session[FLOW] = {"uid": user.pk, "purpose": purpose, "next": next_url}
    try:
        otp.issue_code(user, email, purpose)
    except otp.TooSoon as e:
        messages.info(request, _("Код уже отправлен. Новый можно запросить через %(s)s с.") % {"s": e.wait})
    except (OSError, BadHeaderError):
        messages.error(request, _("Не удалось отправить письмо. Попробуйте позже."))
        return redirect("login")
    return redirect("accounts:code")


def _flow(request):
    data = request.session.get(FLOW) or {}
    user = User.objects.filter(pk=data.get("uid")).first() if data else None
    return data, user


def _finish_login(request, user, next_url, remember):
    request.session.pop(FLOW, None)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    response = redirect(_safe_next(request, next_url))
    if remember:
        otp.remember_device(response, user)
    return response


# ---------------------------------------------------------------- регистрация

@sensitive_post_parameters("password1", "password2")
def signup(request):
    if request.user.is_authenticated:
        return redirect("library:list")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        # Незавершённая регистрация с тем же именем или почтой — заменяем новой
        User.objects.filter(
            Q(username__iexact=form.cleaned_data["username"]) | Q(email__iexact=form.cleaned_data["email"]),
            is_active=False, profile__email_verified=False,
        ).delete()
        user = form.save(commit=False)
        user.email = form.cleaned_data["email"]
        user.is_active = False  # включится после кода из письма
        user.save()
        return _start_flow(request, user, EmailCode.SIGNUP, user.email)
    return render(request, "registration/signup.html", {"form": form})


# ---------------------------------------------------------------- вход

@sensitive_post_parameters("password")
def login_view(request):
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if request.user.is_authenticated:
        return redirect(_safe_next(request, next_url))
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ident = form.cleaned_data["login"].strip()
        if otp.login_locked(ident):
            form.add_error(None, _("Слишком много неудачных попыток. Подождите 15 минут или восстановите пароль."))
        else:
            user = User.objects.filter(Q(username__iexact=ident) | Q(email__iexact=ident)).order_by("-is_active").first()
            if user is None or not user.check_password(form.cleaned_data["password"]):
                otp.register_failure(ident)
                form.add_error(None, _("Неверный логин или пароль."))
            else:
                otp.reset_failures(ident)
                verified = user.profile.email_verified
                if not user.is_active and not verified:
                    # Регистрация не завершена — отправляем код ещё раз
                    return _start_flow(request, user, EmailCode.SIGNUP, user.email, next_url)
                if not user.is_active:
                    form.add_error(None, _("Аккаунт отключён."))
                elif not verified:
                    # Старый аккаунт без подтверждённой почты: сначала указать и подтвердить её
                    request.session[FLOW] = {"uid": user.pk, "purpose": EmailCode.VERIFY_EMAIL, "next": next_url}
                    return redirect("accounts:add_email")
                elif otp.is_trusted_device(request, user):
                    return _finish_login(request, user, next_url, remember=False)
                else:
                    return _start_flow(request, user, EmailCode.LOGIN, user.email, next_url)
    return render(request, "registration/login.html", {"form": form, "next": next_url})


def add_email(request):
    """Старый аккаунт без подтверждённой почты: указать email и подтвердить кодом."""
    data, user = _flow(request)
    if user is None or data.get("purpose") != EmailCode.VERIFY_EMAIL:
        return redirect("login")
    form = EmailForm(request.POST or None, user=user, initial={"email": user.email})
    if request.method == "POST" and form.is_valid():
        return _start_flow(request, user, EmailCode.VERIFY_EMAIL, form.cleaned_data["email"], data.get("next", ""))
    return render(request, "registration/add_email.html", {"form": form, "user_obj": user})


def code_view(request):
    """Ввод кода из письма — общий шаг регистрации, входа и подтверждения почты."""
    data, user = _flow(request)
    purpose = data.get("purpose")
    if user is None or purpose not in (EmailCode.SIGNUP, EmailCode.LOGIN, EmailCode.VERIFY_EMAIL):
        return redirect("login")
    email = otp.code_email(user, purpose)
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if otp.check_code(user, purpose, form.cleaned_data["code"]):
            if purpose in (EmailCode.SIGNUP, EmailCode.VERIFY_EMAIL):
                user.email = email
                user.is_active = True
                user.save(update_fields=["email", "is_active"])
                user.profile.email_verified = True
                user.profile.save(update_fields=["email_verified"])
                if purpose == EmailCode.SIGNUP:
                    messages.success(request, _("Добро пожаловать! Добавьте первый текст для чтения."))
            return _finish_login(request, user, data.get("next", ""), form.cleaned_data["remember"])
        form.add_error("code", _("Неверный или устаревший код. Проверьте письмо или запросите новый код."))
    return render(request, "registration/code.html", {"form": form, "email": email, "purpose": purpose})


@require_POST
def resend_code(request):
    data, user = _flow(request)
    if user is None:
        return redirect("login")
    try:
        otp.issue_code(user, otp.code_email(user, data["purpose"]), data["purpose"])
        messages.success(request, _("Новый код отправлен."))
    except otp.TooSoon as e:
        messages.info(request, _("Код уже отправлен. Новый можно запросить через %(s)s с.") % {"s": e.wait})
    except (OSError, BadHeaderError):
        messages.error(request, _("Не удалось отправить письмо. Попробуйте позже."))
    return redirect("accounts:code")


# ---------------------------------------------------------------- сброс пароля

def reset_request(request):
    form = ResetRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].strip()
        user = User.objects.filter(email__iexact=email, is_active=True, profile__email_verified=True).first()
        if user is not None:
            request.session[FLOW] = {"uid": user.pk, "purpose": EmailCode.RESET, "next": ""}
            try:
                otp.issue_code(user, user.email, EmailCode.RESET)
            except otp.TooSoon:
                pass
            except (OSError, BadHeaderError):
                messages.error(request, _("Не удалось отправить письмо. Попробуйте позже."))
                return redirect("accounts:reset")
        else:
            # Не раскрываем, есть ли такой аккаунт: шаг выглядит одинаково
            request.session[FLOW] = {"uid": None, "purpose": EmailCode.RESET, "next": ""}
        request.session["reset_email"] = email
        return redirect("accounts:reset_confirm")
    return render(request, "registration/reset.html", {"form": form})


@sensitive_post_parameters("new_password1", "new_password2")
def reset_confirm(request):
    data, user = _flow(request)
    if data.get("purpose") != EmailCode.RESET:
        return redirect("accounts:reset")
    code_form = CodeForm(request.POST or None)
    pass_form = SetPasswordForm(user or User(), request.POST or None)
    if request.method == "POST" and code_form.is_valid() and pass_form.is_valid():
        if user is not None and otp.check_code(user, EmailCode.RESET, code_form.cleaned_data["code"]):
            pass_form.save()  # новый пароль: старые сессии и доверенные устройства гаснут
            messages.success(request, _("Пароль изменён."))
            return _finish_login(request, user, "", code_form.cleaned_data["remember"])
        code_form.add_error("code", _("Неверный или устаревший код. Проверьте письмо или запросите новый код."))
    return render(request, "registration/reset_confirm.html", {
        "code_form": code_form, "pass_form": pass_form, "email": request.session.get("reset_email", ""),
    })


# ---------------------------------------------------------------- настройки

@login_required
def settings_view(request):
    form = ProfileForm(request.POST or None, instance=request.user.profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Настройки сохранены"))
        return redirect("accounts:settings")
    return render(request, "accounts/settings.html", {"form": form})


@login_required
@sensitive_post_parameters("old_password", "new_password1", "new_password2")
def password_change(request):
    from django.contrib.auth.forms import PasswordChangeForm

    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)  # эта сессия остаётся, остальные — гаснут
        messages.success(request, _("Пароль изменён. На других устройствах нужно войти заново."))
        response = redirect("accounts:settings")
        otp.remember_device(response, user)  # метка этого устройства — под новый пароль
        return response
    return render(request, "registration/password_change.html", {"form": form})
