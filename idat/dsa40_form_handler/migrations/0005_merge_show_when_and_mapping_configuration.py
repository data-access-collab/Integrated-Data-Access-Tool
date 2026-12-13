# Merges the two 0004 migrations of feat/mapping-editor (show_when, when_hidden) and
# load-configs-to-db (mapping configurations in the database). No operations.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("dsa40_form_handler", "0004_dsaquestion_show_when_when_hidden"),
        ("dsa40_form_handler", "0004_vlopsemappingconfiguration_mappingrule_condition"),
    ]

    operations = []
