import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from library.markdown import render_markdown
from vocab.models import Card

from .grading import grade, public_data
from .i18n import PARTS, UI, get_lang, localize, pick
from .models import Activity, Lesson, Level, Result, Section, Unit


def _ctx(request, **extra):
    """Общий контекст страниц курса: язык, надписи интерфейса, ссылка на переключение."""
    lang = get_lang(request)
    return {"lang": lang, "ui": UI[lang], **extra}


def _results(user, activities):
    return {r.activity_id: r for r in Result.objects.filter(user=user, activity__in=activities)}


def _progress(activities, results):
    """Средний процент выполнения по шагам (0..100); рамки-подсказки не считаются."""
    activities = [a for a in activities if a.counts_for_progress]
    if not activities:
        return 0
    return round(sum(results[a.pk].percent if a.pk in results else 0 for a in activities) / len(activities))


def _lesson_cards(user, lessons, lang="ru"):
    lessons = list(lessons)
    activities = list(Activity.objects.filter(lesson__in=lessons).select_related("section"))
    results = _results(user, activities)
    cards = []
    for lesson in lessons:
        own = [a for a in activities if a.lesson_id == lesson.pk]
        goals = pick(lesson.goals, lesson.goals_en, lang)
        cards.append({
            "lesson": lesson,
            "is_bank": lesson.kind in Lesson.BANKS,
            "summary": goals[0] if goals else "",
            "class_progress": _progress([a for a in own if a.part == Section.CLASS], results),
            "homework_progress": _progress([a for a in own if a.part == Section.HOMEWORK], results),
        })
    return cards, _progress(activities, results)


@login_required
def home(request):
    ctx = _ctx(request)
    levels = []
    for level in Level.objects.prefetch_related("units"):
        units = []
        for unit in level.units.all():
            cards, progress = _lesson_cards(request.user, unit.lessons.all(), ctx["lang"])
            units.append({"unit": unit, "progress": progress,
                          "lessons": [c for c in cards if not c["is_bank"]],
                          "banks": [c for c in cards if c["is_bank"]],
                          "description": pick(unit.description, unit.description_en, ctx["lang"])})
        levels.append({"level": level, "units": units,
                       "description": pick(level.description, level.description_en, ctx["lang"])})
    return render(request, "course/home.html", {**ctx, "levels": levels})


def _unit(level_slug, number):
    return get_object_or_404(Unit.objects.select_related("level"), level__slug=level_slug, number=number)


@login_required
def unit_detail(request, level, unit):
    unit = _unit(level, unit)
    ctx = _ctx(request)
    cards, progress = _lesson_cards(request.user, unit.lessons.all(), ctx["lang"])
    return render(request, "course/unit.html", {
        **ctx, "unit": unit, "level": unit.level, "progress": progress,
        "lessons": [c for c in cards if not c["is_bank"]],
        "banks": [c for c in cards if c["is_bank"]],
        "reference_title": UI[ctx["lang"]]["unit_reference"].format(n=unit.number),
        "parts": PARTS[ctx["lang"]], "description": pick(unit.description, unit.description_en, ctx["lang"]),
    })


def _render_step(a, result, user, scripts, media, lang):
    # Язык: подставляем английские пары полей (в памяти, без сохранения)
    a.data = localize(a.data, lang)
    a.instructions = pick(a.instructions, a.instructions_en, lang)
    a.title = pick(a.title, a.title_en, lang)
    if a.type in ("rule", "text"):
        data = {**a.data, "html": render_markdown(a.data.get("body", ""))}
    else:
        data = public_data(a)
    return {
        "a": a,
        "data": data,
        "result": result,
        "saved": result.answers if result else {},  # в шаблоне — через json_script
        "in_vocab": (n := _in_vocab_count(user, a) if a.type == "words" else 0),
        "in_vocab_text": UI[lang]["in_vocab"].format(n=n, total=len(a.data.get("words", []))) if n else "",
        "dialogue": localize(scripts.get(a.dialogue), lang) if a.dialogue else None,
        "media": localize(media.get(a.media), lang) if a.media else None,
    }


