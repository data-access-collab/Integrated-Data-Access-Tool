from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser

from idat.dsa40_wizard.services.wizard_info_seed import (
    WIZARD_INFOS_FIXTURE,
    load_fixture,
    seed_wizard_infos,
)


class Command(BaseCommand):
    help = (
        "Create or update the help panel's tips (WizardInfo) from the mapping editor's "
        "wizard_infos.json (matched by key) and delete imported tips missing from it. "
        "Tips made in the admin are kept."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "file",
            nargs="?",
            type=Path,
            default=WIZARD_INFOS_FIXTURE,
            help=f"Defaults to {WIZARD_INFOS_FIXTURE}; the editor exports it as "
            "mappings/export/seed/wizard_infos.json.",
        )
        parser.add_argument(
            "--include-suggested",
            action="store_true",
            help="Also load the editor's drafts that nobody accepted yet.",
        )

    def handle(self, *args, **options) -> None:
        path: Path = options["file"]
        if not path.exists():
            msg = f"No such file: {path}"
            raise CommandError(msg)
        try:
            result = seed_wizard_infos(
                load_fixture(path), include_suggested=options["include_suggested"]
            )
        except ValidationError as e:
            raise CommandError("\n".join(e.messages)) from e
        for warning in result.warnings:
            self.stdout.write(self.style.WARNING(warning))
        self.stdout.write(self.style.SUCCESS(str(result)))
