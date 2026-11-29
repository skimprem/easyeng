from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

from accounts import views as account_views
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="library:list", permanent=False)),
    # Вход в админку — через общую форму с кодом из письма (иначе второй фактор можно обойти)
    path("admin/login/", RedirectView.as_view(pattern_name="login", query_string=True)),
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),  # set_language — кнопка RU / EN
    path("jsi18n/", JavaScriptCatalog.as_view(), name="javascript-catalog"),
    path("accounts/login/", account_views.login_view, name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/", include("accounts.urls")),
    path("texts/", include("library.urls")),
    path("dictionaries/", include("dictionary.urls")),
    path("vocab/", include("vocab.urls")),
    path("course/", include("course.urls")),
]
