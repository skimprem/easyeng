"""Загрузка курса из content/<уровень>/course.yaml.

Импорт идемпотентен: уроки, разделы и шаги обновляются по ключам, прогресс учеников
сохраняется, пока не меняется ключ шага (key).
"""
import string
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from django.contrib.staticfiles import finders
from django.db import transaction

from .models import Activity, Lesson, Level, Section, Unit


class ImproperManifest(Exception):
    pass


@dataclass
class Report:
    lessons: int = 0
    sections: int = 0
    activities: int = 0
    warnings: list = field(default_factory=list)


def load_manifest(path):
    """course.yaml; урок можно вынести в отдельный файл: - include: lessons/1a.yaml"""
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        manifest = yaml.safe_load(f)
    if not isinstance(manifest, dict) or "level" not in manifest:
        raise ImproperManifest(f"{path}: нет раздела level")
    for unit in manifest.get("units", []):
        lessons = []
        for ls in unit.get("lessons", []):
            if "include" in ls:
                with open(path.parent / ls["include"], encoding="utf-8") as f:
                    ls = yaml.safe_load(f)
            lessons.append(ls)
        unit["lessons"] = lessons
    return manifest


MEDIA_KINDS = {"video", "audio"}


def _check_media(code, media):
    for key, m in media.items():
        where = f"{code}: запись {key}"
        if m.get("kind") not in MEDIA_KINDS:
            raise ImproperManifest(f"{where}: kind должен быть video или audio")
        if not str(m.get("url", "")).startswith("https://"):
            raise ImproperManifest(f"{where}: нужен url (https)")
        for field in ("source", "source_url", "license"):
            if not m.get(field):
                raise ImproperManifest(f"{where}: укажите {field} — источник и лицензию записи")


def _check_activity(where, spec, scripts, media):
    for key in ("key", "type"):
        if not spec.get(key):
            raise ImproperManifest(f"{where}: у шага нет поля {key}: {spec}")
    where = f"{where}/{spec['key']}"
    if spec["type"] not in dict(Activity.TYPE_CHOICES):
        raise ImproperManifest(f"{where}: неизвестный тип {spec['type']}")
    if spec.get("category") and spec["category"] not in dict(Activity.CATEGORY_CHOICES):
        raise ImproperManifest(f"{where}: неизвестная категория {spec['category']}")
    if spec.get("dialogue") and spec["dialogue"] not in scripts:
        raise ImproperManifest(f"{where}: нет диалога {spec['dialogue']}")
    if spec["type"] == "dialogue" and not spec.get("dialogue"):
        raise ImproperManifest(f"{where}: у шага dialogue нет поля dialogue")
    if spec.get("media") and spec["media"] not in media:
        raise ImproperManifest(f"{where}: нет записи {spec['media']}")
    if spec["type"] == "watch" and not spec.get("media"):
        raise ImproperManifest(f"{where}: у шага watch нет поля media")
    data = spec.get("data", {})
    if spec["type"] == "gap":
        for item in data["items"]:
            if item["text"].count("___") != len(item["answers"]):
                raise ImproperManifest(f"{where}: число ___ не совпадает с answers: {item}")
    if spec["type"] == "choice":
        for item in data["items"]:
            if not 0 <= item["answer"] < len(item["options"]):
                raise ImproperManifest(f"{where}: answer вне options: {item}")
    if spec["type"] == "ref":
        for field in ("lesson", "section"):
            if not data.get(field):
                raise ImproperManifest(f"{where}: у ссылки нет поля {field}")
    if spec["type"] == "match":
        rights = [r for _l, r in data["pairs"]]
        if len(set(rights)) != len(rights):
            raise ImproperManifest(f"{where}: в match повторяются правые части")


def _category(section_spec, step):
    if step.get("category"):
        return step["category"]
    if section_spec.get("category"):
        return section_spec["category"]
    # По заголовку раздела: «LISTENING & SPEAKING» → listening
    first = section_spec["title"].split("&")[0].strip().lower()
    if first in dict(Activity.CATEGORY_CHOICES):
        return first
    raise ImproperManifest(f"раздел {section_spec['title']}: укажите category")


