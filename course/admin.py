from django.contrib import admin

from .models import Activity, Lesson, Level, Result, Section, Unit


class UnitInline(admin.TabularInline):
    model = Unit
    extra = 0


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    list_display = ["title", "slug", "cefr"]
    inlines = [UnitInline]


class LessonInline(admin.TabularInline):
    model = Lesson
    fields = ["code", "title", "kind", "order"]
    extra = 0


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ["__str__", "title"]
    inlines = [LessonInline]


class SectionInline(admin.TabularInline):
    model = Section
    fields = ["part", "number", "title", "subtitle", "order"]
    extra = 0


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ["code", "title", "unit", "kind"]
    list_filter = ["unit__level", "kind"]
    inlines = [SectionInline]


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ["__str__", "category", "type"]
    list_filter = ["lesson__unit__level", "lesson", "category", "type"]
    search_fields = ["title", "key", "instructions"]


@admin.register(Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ["user", "activity", "best_score", "total", "attempts", "completed", "updated"]
    list_filter = ["completed", "activity__lesson"]
