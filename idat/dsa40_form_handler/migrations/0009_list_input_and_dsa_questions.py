"""Input type "list" (answered in entries, form_field_types.ListConfig) and
MappingRule.max_items; then the MAIN questions from fixtures/dsa_questions.json,
created or updated by key (services/question_seed.py; later changes: manage.py
load_questions)."""

from django.db import migrations, models

from idat.dsa40_form_handler.services.question_seed import (
    load_entries,
    upsert_dsa_questions,
)

INPUT_TYPES = [
    ("text", "Text"),
    ("file_upload", "File Upload"),
    ("date_select", "Date Select"),
    ("selection", "Selection"),
    ("multi_select", "Multi Select"),
    ("iso-3166-1", "Iso 3166 1"),
    ("amount", "Amount"),
    ("list", "List"),
]


def load_questions(apps, schema_editor):
    upsert_dsa_questions(
        apps.get_model("dsa40_form_handler", "DSAQuestion"), load_entries()
    )


class Migration(migrations.Migration):
    dependencies = [
        ("dsa40_form_handler", "0008_item_fields_amount_input"),
    ]

    operations = [
        *(
            migrations.AlterField(
                model_name=model,
                name="input_type",
                field=models.CharField(
                    choices=INPUT_TYPES, default="text", max_length=16
                ),
            )
            for model in ("dsaquestion", "vlopsequestion")
        ),
        migrations.AlterField(
            model_name="mappingrule",
            name="input_type",
            field=models.CharField(
                blank=True, choices=INPUT_TYPES, default="", max_length=16
            ),
        ),
        migrations.AddField(
            model_name="mappingrule",
            name="max_items",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.RunPython(load_questions, migrations.RunPython.noop),
    ]
