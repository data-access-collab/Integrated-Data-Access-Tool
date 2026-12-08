"""The platform questions from the mapper's export (fixtures/vlopse_questions/),
replacing those of data migration 0003: Meta's keys follow the forms' numbering now,
Google splits G24 into G24a-c and adds G25a, G31a and G46a, and every platform gets
the current texts, categories and options (services/vlopse_question_seed.py; later
changes: manage.py load_questions). Refuses while answers would end up on another
question."""

from django.db import migrations

from idat.dsa40_form_handler.services.vlopse_question_seed import (
    load_files,
    reseed_vlopse_questions,
)


def reseed(apps, schema_editor) -> None:  # noqa: ANN001
    reseed_vlopse_questions(
        apps.get_model("vlopse", "Vlopse"),
        apps.get_model("dsa40_form_handler", "VLOPSEQuestion"),
        apps.get_model("dsa40_applications", "VLOPSEAnswer"),
        load_files(),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("dsa40_form_handler", "0009_list_input_and_dsa_questions"),
        ("dsa40_applications", "0001_initial"),
        ("vlopse", "0002_initial_data"),
    ]

    operations = [migrations.RunPython(reseed, migrations.RunPython.noop)]
