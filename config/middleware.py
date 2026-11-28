from django.conf import settings
from django.utils import translation


class SiteLanguageMiddleware:
    """Язык интерфейса — из cookie (кнопка RU / EN в шапке), по умолчанию русский.

    В отличие от LocaleMiddleware, не смотрит на язык браузера: сайт по умолчанию
    русскоязычный, а английский включается только явным выбором.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.codes = {code for code, _name in settings.LANGUAGES}

    def __call__(self, request):
        lang = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
        if lang not in self.codes:
            lang = settings.LANGUAGE_CODE
        translation.activate(lang)
        request.LANGUAGE_CODE = lang
        response = self.get_response(request)
        response.headers.setdefault("Content-Language", lang)
        return response
