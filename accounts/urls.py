from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("code/", views.code_view, name="code"),
    path("code/resend/", views.resend_code, name="resend"),
    path("email/", views.add_email, name="add_email"),
    path("reset/", views.reset_request, name="reset"),
    path("reset/confirm/", views.reset_confirm, name="reset_confirm"),
    path("password/", views.password_change, name="password_change"),
    path("settings/", views.settings_view, name="settings"),
]
