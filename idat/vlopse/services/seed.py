"""Seed the providers and VLOPSEs from fixtures/vlopses.json.

The fixture is {"providers": [...], "vlopses": [...]}, each entry a slug and the
model's fields; a VLOPSE names its provider by slug. Entries are matched by slug,
else by exact name: existing ones are updated, new ones created. Nothing is deleted
(applications protect their VLOPSE): a VLOPSE missing from the fixture is deactivated
instead, and reactivated when it comes back.

Used by `manage.py load_vlopses`. Migrations don't use it: they would break when it
changes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from idat.vlopse.models import Provider, Vlopse

VLOPSES_FIXTURE = Path(__file__).parent.parent / "fixtures" / "vlopses.json"

# Slugs of the fake VLOPSEs for development and tests, loaded from the form
# handler's fixtures (loaddata mastodon): never deactivated, though not in the seed.
TEST_VLOPSES = ["mastodon", "myspace"]


@dataclass
class SeedResult:
    created: int = 0
    updated: int = 0
    deactivated: int = 0

    def __str__(self) -> str:
        return (
            f"VLOPSEs: {self.created} created, {self.updated} updated, "
            f"{self.deactivated} deactivated."
        )


def load_fixture(path: Path = VLOPSES_FIXTURE) -> dict[str, list[dict[str, Any]]]:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@transaction.atomic
def seed_vlopses(data: dict) -> SeedResult:
    """Upsert the fixture's providers and VLOPSEs and deactivate the VLOPSEs it
    doesn't list, all or nothing. Raises ValidationError on an invalid entry."""
    providers = {
        entry["slug"]: _upsert(Provider, entry)[0] for entry in data["providers"]
    }

    result = SeedResult()
    for entry in data["vlopses"]:
        provider_slug = entry.get("provider")
        if provider_slug not in providers:
            msg = f"{entry['slug']}: unknown provider {provider_slug!r}."
            raise ValidationError(msg)
        _, created = _upsert(
            Vlopse,
            {**entry, "provider": providers[provider_slug], "active": True},
        )
        result.created += created
        result.updated += not created

    result.deactivated = (
        Vlopse.objects.filter(active=True)
        .exclude(slug__in=[entry["slug"] for entry in data["vlopses"]])
        .exclude(slug__in=TEST_VLOPSES)
        .update(active=False)
    )
    return result


def _upsert(
    model: type[Provider | Vlopse], entry: dict[str, Any]
) -> tuple[Provider | Vlopse, bool]:
    """Create or update the object with the entry's slug, else the one with its name,
    from its fields, validated with full_clean (choices, URLs, the logo allowlist).
    Returns (object, created)."""
    slug = entry["slug"]
    label = f"{model.__name__} {slug!r}"
    fields = {f.name for f in model._meta.fields}  # noqa: SLF001
    if unknown := entry.keys() - fields:
        msg = f"{label}: unknown fields {', '.join(sorted(unknown))}."
        raise ValidationError(msg)

    obj = (
        model.objects.filter(slug=slug).first()
        or model.objects.filter(name=entry.get("name")).first()
    )
    created = obj is None
    if created:
        obj = model()
    for field, value in entry.items():
        setattr(obj, field, value)
    try:
        obj.full_clean()
    except ValidationError as e:
        msg = f"{label}: {e.message_dict}"
        raise ValidationError(msg) from e
    obj.save()
    return obj, created
