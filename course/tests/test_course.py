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

    def set_lang(self, lang):
        """Кнопка RU / EN в шапке сайта (cookie через set_language)."""
        self.client.post(reverse("set_language"), {"language": lang, "next": "/"})

    def lesson_url(self, slug="1a", part=""):
        url = reverse("course:lesson", args=[self.level.slug, 1, slug])
        return url + (f"?part={part}" if part else "")


class ImportTests(CourseTestBase):
    def test_structure_imported(self):
        self.assertEqual(self.report.warnings, [])
        self.assertEqual(list(Lesson.objects.values_list("code", flat=True)), ["1A", "1B", "1C", "PE1", "R1", "GB1", "VB1"])
        lesson = Lesson.objects.get(code="1A")
        titles = list(lesson.sections.filter(part=Section.CLASS).values_list("title", flat=True))
        self.assertEqual(titles, ["VOCABULARY & SPEAKING", "GRAMMAR", "PRONUNCIATION", "READING & SPEAKING", "LISTENING"])
        self.assertTrue(lesson.sections.filter(part=Section.HOMEWORK).exists())

    def test_letters_and_categories(self):
        steps = list(Activity.objects.filter(
            section__lesson__code="1A", section__number=1, section__part=Section.CLASS).order_by("order"))
        self.assertEqual([a.letter for a in steps if a.type not in ("rule", "ref")], ["a", "b", "c", "d"])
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
        return re.sub(r"<[^>]+>", " ", html)

    def test_switch_is_remembered(self):
        self.set_lang("en")
        resp = self.client.get(self.lesson_url())
        self.assertContains(resp, "Check")
        self.assertContains(resp, 'name="language" value="ru"')

    def test_no_russian_in_english_mode(self):
        self.set_lang("en")
        for slug in ("1a", "1b", "1c", "pe1", "review", "grammar-bank", "vocabulary-bank"):
            for part in ("class", "homework"):
                text = self.main_text(self.client.get(self.lesson_url(slug, part=part)))
                found = self.CYR.findall(text)
                self.assertFalse(found, f"{slug}/{part}: {text[text.find(found[0]) - 60: text.find(found[0]) + 60] if found else ''}")

    def test_russian_is_default(self):
        resp = self.client.get(self.lesson_url())
        self.assertContains(resp, "Проверить")
        self.assertContains(resp, 'name="language" value="en"')

    def test_browser_language_is_ignored(self):
        resp = self.client.get(self.lesson_url(), HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
        self.assertContains(resp, "Проверить")

    def test_english_rule_body(self):
        self.set_lang("en")
        resp = self.client.get(self.lesson_url("grammar-bank"))
        self.assertContains(resp, "use the auxiliary")


class SiteMenuLanguageTests(CourseTestBase):
    def test_menu_follows_switch(self):
        import re

        resp = self.client.get(reverse("course:home"))
        self.assertContains(resp, "Библиотека")
        self.set_lang("en")
        resp = self.client.get(reverse("library:list"))  # меню на любой странице сайта
        self.assertContains(resp, ">Library<")
        self.assertContains(resp, '<html lang="en">')
        html = resp.content.decode()
        header = html[html.index('<header class="topbar">'):html.index("</header>")]
        header = re.sub(r'<form class="lang-form".*?</form>', "", header, flags=re.S)  # подсказка у «RU» — по-русски
        self.assertNotRegex(header, "[А-Яа-яЁё]")


class BankTests(CourseTestBase):
    """Grammar Bank / Vocabulary Bank: ссылки из уроков, правила, самопроверка слов."""

    def test_rules_live_in_grammar_bank(self):
        self.assertFalse(Activity.objects.filter(key__in=["1a-rule", "1b-rule", "1c-rule"]).exists())
        bank = Lesson.objects.get(slug="grammar-bank")
        self.assertEqual(bank.activities.filter(type="rule").count(), 3)
        self.assertGreaterEqual(bank.activities.exclude(type="rule").count(), 9)

    def test_lesson_links_to_bank_section(self):
        resp = self.client.get(self.lesson_url("1a", part="class"))
        self.assertContains(resp, reverse("course:lesson", args=[self.level.slug, 1, "grammar-bank"]) + "#s1")
        self.assertContains(resp, reverse("course:lesson", args=[self.level.slug, 1, "vocabulary-bank"]) + "#s1")

    def test_bank_page_has_no_homework_tab_and_self_test(self):
        resp = self.client.get(self.lesson_url("vocabulary-bank"))
        self.assertNotContains(resp, "part-tabs\"")
        self.assertContains(resp, 'data-hide="en"')
        self.assertContains(resp, 'id="s5"')

    def test_refs_do_not_count_for_progress(self):
        a = Activity.objects.get(key="1a-gb-ref")
        self.assertFalse(a.counts_for_progress)
        self.assertEqual(a.letter, "")

    def test_broken_ref_rejected(self):
        bad = Activity.objects.get(key="1a-gb-ref")
        bad.data = {"lesson": "grammar-bank", "section": 99}
        bad.save()
        from course.importer import Report, _check_refs

        with self.assertRaises(ImproperManifest):
            _check_refs(bad.lesson.unit, Report())


class VocabularyCoverageTests(CourseTestBase):
    """Целевая лексика юнита 1 (уровень Pre-intermediate) должна быть в Vocabulary Bank."""

    TARGET = [
        # глагольные сочетания
        "be born", "get up", "go to bed", "have a pet", "do sport", "go out", "learn English",
        # внешность
        "tall", "medium height", "slim", "overweight", "curly", "straight", "bald", "beard", "moustache", "eyes",
        # характер
        "friendly", "kind", "generous", "mean", "lazy", "hard-working", "talkative", "quiet", "extrovert",
        "shy", "funny", "serious", "clever", "stupid", "unkind", "unfriendly",
        # одежда, обувь, украшения, аксессуары
        "blouse", "cardigan", "coat", "dress", "jacket", "jeans", "leggings", "pyjamas", "shirt", "shorts",
        "skirt", "socks", "suit", "sweater", "tights", "top", "tracksuit", "trousers", "T-shirt", "underwear",
        "boots", "flip-flops", "sandals", "shoes", "trainers", "bracelet", "earrings", "necklace", "ring",
        "belt", "cap", "hat", "gloves", "scarf", "tie",
        # предлоги места
        "above", "behind", "between", "in front of", "in the corner", "in the middle of", "next to", "under",
    ]

    def test_target_vocabulary_covered(self):
        import re

        bank = Lesson.objects.get(slug="vocabulary-bank")
        text = " | ".join(w["en"] for a in bank.activities.filter(type="words") for w in a.data["words"])
        missing = [t for t in self.TARGET if not re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", text)]
        self.assertEqual(missing, [])

    def test_bank_has_only_unit_vocabulary(self):
        """Каждое слово банка встречается в уроках юнита или входит в целевую лексику."""
        import json
        import re

        lessons = Lesson.objects.exclude(slug="vocabulary-bank").filter(unit__number=1)
        corpus = json.dumps([[a.data, a.instructions] for l in lessons for a in l.activities.all()]
                            + [[l.scripts, l.media] for l in lessons], ensure_ascii=False).lower()
        targets = {t.lower() for t in self.TARGET}
        bank = Lesson.objects.get(slug="vocabulary-bank")
        stop = {"a", "an", "the", "to", "of", "in", "on", "at", "and", "or", "i", "i'll", "you", "it", "is", "be",
                "he", "she", "him", "her", "my", "your", "with", "some", "any", "there", "it's", "what", "does", "do"}
        corpus_words = set(re.findall(r"[a-z][a-z'-]*", corpus))

        def used(word):
            # Слово встречается в юните — с учётом форм (shower / showers, look / looking)
            return any(c.startswith(word[:5]) for c in corpus_words)

        unused = []
        for a in bank.activities.filter(type="words"):
            for w in a.data["words"]:
                parts = [re.sub(r"^(a|an) ", "", p.strip(" .…?!"))
                         for p in re.split(r"\s*/\s*|\s+—\s+", w["en"].lower())]
                if not any(p in targets or all(used(t) for t in re.findall(r"[a-z][a-z'-]*", p) if t not in stop)
                           for p in parts if p):
                    unused.append(w["en"])
        self.assertEqual(unused, [])

    def test_every_lesson_links_to_vocabulary_bank(self):
        for code in ("1A", "1B", "1C", "PE1"):
            self.assertTrue(Activity.objects.filter(lesson__code=code, type="ref", data__lesson="vocabulary-bank").exists(), code)


class UnitPageTests(CourseTestBase):
    def test_lessons_and_reference_are_separate(self):
        resp = self.client.get(reverse("course:unit", args=[self.level.slug, 1]))
        self.assertEqual([c["lesson"].code for c in resp.context["lessons"]], ["1A", "1B", "1C", "PE1", "R1"])
        self.assertEqual([c["lesson"].code for c in resp.context["banks"]], ["GB1", "VB1"])
        self.assertContains(resp, "Справочник юнита 1")


class BackLinkTests(CourseTestBase):
    """В конце раздела банка — «Вернуться к …» к месту ссылки в уроке."""

    def test_grammar_bank_sections_link_back(self):
        resp = self.client.get(self.lesson_url("grammar-bank"))
        back = {s["s"].number: [r.key for r in s["back"]] for s in resp.context["sections"]}
        self.assertEqual(back, {1: ["1a-gb-ref"], 2: ["1b-gb-ref"], 3: ["1c-gb-ref"]})
        self.assertContains(resp, reverse("course:lesson", args=[self.level.slug, 1, "1a"]) + "?part=class#a-1a-gb-ref")
        self.assertContains(resp, "Вернуться к 1A")

    def test_every_bank_section_has_a_way_back(self):
        for slug in ("grammar-bank", "vocabulary-bank"):
            resp = self.client.get(self.lesson_url(slug))
            for s in resp.context["sections"]:
                self.assertTrue(s["back"], f"{slug} section {s['s'].number} has no link back")

    def test_back_link_in_english(self):
        self.set_lang("en")
        self.assertContains(self.client.get(self.lesson_url("vocabulary-bank")), "Back to 1C")


class WholeSiteEnglishTests(CourseTestBase):
    """Английский режим — для всего сайта, а не только для курса."""

    PAGES = ["library:list", "library:upload", "library:create", "library:gutenberg", "library:inbox",
             "vocab:list", "vocab:review", "dictionary:list", "accounts:settings", "course:home"]

    def visible_text(self, resp):
        import re

        html = resp.content.decode()
        html = re.sub(r"<script.*?</script>|<style.*?</style>", "", html, flags=re.S)
        html = re.sub(r'<form class="lang-form".*?</form>', "", html, flags=re.S)  # кнопка RU / EN
        html = re.sub(r"<option[^>]*>.*?</option>", "", html, flags=re.S)  # названия языков: «Русский»
        html = re.sub(r"<[^>]+>", " ", html)
        return html

    def test_all_pages_in_english(self):
        import re

        self.set_lang("en")
        for name in self.PAGES:
            text = self.visible_text(self.client.get(reverse(name)))
            found = re.search(r"[А-Яа-яЁё][^<]{0,40}", text)
            self.assertIsNone(found, f"{name}: {found.group(0) if found else ''}")

    def test_login_page_in_english(self):
        import re

        self.client.logout()
        self.set_lang("en")
        text = self.visible_text(self.client.get(reverse("login")))
        self.assertIn("Log in", text)
        self.assertIsNone(re.search(r"[А-Яа-яЁё]", text))

    def test_messages_translated(self):
        self.set_lang("en")
        resp = self.client.post(reverse("accounts:settings"), {}, follow=True)
        self.assertNotContains(resp, "Настройки сохранены")


class CssIsolationTests(TestCase):
    """Стили курса не должны задевать читалку: у неё <body class="reading">."""

    def test_no_bare_reading_rules(self):
        import re

        css = (Path(settings.BASE_DIR) / "static" / "css" / "app.css").read_text(encoding="utf-8")
        allowed = {".reading .topbar"}  # правило самой читалки
        rules = {m.group(0).strip() for m in re.finditer(r"^\.reading(?![\w-])[^{,]*", css, flags=re.M)}
        self.assertEqual(rules - allowed, set())