@login_required
def lesson_detail(request, level, unit, lesson):
    unit = _unit(level, unit)
    lesson = get_object_or_404(Lesson, unit=unit, slug=lesson)
    ctx = _ctx(request)
    lang = ctx["lang"]
    part = request.GET.get("part", Section.CLASS)
    if part not in dict(Section.PART_CHOICES):
        part = Section.CLASS

    all_activities = list(lesson.activities.select_related("section"))
    results = _results(request.user, all_activities)
    sections = []
    shown_media = set()  # запись показывается плеером один раз — дальше шаги ссылаются на неё
    backlinks = _bank_backlinks(lesson) if lesson.kind in Lesson.BANKS else {}
    for section in lesson.sections.filter(part=part):
        steps = []
        for a in (x for x in all_activities if x.section_id == section.pk):
            step = _render_step(a, results.get(a.pk), request.user, lesson.scripts, lesson.media, lang)
            if a.media:
                step["media_repeat"] = a.media in shown_media
                shown_media.add(a.media)
            steps.append(step)
        section.image_alt = pick(section.image_alt, section.image_alt_en, lang)
        sections.append({"s": section, "steps": steps, "back": backlinks.get(section.number, [])})

    siblings = list(unit.lessons.all())
    idx = next(i for i, l in enumerate(siblings) if l.pk == lesson.pk)
    return render(request, "course/lesson.html", {
        **ctx,
        "goals": pick(lesson.goals, lesson.goals_en, lang),
        "level": unit.level,
        "unit": unit,
        "lesson": lesson,
        "part": part,
        "parts": list(PARTS[lang].items()),
        "has_homework": lesson.sections.filter(part=Section.HOMEWORK).exists(),
        "sections": sections,
        "prev": siblings[idx - 1] if idx > 0 else None,
        "next": siblings[idx + 1] if idx + 1 < len(siblings) else None,
        "class_progress": _progress([a for a in all_activities if a.part == Section.CLASS], results),
        "homework_progress": _progress([a for a in all_activities if a.part == Section.HOMEWORK], results),
    })


def _bank_backlinks(bank):
    """Номер раздела банка → шаги-ссылки уроков, которые ведут на этот раздел (куда возвращаться)."""
    refs = (Activity.objects.filter(lesson__unit=bank.unit, type="ref")
            .select_related("lesson", "section").order_by("lesson__order", "order"))
    back = {}
    for ref in refs:
        if ref.data.get("lesson") == bank.slug:
            back.setdefault(ref.data.get("section"), []).append(ref)
    return back


def _in_vocab_count(user, activity):
    words = [w["en"].lower() for w in activity.data.get("words", [])]
    return Card.objects.filter(user=user, src_lang="en", key__in=words).count()


@login_required
@require_POST
def activity_check(request, pk):
    activity = get_object_or_404(Activity, pk=pk)
    if len(request.body) > 100_000:
        return JsonResponse({"error": "too large"}, status=400)
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "bad json"}, status=400)
    answers = payload.get("answers", {}) if isinstance(payload, dict) else None
    if not isinstance(answers, (dict, list)):
        return JsonResponse({"error": "bad answers"}, status=400)

    graded = grade(activity, answers)
    result, _ = Result.objects.get_or_create(user=request.user, activity=activity)
    result.answers = answers
    result.attempts += 1
    same_total = result.total == graded["total"]
    result.score = graded["score"]
    result.total = graded["total"]
    result.best_score = max(result.best_score, graded["score"]) if same_total else graded["score"]
    result.completed = result.completed or graded["completed"]
    result.save()
    return JsonResponse({**graded, "best_score": result.best_score, "attempts": result.attempts, "percent": result.percent})


@login_required
@require_POST
def add_words(request, pk):
    """Слова из шага типа words — в личный словарик (коробки Лейтнера)."""
    activity = get_object_or_404(Activity, pk=pk, type="words")
    added = 0
    for w in activity.data.get("words", []):
        word = w.get("en", "").strip()
        if not word or Card.objects.filter(user=request.user, src_lang="en", tgt_lang="ru", key=word.lower()).exists():
            continue
        Card.objects.create(
            user=request.user, word=word, translation=w.get("ru", "")[:500],
            context=w.get("example", ""), src_lang="en", tgt_lang="ru",
        )
        added += 1
    return JsonResponse({"added": added, "total": _in_vocab_count(request.user, activity)})

