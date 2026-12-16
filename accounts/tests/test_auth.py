"""Регистрация по email, вход с кодом из письма, доверенные устройства, сброс пароля."""
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from accounts import otp
from accounts.models import EmailCode

User = get_user_model()
PASSWORD = "Very-Secret-42"


def last_code():
    return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)


def make_user(username="anna", email="anna@example.com", verified=True):
    user = User.objects.create_user(username, email=email, password=PASSWORD)
    user.profile.email_verified = verified
    user.profile.save()
    return user


class AuthTestBase(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []

    def login(self, ident="anna", password=PASSWORD, **extra):
        return self.client.post(reverse("login"), {"login": ident, "password": password, **extra})

    def enter_code(self, code, remember=True):
        data = {"code": code}
        if remember:
            data["remember"] = "on"
        return self.client.post(reverse("accounts:code"), data)

    def logged_in(self):
        return "_auth_user_id" in self.client.session


class SignupTests(AuthTestBase):
    def signup(self, **over):
        data = {"username": "newbie", "email": "New@Example.com", "password1": PASSWORD, "password2": PASSWORD, **over}
        return self.client.post(reverse("accounts:signup"), data)

    def test_signup_requires_email_code(self):
        resp = self.signup()
        self.assertRedirects(resp, reverse("accounts:code"))
        user = User.objects.get(username="newbie")
        self.assertFalse(user.is_active)
        self.assertEqual(user.email, "new@example.com")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["new@example.com"])
        self.assertFalse(self.logged_in())

        resp = self.enter_code(last_code())
        self.assertRedirects(resp, reverse("library:list"))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.profile.email_verified)
        self.assertTrue(self.logged_in())
        self.assertIn(f"ee_trusted_{user.pk}", resp.cookies)

    def test_email_required_and_unique(self):
        resp = self.signup(email="")
        self.assertEqual(resp.status_code, 200)
        make_user(email="taken@example.com")
        resp = self.signup(email="TAKEN@example.com")
        self.assertContains(resp, "уже есть")

    def test_unfinished_signup_can_be_repeated(self):
        self.signup()
        self.client.cookies.clear()
        cache.clear()
        EmailCode.objects.update(created="2000-01-01T00:00:00Z")  # не упираемся в паузу между письмами
        resp = self.signup(password1="Other-Secret-43", password2="Other-Secret-43")
        self.assertRedirects(resp, reverse("accounts:code"))
        self.assertEqual(User.objects.filter(username="newbie").count(), 1)

    def test_wrong_code_and_attempt_limit(self):
        self.signup()
        code = last_code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(otp.CODE_ATTEMPTS):
            resp = self.enter_code(wrong)
            self.assertContains(resp, "Неверный или устаревший код")
        # После 5 неверных попыток и правильный код уже не подходит
        resp = self.enter_code(code)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(self.logged_in())


