from django.db import migrations, models


def number_versions(apps, schema_editor):
    """Numbers each case's existing applications by creation order, 1 = oldest, and
    stores the last number on the case."""
    AccessApplication = apps.get_model("dsa40_applications", "AccessApplication")
    numbers = {}
    for application in AccessApplication.objects.order_by(
        "access_case_id", "created_at", "pk"
    ):
        numbers[application.access_case_id] = (
            numbers.get(application.access_case_id, 0) + 1
        )
        application.version = numbers[application.access_case_id]
        application.save(update_fields=["version"])
    AccessCase = apps.get_model("dsa40_applications", "AccessCase")
    for case_id, last in numbers.items():
        AccessCase.objects.filter(pk=case_id).update(last_application_version=last)


class Migration(migrations.Migration):
    dependencies = [
        ("dsa40_applications", "0005_communication_message_withheld"),
    ]

    operations = [
        migrations.AddField(
            model_name="accesscase",
            name="last_application_version",
            field=models.PositiveIntegerField(default=0, editable=False),
        ),
        migrations.AddField(
            model_name="accessapplication",
            name="version",
            field=models.PositiveIntegerField(default=1, editable=False),
            preserve_default=False,
        ),
        migrations.RunPython(number_versions, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="accessapplication",
            constraint=models.UniqueConstraint(
                fields=("access_case", "version"),
                name="unique_application_version_per_case",
            ),
        ),
    ]
