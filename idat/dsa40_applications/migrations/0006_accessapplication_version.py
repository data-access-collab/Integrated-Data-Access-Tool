from django.db import migrations, models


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
        migrations.AddConstraint(
            model_name="accessapplication",
            constraint=models.UniqueConstraint(
                fields=("access_case", "version"),
                name="unique_application_version_per_case",
            ),
        ),
    ]