class LoginTests(AuthTestBase):
    def test_login_needs_code_on_new_device(self):
        make_user()
        resp = self.login()
        self.assertRedirects(resp, reverse("accounts:code"))
        self.assertFalse(self.logged_in())
        self.assertEqual(mail.outbox[0].to, ["anna@example.com"])
        resp = self.enter_code(last_code())
        self.assertRedirects(resp, reverse("library:list"))
        self.assertTrue(self.logged_in())

    def test_login_by_email_and_next(self):
        make_user()
        self.login("ANNA@example.com", next="/vocab/")
        resp = self.enter_code(last_code())
        self.assertRedirects(resp, "/vocab/", fetch_redirect_response=False)

    def test_unsafe_next_ignored(self):
        make_user()
        self.login(next="https://evil.example/")
        resp = self.enter_code(last_code())
        self.assertRedirects(resp, reverse("library:list"))

    def test_trusted_device_skips_code(self):
        make_user()
        self.login()
        self.enter_code(last_code(), remember=True)
        self.client.post(reverse("logout"))
        mail.outbox = []
        resp = self.login()
        self.assertRedirects(resp, reverse("library:list"))
        self.assertTrue(self.logged_in())
        self.assertEqual(mail.outbox, [])

    def test_not_remembered_device_asks_again(self):
        make_user()
        self.login()
        self.enter_code(last_code(), remember=False)
        self.client.post(reverse("logout"))
        resp = self.login()
        self.assertRedirects(resp, reverse("accounts:code"))

    def test_wrong_password_and_lockout(self):
        make_user()
        for _ in range(otp.LOGIN_FAILS):
            resp = self.login(password="wrong")
            self.assertContains(resp, "Неверный логин или пароль")
        resp = self.login()  # даже верный пароль — после блокировки
        self.assertContains(resp, "Слишком много неудачных попыток")
        self.assertEqual(mail.outbox, [])

    def test_legacy_account_confirms_email(self):
        user = make_user(email="", verified=False)
        resp = self.login()
        self.assertRedirects(resp, reverse("accounts:add_email"))
        resp = self.client.post(reverse("accounts:add_email"), {"email": "anna@example.com"})
        self.assertRedirects(resp, reverse("accounts:code"))
        self.enter_code(last_code())
        user.refresh_from_db()
        self.assertEqual(user.email, "anna@example.com")
        self.assertTrue(user.profile.email_verified)
        self.assertTrue(self.logged_in())

    def test_unverified_signup_gets_code_again_on_login(self):
        user = make_user(verified=False)
        user.is_active = False
        user.save()
        resp = self.login()
        self.assertRedirects(resp, reverse("accounts:code"))
        self.assertEqual(EmailCode.objects.get(user=user).purpose, EmailCode.SIGNUP)

    def test_resend_is_rate_limited(self):
        make_user()
        self.login()
        self.client.post(reverse("accounts:resend"))
        self.assertEqual(len(mail.outbox), 1)
        EmailCode.objects.update(created="2000-01-01T00:00:00Z")
        self.client.post(reverse("accounts:resend"))
        self.assertEqual(len(mail.outbox), 2)

    def test_code_page_without_flow_redirects(self):
        self.assertRedirects(self.client.get(reverse("accounts:code")), reverse("login"))

    def test_admin_login_goes_through_code(self):
        resp = self.client.get("/admin/login/?next=/admin/")
        self.assertRedirects(resp, reverse("login") + "?next=/admin/", fetch_redirect_response=False)

    def test_session_is_long_and_sliding(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 90 * 24 * 3600)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)


class PasswordTests(AuthTestBase):
    def test_reset_with_code(self):
        user = make_user()
        resp = self.client.post(reverse("accounts:reset"), {"email": "anna@example.com"})
        self.assertRedirects(resp, reverse("accounts:reset_confirm"))
        resp = self.client.post(reverse("accounts:reset_confirm"), {
            "code": last_code(), "remember": "on", "new_password1": "Brand-New-77", "new_password2": "Brand-New-77",
        })
        self.assertRedirects(resp, reverse("library:list"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("Brand-New-77"))

    def test_reset_does_not_reveal_accounts(self):
        resp = self.client.post(reverse("accounts:reset"), {"email": "nobody@example.com"})
        self.assertRedirects(resp, reverse("accounts:reset_confirm"))
        self.assertEqual(mail.outbox, [])
        resp = self.client.post(reverse("accounts:reset_confirm"), {
            "code": "123456", "new_password1": "Brand-New-77", "new_password2": "Brand-New-77",
        })
        self.assertContains(resp, "Неверный или устаревший код")

    def test_password_change_revokes_trusted_devices(self):
        user = make_user()
        self.login()
        self.enter_code(last_code())
        old_cookie = self.client.cookies[f"ee_trusted_{user.pk}"].value
        resp = self.client.post(reverse("accounts:password_change"), {
            "old_password": PASSWORD, "new_password1": "Brand-New-77", "new_password2": "Brand-New-77",
        })
        self.assertRedirects(resp, reverse("accounts:settings"))
        user.refresh_from_db()
        # Старая метка (например, на другом устройстве) больше не действует
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        request.COOKIES[f"ee_trusted_{user.pk}"] = old_cookie
        self.assertFalse(otp.is_trusted_device(request, user))
