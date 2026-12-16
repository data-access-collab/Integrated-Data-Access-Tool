"""Providers, and a slug, provider, EU entity and active flag per VLOPSE; the
application link may be an email address.

Every existing VLOPSE gets a unique slug (assign_slugs), whatever is in the table.
Providers, EU entities and the VLOPSEs themselves come from `manage.py load_vlopses`,
which matches by slug: run it after migrating.

The backfill only writes slug, which queues no foreign key checks, so the slug can be
made required right after it in the same transaction.
"""

import django.db.models.deletion
from django.db import migrations, models
from django.utils.text import slugify

import idat.vlopse.models

# Existing VLOPSEs that are a service of the seed under another name: load_vlopses
# renames them in place, so they keep their questions, mapping and applications
RENAMED = {"Apple": "app-store", "Snap": "snapchat"}
SLUG_LENGTH = 50  # SlugField's max_length


def assign_slugs(names):
    """{name: slug} for the existing VLOPSEs, all slugs unique: Apple and Snap get the
    slug of their service unless a VLOPSE has its name, any other its slugified name,
    numbered when taken ("booking-2")."""
    names = set(names)
    slugs = {}
    taken = set()
    for name in sorted(names, key=lambda n: (n in RENAMED, n)):  # Apple, Snap last
        renamed = RENAMED.get(name)
        base = renamed if renamed and renamed not in taken else slugify(name)
        base = base[: SLUG_LENGTH - 4] or "vlopse"
        slug, n = base, 2
        while slug in taken:
            slug, n = f"{base}-{n}", n + 1
        slugs[name] = slug
        taken.add(slug)
    return slugs


def add_slugs(apps, schema_editor):
    Vlopse = apps.get_model("vlopse", "Vlopse")
    vlopses = list(Vlopse.objects.all())
    slugs = assign_slugs(v.name for v in vlopses)
    for vlopse in vlopses:
        vlopse.slug = slugs[vlopse.name]
        vlopse.save(update_fields=["slug"])


class Migration(migrations.Migration):
    dependencies = [
        ("vlopse", "0003_platform_metadata"),
    ]

    operations = [
        migrations.CreateModel(
            name='Provider',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('slug', models.SlugField(unique=True)),
                ('name', models.CharField(help_text='e.g. "TikTok (ByteDance)"', max_length=255, unique=True, verbose_name='Name')),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.RemoveField(
            model_name='vlopse',
            name='operator',
        ),
        migrations.AddField(
            model_name='vlopse',
            name='active',
            field=models.BooleanField(default=True, help_text='Only active VLOPSEs can be chosen in the wizard. load_vlopses deactivates those no longer in its fixture.', verbose_name='Active'),
        ),
        migrations.AddField(
            model_name='vlopse',
            name='eu_entity',
            field=models.CharField(blank=True, help_text='Legal entity running the service in the EU, e.g. "Google Ireland Ltd.". Shown in the platform picker.', max_length=255, verbose_name='EU entity'),
        ),
        migrations.AddField(
            model_name='vlopse',
            name='slug',
            field=models.SlugField(null=True, unique=True),
        ),
        migrations.AlterField(
            model_name='vlopse',
            name='application_link',
            field=models.CharField(blank=True, help_text="The application form's URL, or the email address to apply to.", max_length=500, validators=[idat.vlopse.models.validate_application_link]),
        ),
        migrations.AddField(
            model_name='vlopse',
            name='provider',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='vlopses', to='vlopse.provider', verbose_name='Provider'),
        ),
        migrations.RunPython(add_slugs, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="vlopse",
            name="slug",
            field=models.SlugField(unique=True),
        ),
    ]
