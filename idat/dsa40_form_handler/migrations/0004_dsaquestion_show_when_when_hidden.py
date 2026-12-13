"""DSAQuestion.show_when: ask a question only while others have given values;
DSAQuestion.when_hidden: what platforms receive when show_when hid it.

Loads both from the seed (data/0002_initial_data_dsa_questions.json, written by
mappings/tools/export_idat.py) by question key, so existing databases get them too.
"""

from json import load
from pathlib import Path

from django.db import migrations, models

from idat.dsa40_form_handler.form_field_types import ShowWhen

_DSA_QUESTIONS_FILE = (
    Path(__file__).parent / "data" / "0002_initial_data_dsa_questions.json"
)


def load_conditions(apps, schema_editor):
    DSAQuestion = apps.get_model("dsa40_form_handler", "DSAQuestion")
    with _DSA_QUESTIONS_FILE.open() as f:
        entries = [q for q in load(f) if q.get("show_when") or q.get("when_hidden")]
    for q in entries:
        if q.get("show_when"):
            ShowWhen.from_json(q["show_when"])
        DSAQuestion.objects.filter(key=q["id"]).update(
            show_when=q.get("show_when"), when_hidden=q.get("when_hidden", "")
        )


class Migration(migrations.Migration):
    dependencies = [
        ("dsa40_form_handler", "0003_initial_data_vlopse_questions"),
    ]

    operations = [
        migrations.AddField(
            model_name="dsaquestion",
            name="show_when",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dsaquestion",
            name="when_hidden",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.RunPython(load_conditions, migrations.RunPython.noop),
    ]
