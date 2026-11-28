import json
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from course.grading import grade, matches
from course.importer import ImproperManifest, import_course
from course.models import Activity, Lesson, Result, Section
from vocab.models import Card

User = get_user_model()
MANIFEST = Path(settings.BASE_DIR) / "content" / "preintermediate" / "course.yaml"


class MatchingTests(TestCase):
    def test_normalization(self):
        self.assertTrue(matches("  Does ", "does"))
        self.assertTrue(matches("doesn’t like", "doesn't like|does not like"))
        self.assertTrue(matches("does not like", "doesn't like"))
        self.assertTrue(matches("what do you do", "What do you do?"))
        self.assertTrue(matches("am driving", "'m driving|am driving"))
        self.assertTrue(matches("cannot", "can't"))
        self.assertFalse(matches("", "do"))
        self.assertFalse(matches("did", "does"))

    def test_grade_gap_multi_blank(self):
        a = Activity(type="gap", data={"items": [{"text": "___ he ___?", "answers": ["Does", "cook"]}]})
        r = grade(a, {"0": ["does", "cooks"]})
        self.assertEqual((r["score"], r["total"]), (1, 2))
        self.assertEqual(r["items"][0]["ok"], [True, False])
        self.assertEqual(r["items"][0]["correct"], ["Does", "cook"])

    def test_grade_choice_order_match(self):
        choice = Activity(type="choice", data={"items": [{"options": ["a", "b"], "answer": 1}]})
        self.assertEqual(grade(choice, {"0": 1})["score"], 1)
        self.assertEqual(grade(choice, {"0": "junk"})["score"], 0)
        order = Activity(type="order", data={"items": [{"words": ["you", "are"], "answer": "Are you?"}]})
        self.assertTrue(grade(order, {"0": "Are you"})["completed"])
        match = Activity(type="match", data={"pairs": [["a", "x"], ["b", "y"]]})
        self.assertEqual(grade(match, {"0": "x", "1": "x"})["score"], 1)

    def test_grade_write_needs_min_words(self):
        a = Activity(type="write", data={"min_words": 3})
        self.assertFalse(grade(a, {"text": "too short"})["completed"])
        self.assertTrue(grade(a, {"text": "this is enough"})["completed"])


class CourseTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.level, cls.report = import_course(MANIFEST)
        cls.user = User.objects.create_user("student", password="pw-123456")
        cls.staff = User.objects.create_user("teacher", password="pw-123456", is_staff=True)

    def setUp(self):
        self.client.force_login(self.user)

    def lesson_url(self, slug="1a", part=""):
        url = reverse("course:lesson", args=[self.level.slug, 1, slug])
        return url + (f"?part={part}" if part else "")


class ImportTests(CourseTestBase):
    def test_structure_imported(self):
        self.assertEqual(self.report.warnings, [])
        self.assertEqual(list(Lesson.objects.values_list("code", flat=True)), ["1A", "1B", "1C", "PE1", "R1"])
        lesson = Lesson.objects.get(code="1A")
        titles = list(lesson.sections.filter(part=Section.CLASS).values_list("title", flat=True))
        self.assertEqual(titles, ["VOCABULARY & SPEAKING", "GRAMMAR", "PRONUNCIATION", "READING & SPEAKING", "LISTENING"])
        self.assertTrue(lesson.sections.filter(part=Section.HOMEWORK).exists())

    def test_letters_and_categories(self):
        steps = list(Activity.objects.filter(
            section__lesson__code="1A", section__number=1, section__part=Section.CLASS).order_by("order"))
        self.assertEqual([a.letter for a in steps if a.type != "rule"], ["a", "b", "c", "d"])
        self.assertEqual(steps[0].category, "vocabulary")  # из заголовка раздела
        self.assertEqual(Activity.objects.get(key="1a-tip-follow").letter, "")

    def test_every_dialogue_step_has_script(self):
        for a in Activity.objects.exclude(dialogue="").select_related("lesson"):
            self.assertIn(a.dialogue, a.lesson.scripts, a.key)

    def test_no_speech_synthesis_left(self):
        for a in Activity.objects.all():
            self.assertNotIn('"say"', json.dumps(a.data), a.key)

    def test_reimport_keeps_progress(self):
        a = Activity.objects.get(key="1a-aux-gap")
        Result.objects.create(user=self.user, activity=a, score=3, total=10, best_score=3)
        import_course(MANIFEST)
        self.assertTrue(Result.objects.filter(activity__key="1a-aux-gap", user=self.user).exists())

    def test_bad_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "course.yaml"
            path.write_text(
                "level: {slug: x, title: X}\n"
                "units:\n  - number: 1\n    lessons:\n"
                "      - slug: a\n        code: A\n        title: A\n"
                "        sections:\n          - title: GRAMMAR\n            steps:\n"
                "              - {key: k, type: gap, data: {items: [{text: 'a ___ b ___', answers: [x]}]}}\n",
                encoding="utf-8",
            )
            with self.assertRaises(ImproperManifest):
                import_course(path)


