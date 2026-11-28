from django.core.management.base import BaseCommand, CommandError

from course.importer import ImproperManifest, import_course


class Command(BaseCommand):
    help = "Загрузить или обновить курс из content/<уровень>/course.yaml"

    def add_arguments(self, parser):
        parser.add_argument("manifest", help="путь к course.yaml, например content/preintermediate/course.yaml")

    def handle(self, manifest, **opts):
        try:
            level, report = import_course(manifest)
        except (ImproperManifest, OSError, KeyError) as e:
            raise CommandError(f"{type(e).__name__}: {e}")
        for w in report.warnings:
            self.stderr.write(self.style.WARNING(f"! {w}"))
        self.stdout.write(self.style.SUCCESS(
            f"{level}: уроков {report.lessons}, разделов {report.sections}, шагов {report.activities}"
        ))
