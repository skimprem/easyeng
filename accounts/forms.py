from django import forms
from django.contrib.auth.forms import UserCreationForm

from dictionary.providers.registry import available_providers

from .models import Profile
from django.utils.translation import gettext_lazy as _


def _active_users_with(**lookup):
    """Пользователи, которые реально заняли имя / почту: активные или с подтверждённой почтой.

    Незавершённая регистрация (аккаунт неактивен, почта не подтверждена) не мешает
    зарегистрироваться заново — её перезапишет новая попытка.
    """
    from django.contrib.auth import get_user_model
    from django.db.models import Q

    return get_user_model().objects.filter(**lookup).filter(Q(is_active=True) | Q(profile__email_verified=True))


class SignupForm(UserCreationForm):
    email = forms.EmailField(label="Email", required=True,
                             help_text=_("На эту почту придёт код подтверждения; она же нужна для входа."))

    class Meta(UserCreationForm.Meta):
        fields = ("username", "email")

    def clean_username(self):
        username = self.cleaned_data["username"]
        if _active_users_with(username__iexact=username).exists():
            raise forms.ValidationError(_("Это имя уже занято"))
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if _active_users_with(email__iexact=email).exists():
            raise forms.ValidationError(_("Аккаунт с этой почтой уже есть. Войдите или восстановите пароль."))
        return email

    def validate_unique(self):
        # Уникальность имени проверяем сами (см. clean_username): незавершённую регистрацию можно повторить
        pass


class LoginForm(forms.Form):
    login = forms.CharField(label=_("Email или имя пользователя"), max_length=254,
                            widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}))
    password = forms.CharField(label=_("Пароль"), strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))


class CodeForm(forms.Form):
    code = forms.CharField(
        label=_("Код из письма"), max_length=6, min_length=6,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code",
                                      "pattern": "[0-9]{6}", "autofocus": True}),
    )
    remember = forms.BooleanField(label=_("Доверять этому устройству 30 дней"), required=False, initial=True)

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        if not code.isdigit():
            raise forms.ValidationError(_("Код — это 6 цифр"))
        return code


class EmailForm(forms.Form):
    email = forms.EmailField(label="Email", help_text=_("Пришлём на неё код подтверждения."))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if _active_users_with(email__iexact=email).exclude(pk=getattr(self.user, "pk", None)).exists():
            raise forms.ValidationError(_("Эта почта уже привязана к другому аккаунту"))
        return email


class ResetRequestForm(forms.Form):
    email = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True}))


class ProfileForm(forms.ModelForm):
    providers = forms.MultipleChoiceField(
        label=_("Словари"),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        help_text=_("Опрашиваются сверху вниз — перетащите, чтобы изменить порядок."),
    )

    class Meta:
        model = Profile
        fields = ["source_lang", "target_lang", "providers", "auto_add_pinned", "session_size"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        providers = available_providers()
        # Порядок: сначала включённые в сохранённом порядке, затем остальные
        order = list(self.instance.providers or []) if self.instance and self.instance.pk else []
        providers.sort(key=lambda p: order.index(p.key) if p.key in order else len(order))
        self.fields["providers"].choices = [(p.key, p.name) for p in providers]
        self.provider_info = {p.key: p for p in providers}

    def provider_items(self):
        """Для шаблона: [(key, name, description, online, checked)] в текущем порядке."""
        selected = set(self["providers"].value() or [])
        return [
            (key, name, self.provider_info[key].description, self.provider_info[key].online, key in selected)
            for key, name in self.fields["providers"].choices
        ]

    def clean(self):
        data = super().clean()
        if data.get("source_lang") and data.get("source_lang") == data.get("target_lang"):
            self.add_error("target_lang", _("Языки должны различаться"))
        return data