def _check_refs(unit, report):
    """Ссылки на Grammar / Vocabulary Bank должны вести на существующий урок и раздел юнита."""
    sections = {(s.lesson.slug, s.number) for s in Section.objects.filter(lesson__unit=unit, part=Section.CLASS)
                .select_related("lesson")}
    for a in Activity.objects.filter(lesson__unit=unit, type="ref"):
        target = (a.data.get("lesson"), a.data.get("section"))
        if target not in sections:
            raise ImproperManifest(f"{a.lesson.code}/{a.key}: нет раздела {target[1]} в уроке {target[0]}")


@transaction.atomic
def import_course(manifest_path):
    manifest = load_manifest(manifest_path)
    report = Report()
    lv = manifest["level"]
    level, _ = Level.objects.update_or_create(
        slug=lv["slug"],
        defaults={"title": lv["title"], "cefr": lv.get("cefr", ""), "description": lv.get("description", ""),
                  "description_en": lv.get("description_en", ""),
                  "order": lv.get("order", 0)},
    )
    for u in manifest.get("units", []):
        unit, _ = Unit.objects.update_or_create(
            level=level, number=u["number"],
            defaults={"title": u.get("title", ""), "description": u.get("description", ""),
                      "description_en": u.get("description_en", "")},
        )
        seen_lessons = []
        for order, ls in enumerate(u.get("lessons", [])):
            scripts = ls.get("scripts", {})
            media = ls.get("media", {})
            _check_media(ls["code"], media)
            for key, script in scripts.items():
                if not script.get("lines"):
                    raise ImproperManifest(f"{ls['code']}: пустой сценарий {key}")
            lesson, _ = Lesson.objects.update_or_create(
                unit=unit, slug=ls["slug"],
                defaults={
                    "code": ls["code"], "title": ls["title"], "kind": ls.get("kind", Lesson.LESSON),
                    "grammar": ls.get("grammar", ""), "vocabulary": ls.get("vocabulary", ""),
                    "pronunciation": ls.get("pronunciation", ""), "goals": ls.get("goals", []),
                    "goals_en": ls.get("goals_en", []),
                    "can_do": ls.get("can_do", []), "teacher_tips": ls.get("teacher_tips", ""),
                    "scripts": scripts, "media": media, "tg_pages": str(ls.get("tg_pages", "")), "order": order,
                },
            )
            seen_lessons.append(lesson.pk)
            report.lessons += 1


            # Разделы пересоздаются; шаги — обновляются по ключу, чтобы не терять прогресс
            old_sections = list(lesson.sections.values_list("pk", flat=True))
            seen_activities = []
            a_order = 0
            for part, specs in ((Section.CLASS, ls.get("sections", [])), (Section.HOMEWORK, ls.get("homework", []))):
                for s_order, sp in enumerate(specs):
                    image = sp.get("image", "")
                    if image and not finders.find(image):
                        report.warnings.append(f"{ls['code']}: нет картинки static/{image}")
                    section = Section.objects.create(
                        lesson=lesson, part=part, number=sp.get("number", s_order + 1), title=sp["title"],
                        subtitle=sp.get("subtitle", ""), image=image, image_alt=sp.get("image_alt", ""),
                        image_alt_en=sp.get("image_alt_en", ""), order=s_order,
                    )
                    report.sections += 1
                    letters = iter(string.ascii_lowercase)
                    for step in sp.get("steps", []):
                        _check_activity(f"{ls['code']} {sp['title']}", step, scripts, media)
                        activity, _ = Activity.objects.update_or_create(
                            lesson=lesson, key=step["key"],
                            defaults={
                                "section": section,
                                "letter": "" if step["type"] in ("rule", "ref") else next(letters),
                                "category": _category(sp, step), "type": step["type"],
                                "title": step.get("title", ""), "instructions": step.get("instructions", ""),
                                "title_en": step.get("title_en", ""), "instructions_en": step.get("instructions_en", ""),
                                "data": step.get("data", {}), "dialogue": step.get("dialogue", ""), "media": step.get("media", ""), "order": a_order,
                            },
                        )
                        a_order += 1
                        seen_activities.append(activity.pk)
                        report.activities += 1
            lesson.activities.exclude(pk__in=seen_activities).delete()
            Section.objects.filter(pk__in=old_sections).delete()
        unit.lessons.exclude(pk__in=seen_lessons).delete()
        _check_refs(unit, report)
    return level, report
