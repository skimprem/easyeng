"""Курс: уровень → юнит → урок → разделы → шаги (упражнения).

Весь контент собственный: content/<уровень>/course.yaml, загрузка — import_course.
Материалы издательств сервис не хранит и не показывает.
"""
from django.conf import settings
from django.db import models


class Level(models.Model):
    slug = models.SlugField(unique=True)
    title = models.CharField("Название", max_length=100)
    cefr = models.CharField("Уровень CEFR", max_length=10, blank=True)
    description = models.TextField("Описание", blank=True)
    description_en = models.TextField("Описание (англ.)", blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.title


class Unit(models.Model):
    level = models.ForeignKey(Level, on_delete=models.CASCADE, related_name="units")
    number = models.PositiveSmallIntegerField("Номер")
    title = models.CharField("Название", max_length=200, blank=True)
    description = models.TextField("Описание", blank=True)
    description_en = models.TextField("Описание (англ.)", blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["level", "number"], name="unique_unit_number")]

    def __str__(self):
        return f"{self.level} · Unit {self.number}"


class Lesson(models.Model):
    LESSON, PRACTICAL, REVIEW = "lesson", "practical", "review"
    GRAMMAR_BANK, VOCAB_BANK = "grammar_bank", "vocab_bank"
    KIND_CHOICES = [
        (LESSON, "Урок"),
        (PRACTICAL, "Practical English"),
        (REVIEW, "Повторение"),
        (GRAMMAR_BANK, "Grammar Bank"),
        (VOCAB_BANK, "Vocabulary Bank"),
    ]
    BANKS = {GRAMMAR_BANK, VOCAB_BANK}

    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="lessons")
    slug = models.SlugField()
    code = models.CharField("Код", max_length=20)  # 1A, PE1
    title = models.CharField("Название", max_length=200)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=LESSON)
    grammar = models.CharField("Грамматика", max_length=200, blank=True)
    vocabulary = models.CharField("Лексика", max_length=200, blank=True)
    pronunciation = models.CharField("Произношение", max_length=200, blank=True)
    goals = models.JSONField("Цели урока", default=list, blank=True)
    goals_en = models.JSONField("Цели урока (англ.)", default=list, blank=True)
    can_do = models.JSONField("Can you…? — самооценка в конце", default=list, blank=True)
    teacher_tips = models.TextField("Методические заметки (не показываются)", blank=True)
    # Собственные диалоги урока: {"ключ": {"title": "...", "lines": [["A", "реплика"], ...]}}
    scripts = models.JSONField(default=dict, blank=True)
    # Записи из открытых источников (живая речь): {"ключ": {"kind": "video"|"audio", "url": "...",
    # "title": "...", "source": "VOA Learning English", "source_url": "...", "license": "...",
    # "transcript": [["Anna", "реплика"], ...]?}}
    media = models.JSONField(default=dict, blank=True)
    tg_pages = models.CharField("Методический ориентир (страницы)", max_length=20, blank=True)  # для автора, не показывается
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        constraints = [models.UniqueConstraint(fields=["unit", "slug"], name="unique_lesson_slug")]

    def __str__(self):
        return f"{self.code} {self.title}"


class Section(models.Model):
    """Раздел урока: «1 VOCABULARY & SPEAKING common verb phrases»."""

    CLASS, HOMEWORK = "class", "homework"
    PART_CHOICES = [(CLASS, "Урок"), (HOMEWORK, "Домашнее задание")]

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="sections")
    part = models.CharField(max_length=10, choices=PART_CHOICES, default=CLASS)
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=100)  # GRAMMAR, LISTENING & SPEAKING
    subtitle = models.CharField(max_length=200, blank=True)
    image = models.CharField(max_length=200, blank=True)  # путь в static: иллюстрация раздела
    image_alt = models.CharField(max_length=300, blank=True)
    image_alt_en = models.CharField(max_length=300, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["part", "order", "id"]

    def __str__(self):
        return f"{self.lesson.code} {self.number} {self.title}"


class Activity(models.Model):
    """Шаг раздела (a, b, c…) — одно упражнение или задание."""

    CLASS, HOMEWORK = Section.CLASS, Section.HOMEWORK

    CATEGORY_CHOICES = [
        ("grammar", "Grammar"),
        ("vocabulary", "Vocabulary"),
        ("pronunciation", "Pronunciation"),
        ("listening", "Listening"),
        ("reading", "Reading"),
        ("speaking", "Speaking"),
        ("writing", "Writing"),
    ]

    # Форматы data — в course/grading.py
    TYPE_CHOICES = [
        ("gap", "Заполнить пропуски"),
        ("choice", "Выбрать вариант"),
        ("order", "Составить предложение"),
        ("match", "Сопоставить"),
        ("words", "Список слов"),
        ("text", "Текст для чтения"),
        ("dialogue", "Диалог для чтения"),
        ("watch", "Посмотреть / послушать запись"),
        ("ref", "Ссылка на Grammar / Vocabulary Bank"),
        ("speak", "Говорение"),
        ("write", "Письмо"),
        ("rule", "Правило / подсказка"),
    ]
    AUTO_CHECKED = {"gap", "choice", "order", "match"}

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="activities")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="activities")
    key = models.SlugField(max_length=60)  # стабильный ключ — к нему привязан прогресс
    letter = models.CharField(max_length=4, blank=True)  # a, b, c внутри раздела
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    title = models.CharField("Заголовок", max_length=200, blank=True)  # для рамок-подсказок и текстов
    instructions = models.TextField("Задание", blank=True)
    instructions_en = models.TextField("Задание (англ.)", blank=True)
    title_en = models.CharField("Заголовок (англ.)", max_length=200, blank=True)
    data = models.JSONField(default=dict, blank=True)
    dialogue = models.CharField("Диалог", max_length=40, blank=True)  # ключ в lesson.scripts — текст диалога
    media = models.CharField("Запись", max_length=40, blank=True)  # ключ в lesson.media — плеер над заданием
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name_plural = "activities"
        constraints = [models.UniqueConstraint(fields=["lesson", "key"], name="unique_activity_key")]

    def __str__(self):
        return f"{self.lesson.code} {self.section.number}{self.letter} {self.title or self.instructions[:40]}"

    @property
    def part(self):
        return self.section.part

    @property
    def auto_checked(self):
        return self.type in self.AUTO_CHECKED

    @property
    def counts_for_progress(self):
        # Рамки-подсказки — справочные, на прогресс не влияют
        return self.type not in ("rule", "ref")


class Result(models.Model):
    """Прогресс ученика по шагу: последняя попытка и лучший результат."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="course_results")
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="results")
    answers = models.JSONField(default=dict, blank=True)
    score = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField(default=0)
    best_score = models.PositiveSmallIntegerField(default=0)
    attempts = models.PositiveIntegerField(default=0)
    completed = models.BooleanField(default=False)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "activity"], name="unique_result")]

    def __str__(self):
        return f"{self.user} · {self.activity}: {self.score}/{self.total}"

    @property
    def percent(self):
        return round(100 * self.best_score / self.total) if self.total else (100 if self.completed else 0)
