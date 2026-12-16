"""Upsert the MAIN (DSA) questions from the mapper's export.

fixtures/dsa_questions.json is written by `mappings/tools/export_idat.py --install`
(seed/0002_initial_data_dsa_questions.json): one entry per question, {id, text_en,
category, type, help_text?, options?, show_when?, when_hidden?, list?, validation?,
placeholder?}. A text or long_text question keeps its character limits
(validation {min_chars, max_chars}) and placeholder in a Text config. Questions are
matched by key: existing ones are updated, new ones created, none deleted (answers in
stored drafts may still refer to them).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from idat.dsa40_form_handler.form_field_types import ShowWhen, config_adapter

DSA_QUESTIONS_FIXTURE = Path(__file__).parent.parent / "fixtures" / "dsa_questions.json"


def text_config(entry: dict[str, Any]) -> dict[str, Any] | None:
    """The Text config (form_field_types.Text) of a text or long_text entry, or None
    when it has neither limits nor a placeholder."""
    validation = entry.get("validation") or {}
    config: dict[str, Any] = {}
    if validation.get("min_chars"):
        config["min_length"] = validation["min_chars"]
    if validation.get("max_chars"):
        config["max_length"] = validation["max_chars"]
    if (entry.get("placeholder") or "").strip():
        config["placeholder"] = entry["placeholder"].strip()
    return {"type": entry["type"], **config} if config else None


def question_fields(entry: dict[str, Any]) -> dict[str, Any]:
    """The DSAQuestion fields of one seed entry; raises on an invalid config or
    show_when."""
    input_type = entry["type"]
    config = None
    if input_type == "list":
        config = entry["list"]
    elif input_type in {"text", "long_text"}:
        config = text_config(entry)
    elif entry.get("options"):
        # a multi-select is a Selection with multiple=True (form_field_types)
        config = {
            "type": "selection",
            "options": entry["options"],
            "multiple": input_type == "multi_select",
        }
    if config is not None:
        config_adapter.validate_python(config)
    show_when = entry.get("show_when")
    if show_when:
        ShowWhen.from_json(show_when)
    return {
        "text": entry["text_en"],
        "help_text": entry.get("help_text", ""),
        "category": entry["category"],
        "input_type": input_type,
        "config": config or {},
        "show_when": show_when or None,
        "when_hidden": entry.get("when_hidden", "") if show_when else "",
    }


def load_entries(path: Path = DSA_QUESTIONS_FIXTURE) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def upsert_dsa_questions(model, entries: list[dict[str, Any]]) -> tuple[int, int]:  # noqa: ANN001
    """Create or update a DSAQuestion (`model`) per entry.
    Returns (created, updated)."""
    created = updated = 0
    for entry in entries:
        _, was_created = model.objects.update_or_create(
            key=entry["id"], defaults=question_fields(entry)
        )
        created += was_created
        updated += not was_created
    return created, updated
