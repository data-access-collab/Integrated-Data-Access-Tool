"""Input type "list" (answered in entries, form_field_types.ListConfig) and
MappingRule.max_items."""

from django.db import migrations, models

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
    ]
