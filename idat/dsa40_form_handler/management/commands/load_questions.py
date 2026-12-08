from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from idat.dsa40_applications.models import VLOPSEAnswer
from idat.dsa40_form_handler.models import DSAQuestion, VLOPSEQuestion
from idat.dsa40_form_handler.services.question_seed import (
    DSA_QUESTIONS_FIXTURE,
    load_entries,
    upsert_dsa_questions,
)
from idat.dsa40_form_handler.services.vlopse_question_seed import (
    SeedConflictError,
    load_files,
    reseed_vlopse_questions,
)
from idat.vlopse.models import Vlopse


class Command(BaseCommand):
    help = (
        "Load the questions written by mappings/tools/export_idat.py --install: "
        "create or update the DSA (MAIN) questions from fixtures/dsa_questions.json "
        "(deletes none), and replace each platform's questions by "
        "fixtures/vlopse_questions/<platform>.json (refuses while answers would end "
        "up on another question). Reload the mappings afterwards: load_mappings."
    )

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        created, updated = upsert_dsa_questions(
            DSAQuestion, load_entries(DSA_QUESTIONS_FIXTURE)
        )
        self.stdout.write(
            self.style.SUCCESS(f"{created} questions created, {updated} updated")
        )
        try:
            result = reseed_vlopse_questions(
                Vlopse, VLOPSEQuestion, VLOPSEAnswer, load_files()
            )
        except SeedConflictError as e:
            raise CommandError(str(e)) from e
        self.stdout.write(self.style.SUCCESS(str(result)))