class ViewTests(CourseTestBase):
    def test_pages_render(self):
        self.assertContains(self.client.get(reverse("course:home")), "Pre-intermediate")
        self.assertContains(self.client.get(reverse("course:unit", args=[self.level.slug, 1])), "Friends wanted")
        resp = self.client.get(self.lesson_url(part="class"))
        self.assertContains(resp, "VOCABULARY &amp; SPEAKING")
        self.assertNotContains(resp, "My language exchange")  # домашнее — на своей вкладке
        self.assertContains(self.client.get(self.lesson_url(part="homework")), "My language exchange")
        for slug in ("1b", "1c", "pe1", "review"):
            self.assertEqual(self.client.get(self.lesson_url(slug)).status_code, 200)

    def test_answers_not_leaked(self):
        resp = self.client.get(self.lesson_url(part="class"))
        self.assertNotContains(resp, '"answers"')
        self.assertNotContains(resp, "Who do you work with?")  # ответ упражнения order

    def test_no_teacher_block(self):
        self.client.force_login(self.staff)
        self.assertNotContains(self.client.get(self.lesson_url()), "Для учителя")

    def test_dialogue_rendered_as_text(self):
        resp = self.client.get(self.lesson_url(part="class"))
        self.assertContains(resp, "Welcome to Fit Zone")
        self.assertNotContains(resp, "speechSynthesis")

    def test_check_saves_best_result(self):
        a = Activity.objects.get(key="1a-correct-question")
        url = reverse("course:check", args=[a.pk])
        answers = {str(i): item["answer"] for i, item in enumerate(a.data["items"])}
        r = self.client.post(url, json.dumps({"answers": answers}), content_type="application/json").json()
        self.assertEqual(r["score"], r["total"])
        self.assertTrue(r["completed"])
        r = self.client.post(url, json.dumps({"answers": {}}), content_type="application/json").json()
        self.assertEqual(r["score"], 0)
        result = Result.objects.get(user=self.user, activity=a)
        self.assertEqual((result.best_score, result.attempts, result.completed), (r["total"], 2, True))

    def test_check_rejects_bad_json(self):
        a = Activity.objects.get(key="1a-aux-gap")
        url = reverse("course:check", args=[a.pk])
        self.assertEqual(self.client.post(url, "nope", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(url, "[1]", content_type="application/json").status_code, 400)

    def test_rules_do_not_count_for_progress(self):
        lesson = Lesson.objects.get(code="1A")
        for a in lesson.activities.filter(section__part=Section.CLASS).exclude(type="rule"):
            Result.objects.create(user=self.user, activity=a, completed=True)
        resp = self.client.get(self.lesson_url(part="class"))
        self.assertEqual(resp.context["class_progress"], 100)

    def test_add_words_to_vocab(self):
        a = Activity.objects.get(key="1a-verbs-words")
        url = reverse("course:add_words", args=[a.pk])
        r = self.client.post(url).json()
        self.assertEqual(r["added"], len(a.data["words"]))
        self.assertEqual(self.client.post(url).json()["added"], 0)
        self.assertTrue(Card.objects.filter(user=self.user, word="get up", translation__contains="вставать").exists())

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("course:home")).status_code, 302)



