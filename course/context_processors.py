from .i18n import NAV, session_lang


def site_lang(request):
    """Язык меню сайта — тот же, что выбран кнопкой RU / EN в курсе."""
    lang = session_lang(request)
    return {"site_lang": lang, "nav": NAV[lang]}
