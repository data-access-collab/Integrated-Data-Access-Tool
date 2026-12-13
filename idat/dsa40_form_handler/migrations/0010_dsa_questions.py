"""The MAIN questions from fixtures/dsa_questions.json, created or updated by key
(services/question_seed.py; later changes: manage.py load_questions)."""

from django.db import migrations

from idat.dsa40_form_handler.services.question_seed import (
    load_entries,
    upsert_dsa_questions,
)


def load_questions(apps, schema_editor):
    upsert_dsa_questions(
        apps.get_model("dsa40_form_handler", "DSAQuestion"), load_entries()
    )


class Migration(migrations.Migration):
    dependencies = [
        ("dsa40_form_handler", "0009_list_input_type"),
    ]

    operations = [migrations.RunPython(load_questions, migrations.RunPython.noop)]
