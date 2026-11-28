"""Язык интерфейса курса: русский (по умолчанию) или английский — для полного погружения.

Контент: у любого поля может быть английская пара с суффиксом _en (instructions_en, body_en,
goals_en, checklist_en…). В английском режиме берётся она, а если её нет — исходное поле.
Интерфейс: надписи кнопок и подсказок — в словаре UI ниже (и для JS — через json_script).
"""
LANGS = ("ru", "en")
SESSION_KEY = "course_lang"

UI = {
    "ru": {
        "course": "Курс",
        "course_title": "Курс английского",
        "not_loaded": "Курс ещё не загружен",
        "not_loaded_hint": "Администратор загружает уровень командой:",
        "done_pct": "выполнено",
        "hw_short": "ДЗ",
        "lesson_part": "Урок",
        "homework": "Домашнее задание",
        "goals": "После урока вы сможете:",
        "no_homework": "Домашнего задания к этому уроку пока нет.",
        "no_steps": "Заданий пока нет.",
        "to_homework": "Домашнее задание →",
        "check": "Проверить",
        "show_answers": "Показать ответы",
        "retry": "Заново",
        "save": "Сохранить",
        "mark_done": "Готово",
        "marked_done": "✓ Готово",
        "to_vocab": "☆ В словарик",
        "in_vocab": "в словарике: {n} из {total}",
        "record": "● Записать себя",
        "record_again": "● Записать ещё раз",
        "stop": "■ Остановить",
        "record_note": "Запись остаётся только в вашем браузере.",
        "no_recorder": "Запись не поддерживается браузером",
        "no_mic": "Нет доступа к микрофону.",
        "write_placeholder": "Пишите по-английски…",
        "words": "слов",
        "model_answer": "Образец",
        "glossary": "Glossary",
        "lookup_hint": "Двойной клик по слову (на телефоне — долгое нажатие) — перевод.",
        "show_text": "Показать текст",
        "hide_text": "Скрыть текст",
        "media_again_video": "▶ Видео — выше, в этом же разделе: запустите его ещё раз.",
        "media_again_audio": "▶ Запись — выше, в этом же разделе: запустите её ещё раз.",
        "your_answer": "Ваш ответ",
        "gap": "пропуск",
        "all_correct": "Отлично, всё верно!",
        "score": "Верно {score} из {total}",
        "saved": "Сохранено ✓",
        "saved_short": "Сохранено. Нужно не меньше {min} слов — сейчас {words}.",
        "done_mark": "✓ выполнено",
        "offline": "Не удалось проверить — нет связи с сервером.",
        "added_words": "добавлено {added}; всего в словарике {total}",
        "all_in_vocab": "все слова уже в словарике",
        "add_failed": "Не удалось добавить.",
        "not_found": "перевод не найден",
        "vocab_add": "☆ в словарик",
        "vocab_in": "✓ в словарике",
        "no_dict": "Нет связи со словарём.",
        "lang_switch": "English",
        "lang_switch_title": "Все задания и подсказки — на английском",
    },
    "en": {
        "course": "Course",
        "course_title": "English course",
        "not_loaded": "The course has not been loaded yet",
        "not_loaded_hint": "An administrator loads a level with:",
        "done_pct": "done",
        "hw_short": "HW",
        "lesson_part": "Lesson",
        "homework": "Homework",
        "goals": "In this lesson you will:",
        "no_homework": "There is no homework for this lesson yet.",
        "no_steps": "No activities yet.",
        "to_homework": "Homework →",
        "check": "Check",
        "show_answers": "Show answers",
        "retry": "Try again",
        "save": "Save",
        "mark_done": "Done",
        "marked_done": "✓ Done",
        "to_vocab": "☆ Add to my words",
        "in_vocab": "in my words: {n} of {total}",
        "record": "● Record yourself",
        "record_again": "● Record again",
        "stop": "■ Stop",
        "record_note": "The recording stays in your browser only.",
        "no_recorder": "Your browser can't record audio",
        "no_mic": "No access to the microphone.",
        "write_placeholder": "Write in English…",
        "words": "words",
        "model_answer": "Model answer",
        "glossary": "Glossary",
        "lookup_hint": "Double-click a word (long press on a phone) to see a translation.",
        "show_text": "Show transcript",
        "hide_text": "Hide transcript",
        "media_again_video": "▶ The video is above, in this section: play it again.",
        "media_again_audio": "▶ The recording is above, in this section: play it again.",
        "your_answer": "Your answer",
        "gap": "gap",
        "all_correct": "Well done — all correct!",
        "score": "{score} of {total} correct",
        "saved": "Saved ✓",
        "saved_short": "Saved. You need at least {min} words — you have {words}.",
        "done_mark": "✓ done",
        "offline": "Couldn't check — no connection to the server.",
        "added_words": "added {added}; {total} in your word list",
        "all_in_vocab": "all the words are already in your word list",
        "add_failed": "Couldn't add the words.",
        "not_found": "no translation found",
        "vocab_add": "☆ add to my words",
        "vocab_in": "✓ in my words",
        "no_dict": "No connection to the dictionary.",
        "lang_switch": "Русский",
        "lang_switch_title": "Задания и подсказки — на русском",
    },
}

# Верхнее меню сайта — переключается той же кнопкой RU / EN
NAV = {
    "ru": {
        "course": "Курс", "library": "Библиотека", "add": "Добавить", "upload": "Загрузить файл",
        "gutenberg": "Из Project Gutenberg", "create": "Написать / вставить текст", "vocab": "Словарик",
        "due": "Пора повторить", "inbox": "Входящие", "dictionaries": "Словари", "settings": "Настройки",
        "theme": "Тема оформления", "admin": "Администрирование", "logout": "Выйти",
    },
    "en": {
        "course": "Course", "library": "Library", "add": "Add", "upload": "Upload a file",
        "gutenberg": "From Project Gutenberg", "create": "Write / paste a text", "vocab": "My words",
        "due": "Time to review", "inbox": "Inbox", "dictionaries": "Dictionaries", "settings": "Settings",
        "theme": "Theme", "admin": "Administration", "logout": "Log out",
    },
}


def session_lang(request):
    lang = getattr(request, "session", {}).get(SESSION_KEY) if hasattr(request, "session") else None
    return lang if lang in LANGS else "ru"


PARTS = {
    "ru": {"class": "Урок", "homework": "Домашнее задание"},
    "en": {"class": "Lesson", "homework": "Homework"},
}


def get_lang(request):
    """?lang=en|ru переключает язык и запоминает выбор в сессии."""
    lang = request.GET.get("lang")
    if lang in LANGS:
        request.session[SESSION_KEY] = lang
        return lang
    lang = request.session.get(SESSION_KEY)
    return lang if lang in LANGS else "ru"


def localize(value, lang):
    """Рекурсивно подставляет поля *_en в английском режиме и убирает их из результата."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key.endswith("_en"):
                continue
            en = value.get(f"{key}_en")
            out[key] = localize(en if lang == "en" and en not in (None, "", []) else item, lang)
        return out
    if isinstance(value, list):
        return [localize(item, lang) for item in value]
    return value


def pick(ru, en, lang):
    return en if lang == "en" and en else ru
