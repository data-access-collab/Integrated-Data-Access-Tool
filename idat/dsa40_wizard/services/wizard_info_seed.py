"""Seed the help panel's tips (WizardInfo) from the mapping editor's export.

The fixture is mappings/export/seed/wizard_infos.json (export_idat.py
wizard_infos_export): a list of records with WizardInfo's fields, targets by key, not
pk:

    {"key": "sysrisk-how-specific",          # optional, see below
     "presentation": "card" | "accordion",
     "kind": "requirement" | "pitfall" | "tip" | "community",   # cards; optional
     "tone": "info" | …,                     # optional for cards with a kind
     "title": "…", "body": "<help markup>",
     "source": "Source: Art. 40(12) DSA", "url": "https://…",   # optional
     "order": 0,
     "steps": […], "sections": […],          # WizardStep / QuestionCategory values
     "dsa_questions": ["research-sysrisk"],  # DSAQuestion.key
     "vlopse_questions": ["A1"],             # VLOPSEQuestion.key
     "platform": "tiktok",                   # scope: a VLOPSE slug, or a provider
                                             # slug (all its VLOPSEs); "" = every
     "suggested": false}                     # an editor draft nobody accepted yet

Records are matched by key: existing tips are updated, new ones created, and imported
tips (those with a key) missing from the fixture are deleted. Tips made in the admin
have no key and are never touched. A record without a key gets one from its
presentation, title and body, so it keeps its tip as long as those don't change.

Drafts ("suggested") are skipped unless include_suggested. Unknown question keys
drop that target (a warning); an unknown platform skips the record, since showing it
for every platform would be wrong. Everything else invalid raises ValidationError, and
nothing is saved.

Used by `manage.py load_wizard_infos`.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.text import slugify

from idat.dsa40_form_handler.models import DSAQuestion, VLOPSEQuestion
from idat.dsa40_wizard.models import WizardInfo
from idat.vlopse.models import Provider, Vlopse

WIZARD_INFOS_FIXTURE = Path(__file__).parent.parent / "fixtures" / "wizard_infos.json"

# record fields set on the WizardInfo as they are
PLAIN_FIELDS = ["presentation", "title", "body", "source", "url", "order"]
KNOWN_FIELDS = {
    *PLAIN_FIELDS,
    "key",
    "kind",
    "tone",
    "steps",
    "sections",
    "dsa_questions",
    "vlopse_questions",
    "platform",
    "suggested",
}


@dataclass
class SeedResult:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    skipped_suggested: int = 0
    warnings: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return (
            f"Wizard infos: {self.created} created, {self.updated} updated, "
            f"{self.deleted} deleted, {self.skipped_suggested} drafts skipped."
        )


def load_fixture(path: Path = WIZARD_INFOS_FIXTURE) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def record_key(record: dict[str, Any]) -> str:
    """The record's key, else one made from its presentation, title and body."""
    if record.get("key"):
        return record["key"]
    text = "\n".join(
        [
            record.get("presentation", ""),
            record.get("title", ""),
            record.get("body", ""),
        ]
    )
    digest = hashlib.sha1(text.encode(), usedforsecurity=False).hexdigest()[:8]
    stem = slugify(record.get("title", ""))[:60].strip("-") or "tip"
    return f"{stem}-{digest}"


def platform_scope(slug: str) -> list[Vlopse] | None:
    """The VLOPSEs of a platform slug: the VLOPSE with it, else all of the provider
    with it; [] for "" (every platform), None if the slug is unknown."""
    if not slug:
        return []
    if vlopse := Vlopse.objects.filter(slug=slug).first():
        return [vlopse]
    if provider := Provider.objects.filter(slug=slug).first():
        return list(provider.vlopses.all())
    return None


@transaction.atomic
def seed_wizard_infos(
    records: list[dict[str, Any]], *, include_suggested: bool = False
) -> SeedResult:
    """Upsert the records' tips and delete the imported tips they don't list, all or
    nothing. Raises ValidationError on an invalid record."""
    result = SeedResult()
    dsa_questions = dict(DSAQuestion.objects.values_list("key", "pk"))
    vlopse_questions = dict(VLOPSEQuestion.objects.values_list("key", "pk"))
    seen: set[str] = set()

    for i, record in enumerate(records):
        key = record_key(record)
        label = f"wizard info {key!r} (#{i})"
        if unknown := record.keys() - KNOWN_FIELDS:
            msg = f"{label}: unknown fields {', '.join(sorted(unknown))}."
            raise ValidationError(msg)
        if record.get("suggested") and not include_suggested:
            result.skipped_suggested += 1
            continue
        if key in seen:
            msg = f"{label}: duplicate key."
            raise ValidationError(msg)
        seen.add(key)

        scope = platform_scope(record.get("platform", ""))
        if scope is None:
            result.warnings.append(
                f"{label}: unknown platform {record['platform']!r}; skipped."
            )
            continue

        info = WizardInfo.objects.filter(key=key).first()
        created = info is None
        if created:
            info = WizardInfo(key=key)
        _set_fields(info, record)
        try:
            info.full_clean(validate_unique=False)
        except ValidationError as e:
            msg = f"{label}: {e.message_dict}"
            raise ValidationError(msg) from e
        info.save()

        info.dsa_questions.set(
            _resolve(record, "dsa_questions", dsa_questions, label, result)
        )
        info.vlopse_questions.set(
            _resolve(record, "vlopse_questions", vlopse_questions, label, result)
        )
        info.vlopses.set(scope)
        if not (
            info.steps
            or info.sections
            or info.dsa_questions.exists()
            or info.vlopse_questions.exists()
        ):
            result.warnings.append(f"{label}: no target left; shown nowhere.")
        result.created += created
        result.updated += not created

    # delete() counts the link rows too: count the tips only
    _, deleted = WizardInfo.objects.exclude(key=None).exclude(key__in=seen).delete()
    result.deleted = deleted.get(WizardInfo._meta.label, 0)  # noqa: SLF001
    return result


def _set_fields(info: WizardInfo, record: dict[str, Any]) -> None:
    for name in PLAIN_FIELDS:
        default = WizardInfo._meta.get_field(name).get_default()  # noqa: SLF001
        setattr(info, name, record.get(name, default))
    info.steps = record.get("steps", [])
    info.sections = record.get("sections", [])
    is_card = info.presentation == WizardInfo.Presentation.CARD
    info.kind = record.get("kind", "") if is_card else ""
    # a card's colour: the record's, else its kind's
    info.tone = (
        (record.get("tone") or WizardInfo.KIND_TONES.get(info.kind, ""))
        if is_card
        else ""
    )


def _resolve(
    record: dict[str, Any],
    target: str,
    pks: dict[str, int],
    label: str,
    result: SeedResult,
) -> list[int]:
    """The pks of the record's question keys; unknown keys are dropped with a
    warning."""
    keys = record.get(target, [])
    if unknown := [k for k in keys if k not in pks]:
        result.warnings.append(f"{label}: unknown {target} {', '.join(unknown)}.")
    return [pks[k] for k in keys if k in pks]
