"""Проверка упражнений и подготовка их данных для шаблона.

Форматы Activity.data по типам:

gap     {"bank": ["слово", ...]?, "table": true?,
         "items": [{"text": "Where ___ you born?", "answers": ["were"], "hint": "be"?}]}
        Каждое ___ — пропуск; answers выровнены по пропускам.
        Допустимые варианты одного пропуска — через «|»: "don't|do not".
choice  {"items": [{"text": "...", "options": ["a", "b"], "answer": 0}], "inline": true?}
order   {"items": [{"words": ["do", "what"], "answer": "What do you do?|..."}]}
match   {"left_title"?, "right_title"?, "pairs": [["left", "right"], ...]}
words   {"words": [{"en": "kind", "ru": "добрый", "ipa": "kaɪnd", "example": "..."}]}
text    {"body": "Markdown", "glossary": [{"w": "слово", "d": "толкование"}]?, "lines": true?}
dialogue {} — прочитать диалог Activity.dialogue (из lesson.scripts)
watch   {} — посмотреть / послушать запись Activity.media (из lesson.media)
У любого шага может быть media — тогда над заданием показывается плеер с записью.
speak   {"prompts": ["..."], "phrases": ["..."]?, "roles": {"A": "...", "B": "..."}?}
write   {"prompt": "...", "min_words": 50, "checklist": ["..."], "model": "образец"?}
rule    {"body": "Markdown"} — рамка-подсказка, на прогресс не влияет
ref     {"lesson": "grammar-bank", "section": 1, "text": "…", "text_en": "…"} — ссылка на блок
        Grammar / Vocabulary Bank этого юнита, на прогресс не влияет

Ответы ученика приходят словарём {номер_пункта: ответ}; правильные ответы
в шаблон не попадают — их сервер возвращает только после проверки.
"""
import random
import re
import unicodedata

PUNCT_EDGES = " \t\n.,;:!?\"«»“”"
APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'"})
CONTRACTIONS = [
    (re.compile(r"\bcan't\b"), "can not"),
    (re.compile(r"\bcannot\b"), "can not"),
    (re.compile(r"\bwon't\b"), "will not"),
    (re.compile(r"n't\b"), " not"),
    (re.compile(r"'m\b"), " am"),
    (re.compile(r"'re\b"), " are"),
    (re.compile(r"'ve\b"), " have"),
    (re.compile(r"'ll\b"), " will"),
]


def normalize(text):
    """Сравниваем без учёта регистра, лишних пробелов, вида апострофов и точки в конце."""
    text = unicodedata.normalize("NFC", str(text or "")).translate(APOSTROPHES).lower()
    text = re.sub(r"\s+", " ", text).strip(PUNCT_EDGES)
    return re.sub(r"\s+([,.?!])", r"\1", text)


def expand(text):
    """Раскрывает сокращения: «doesn't» и «does not» считаются одинаковыми."""
    for pattern, repl in CONTRACTIONS:
        text = pattern.sub(repl, text)
    return re.sub(r"\s+", " ", text)


def matches(given, accepted):
    """accepted — строка с вариантами через «|»."""
    g = normalize(given)
    if not g:
        return False
    return any(g == normalize(a) or expand(g) == expand(normalize(a)) for a in str(accepted).split("|"))


def first_variant(accepted):
    return str(accepted).split("|")[0]


def _item_answer(answers, i):
    if isinstance(answers, dict):
        return answers.get(str(i), answers.get(i))
    if isinstance(answers, list) and i < len(answers):
        return answers[i]
    return None


def grade(activity, answers):
    """Возвращает {"items": [...], "score", "total", "completed"}.

    items[i] = {"ok": bool | [bool, ...], "correct": правильный ответ для показа}.
    """
    data = activity.data or {}
    kind = activity.type
    items, score, total = [], 0, 0

    if kind == "gap":
        for i, item in enumerate(data.get("items", [])):
            given = _item_answer(answers, i) or []
            if not isinstance(given, list):
                given = [given]
            oks = []
            for j, accepted in enumerate(item.get("answers", [])):
                ok = matches(given[j] if j < len(given) else "", accepted)
                oks.append(ok)
                score += ok
                total += 1
            items.append({"ok": oks, "correct": [first_variant(a) for a in item.get("answers", [])]})
    elif kind == "choice":
        for i, item in enumerate(data.get("items", [])):
            given = _item_answer(answers, i)
            try:
                ok = given is not None and int(given) == int(item["answer"])
            except (TypeError, ValueError):
                ok = False
            score += ok
            total += 1
            items.append({"ok": ok, "correct": item["answer"]})
    elif kind == "order":
        for i, item in enumerate(data.get("items", [])):
            ok = matches(_item_answer(answers, i) or "", item["answer"])
            score += ok
            total += 1
            items.append({"ok": ok, "correct": first_variant(item["answer"])})
    elif kind == "match":
        for i, (_left, right) in enumerate(data.get("pairs", [])):
            ok = normalize(_item_answer(answers, i) or "") == normalize(right)
            score += ok
            total += 1
            items.append({"ok": ok, "correct": right})
    elif kind == "write":
        text = (answers or {}).get("text", "") if isinstance(answers, dict) else ""
        words = len(text.split())
        need = int(data.get("min_words", 0))
        return {"items": [], "score": 0, "total": 0, "completed": words >= need, "words": words, "min_words": need}
    else:  # words, text, dialogue, watch, speak, rule, ref — отмечаются учеником как выполненные
        return {"items": [], "score": 0, "total": 0, "completed": True}

    return {"items": items, "score": score, "total": total, "completed": total > 0 and score == total}


def public_data(activity, seed=None):
    """Данные упражнения для шаблона — без правильных ответов."""
    data = activity.data or {}
    kind = activity.type
    rnd = random.Random(seed if seed is not None else activity.pk)
    if kind == "gap":
        items = []
        for item in data.get("items", []):
            parts = item.get("text", "").split("___")
            items.append({"parts": parts, "blanks": len(parts) - 1, "hint": item.get("hint", "")})
        return {"bank": data.get("bank", []), "items": items, "table": data.get("table", False)}
    if kind == "choice":
        return {
            "inline": data.get("inline", False),
            "items": [{"text": it.get("text", ""), "options": it.get("options", [])}
                      for it in data.get("items", [])],
        }
    if kind == "order":
        out = []
        for it in data.get("items", []):
            words = list(it.get("words", []))
            if data.get("shuffle", False):
                rnd.shuffle(words)
            out.append({"words": words, "hint": it.get("hint", "")})
        return {"items": out}
    if kind == "match":
        pairs = data.get("pairs", [])
        rights = [r for _l, r in pairs]
        rnd.shuffle(rights)
        return {
            "left_title": data.get("left_title", ""),
            "right_title": data.get("right_title", ""),
            "lefts": [l for l, _r in pairs],
            "rights": rights,
        }
    return data
