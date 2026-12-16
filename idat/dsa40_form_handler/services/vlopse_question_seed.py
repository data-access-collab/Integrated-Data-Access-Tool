"""Reseed the platform (VLOPSE) questions from the mapper's export.

fixtures/vlopse_questions/<platform>.json is written by
`mappings/tools/export_idat.py --install` (seed/0003_initial_data_vlopse_questions/):
one file per platform idat has (file name: the Vlopse slug, like fixtures/vlopses/),
one entry per question in the format of data migration 0003
({id, Question, Type, Required, Options, Details, category, Constraints?, …}).

A platform's questions are replaced by its file, matched by key: existing ones are
updated, new ones created, and those no longer in the file deleted. The mapper
renumbers keys when a form changes (Meta's M13 was the organisation type, is now its
country), so a key's answers would silently belong to another question: reseeding
refuses (SeedConflictError) while a deleted question, or one whose text changes, has
answers. Platforms without a file, or without a Vlopse, are left alone.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from idat.dsa40_form_handler.form_field_types import config_adapter

logger = logging.getLogger(__name__)

VLOPSE_QUESTIONS_DIR = Path(__file__).parent.parent / "fixtures" / "vlopse_questions"

# Options that stand for a country list (the wizard's country select)
COUNTRY_LISTS = ("<COUNTRY_LIST>",)
# A single option the platform shows as a checkbox to tick
CONSENTS = {"i agree", "i understand"}

TYPES = {
    "free form": "text",
    "selection": "selection",
    "multi-select": "multi_select",
    "file upload": "file_upload",
    "date-select": "date_select",
}


class SeedConflictError(Exception):
    """Reseeding would detach answers from their question."""


def split_options(options: str) -> list[str]:
    """ "A; B; C;" -> [A, B, C]; without semicolons, split on commas."""
    parts = [o.strip() for o in options.split(";")]
    if len(parts) == 1:
        parts = [o.strip() for o in options.split(",")]
    return [o for o in parts if o]


def is_country_list(options: str) -> bool:
    """[EU Countries], [Global Countries], [EEA Countries: …]; …, <COUNTRY_LIST>."""
    first = options.split(";", maxsplit=1)[0].strip()
    return first in COUNTRY_LISTS or (
        first.startswith("[") and "countries" in first.lower()
    )


def text_config(entry: dict[str, Any]) -> dict[str, Any]:
    """The Text config of a text question: the most characters the platform accepts
    (Constraints {max_chars}), which the wizard shows for the MAIN question it
    takes; {} without one."""
    max_chars = (entry.get("Constraints") or {}).get("max_chars")
    if not isinstance(max_chars, int) or max_chars < 1:
        return {}
    return {"type": "text", "max_length": max_chars}


def input_fields(entry: dict[str, Any]) -> dict[str, Any]:
    """input_type and config of one seed entry.

    A selection without options (or with a single option that is no consent) is
    asked as text: the mapper has not recorded its options yet.
    """
    kind = entry["Type"]
    if kind not in TYPES:
        msg = f"{entry['id']}: unknown type {kind!r}"
        raise ValueError(msg)
    input_type = TYPES[kind]
    if input_type == "text":
        return {"input_type": input_type, "config": text_config(entry)}
    if input_type not in {"selection", "multi_select"}:
        return {"input_type": input_type, "config": {}}

    options = (entry.get("Options") or "").strip()
    if options == "[Date]":
        return {"input_type": "date_select", "config": {}}
    if is_country_list(options):
        return {"input_type": "iso-3166-1", "config": {"type": "iso-3166-1"}}
    choices = split_options(options)
    if len(choices) == 1 and choices[0].lower() in CONSENTS:
        choices = ["Yes", "No"]
    if len(choices) < 2:  # noqa: PLR2004
        logger.info("%s: selection without options, asked as text", entry["id"])
        return {"input_type": "text", "config": {}}
    config = {
        "type": "selection",
        "options": choices,
        "multiple": input_type == "multi_select",
    }
    config_adapter.validate_python(config)
    return {"input_type": input_type, "config": config}


def question_fields(entry: dict[str, Any]) -> dict[str, Any]:
    """The VLOPSEQuestion fields of one seed entry (without vlopse); raises
    ValueError on an unknown type."""
    return {
        "text": entry["Question"],
        "details": entry.get("Details") or "",
        "category": entry.get("category") or "",
        # "N/A": a fixed value the platform sets (as data migration 0003)
        "required": str(entry.get("Required", "TRUE")).upper() != "FALSE",
        **input_fields(entry),
    }


def load_files(directory: Path = VLOPSE_QUESTIONS_DIR) -> dict[str, list[dict]]:
    """{file name without .json: entries}, by file name."""
    files = {}
    for path in sorted(directory.glob("*.json")):
        with path.open(encoding="utf-8") as f:
            files[path.stem] = json.load(f)
    return files


@dataclass
class ReseedResult:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    skipped: list[str] = field(default_factory=list)  # files without a Vlopse

    def __str__(self) -> str:
        text = (
            f"{self.created} platform questions created, {self.updated} updated, "
            f"{self.deleted} deleted"
        )
        if self.skipped:
            text += f"; no platform for {', '.join(self.skipped)}"
        return text


def reseed_vlopse_questions(
    vlopse_model,  # noqa: ANN001
    question_model,  # noqa: ANN001
    answer_model,  # noqa: ANN001
    files: dict[str, list[dict]],
) -> ReseedResult:
    """Replace each platform's questions by its file's (see module docstring), the
    file matched to a Vlopse by its slug. Checks every platform before changing any;
    raises SeedConflictError, ValueError (unknown type) or a pydantic ValidationError
    (invalid options)."""
    result = ReseedResult()
    plan = []
    conflicts = []
    for vlopse_slug, entries in files.items():
        vlopse = vlopse_model.objects.filter(slug=vlopse_slug).first()
        if vlopse is None:
            result.skipped.append(vlopse_slug)
            continue
        wanted = {e["id"]: question_fields(e) for e in entries}
        existing = {q.key: q for q in question_model.objects.filter(vlopse=vlopse)}
        # a key of another platform would move to this one
        taken = question_model.objects.filter(key__in=wanted).exclude(vlopse=vlopse)
        conflicts += [f"{q.key} belongs to another platform" for q in taken]
        removed = existing.keys() - wanted.keys()
        retexted = {
            k
            for k in existing.keys() & wanted.keys()
            if existing[k].text != wanted[k]["text"]
        }
        answered = set(
            answer_model.objects.filter(
                question__vlopse=vlopse, question__key__in=removed | retexted
            ).values_list("question__key", flat=True)
        )
        conflicts += [
            f"{vlopse.name} {key} has answers and is "
            + ("removed" if key in removed else "asked differently")
            for key in sorted(answered)
        ]
        plan.append((vlopse, wanted, existing, removed))
    if conflicts:
        raise SeedConflictError("; ".join(conflicts))

    for vlopse, wanted, existing, removed in plan:
        for key, fields in wanted.items():
            if key in existing:
                question = existing[key]
                for attr, value in fields.items():
                    setattr(question, attr, value)
                question.save()
                result.updated += 1
            else:
                question_model.objects.create(key=key, vlopse=vlopse, **fields)
                result.created += 1
        question_model.objects.filter(vlopse=vlopse, key__in=removed).delete()
        result.deleted += len(removed)
    return result