class MediaTests(CourseTestBase):
    """Записи из открытых источников: плеер над заданием, источник и лицензия."""

    def test_every_media_step_points_to_lesson_media(self):
        steps = Activity.objects.exclude(media="").select_related("lesson")
        self.assertTrue(steps.exists())
        for a in steps:
            m = a.lesson.media.get(a.media)
            self.assertIsNotNone(m, a.key)
            self.assertTrue(m["url"].startswith("https://"), a.key)
            self.assertTrue(m["source"] and m["license"], a.key)

    def test_player_and_credit_rendered(self):
        resp = self.client.get(self.lesson_url("1c", part="class"))
        self.assertContains(resp, "<video", count=None)
        self.assertContains(resp, "voa-video.voanews.eu")
        self.assertContains(resp, "VOA Learning English")
        self.assertContains(resp, "Показать текст")

    def test_same_media_shown_once(self):
        resp = self.client.get(self.lesson_url("1c", part="class"))
        html = resp.content.decode()
        self.assertEqual(html.count("3d8d63a8-2984-4469-9737-d34b0d519506_480p.mp4"), 1)
        self.assertContains(resp, "ещё раз")

    def test_media_without_license_rejected(self):
        from course.importer import _check_media

        with self.assertRaises(ImproperManifest):
            _check_media("X", {"v": {"kind": "video", "url": "https://example.org/a.mp4", "source": "S", "source_url": "https://e"}})
        with self.assertRaises(ImproperManifest):
            _check_media("X", {"v": {"kind": "video", "url": "http://insecure/a.mp4", "source": "S",
                                     "source_url": "https://e", "license": "PD"}})


class EnglishModeTests(CourseTestBase):
    """Переключатель RU / EN: в английском режиме задания и интерфейс — на английском."""

    CYR = __import__("re").compile(r"[А-Яа-яЁё]")

    def main_text(self, resp):
        import re

        html = resp.content.decode()
        html = html[html.index('<main'):html.index('</main>')]
        html = re.sub(r'<table class="words">.*?</table>', "", html, flags=re.S)  # переводы слов — словарь
        html = re.sub(r"<script.*?</script>", "", html, flags=re.S)
        html = re.sub(r'<a class="lang-switch".*?</a>', "", html, flags=re.S)  # «Русский» — название языка
        return re.sub(r"<[^>]+>", " ", html)

    def test_switch_is_remembered(self):
        self.client.get(self.lesson_url() + "?lang=en")
        self.assertEqual(self.client.session["course_lang"], "en")
        resp = self.client.get(self.lesson_url())
        self.assertContains(resp, "Check")
        self.assertContains(resp, "lang=ru")

    def test_no_russian_in_english_mode(self):
        self.client.get(reverse("course:home") + "?lang=en")
        for slug in ("1a", "1b", "1c", "pe1", "review"):
            for part in ("class", "homework"):
                text = self.main_text(self.client.get(self.lesson_url(slug, part=part)))
                found = self.CYR.findall(text)
                self.assertFalse(found, f"{slug}/{part}: {text[text.find(found[0]) - 60: text.find(found[0]) + 60] if found else ''}")

    def test_russian_is_default(self):
        resp = self.client.get(self.lesson_url())
        self.assertContains(resp, "Проверить")
        self.assertContains(resp, "lang=en")

    def test_english_rule_body(self):
        self.client.get(self.lesson_url() + "?lang=en")
        resp = self.client.get(self.lesson_url(part="class"))
        self.assertContains(resp, "use the auxiliary")


class SiteMenuLanguageTests(CourseTestBase):
    def test_menu_follows_switch(self):
        resp = self.client.get(reverse("course:home"))
        self.assertContains(resp, "Библиотека")
        self.client.get(reverse("course:home") + "?lang=en")
        resp = self.client.get(reverse("library:list"))  # меню на любой странице сайта
        self.assertContains(resp, ">Library<")
        self.assertContains(resp, '<html lang="en">')
        html = resp.content.decode()
        header = html[html.index('<header class="topbar">'):html.index("</header>")]
        self.assertNotRegex(header, "[А-Яа-яЁё]")
