"""System checks: run by runserver, migrate (also in CI) and every manage.py command."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from auditlog.registry import auditlog
from django.apps import apps
from django.conf import settings
from django.contrib import admin
from django.contrib.admin.utils import NotRelationField, get_fields_from_path
from django.core.checks import Error, Tags, register
from django.core.exceptions import FieldDoesNotExist

from idat.core.audit import OwnerAccessLogMixin

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from django.apps import AppConfig
    from django.core.checks import CheckMessage
    from django.db.models import Model


def _label(model: type[Model]) -> str:
    return model._meta.label  # noqa: SLF001


def _get_model(label: str) -> type[Model] | None:
    """The model for an "app_label.ModelName" label, or None if there is none."""
    try:
        return apps.get_model(label)
    except LookupError, ValueError:
        return None


def _unknown_model(label: str, setting: str) -> CheckMessage:
    return Error(f"{setting} lists unknown model {label!r}.", id="idat.A001")


def _check_field_config(
    model: type[Model], entry: Mapping[str, Any]
) -> list[CheckMessage]:
    """Every field named in the entry's field options exists on the model."""
    names = {field.name for field in model._meta.get_fields()}  # noqa: SLF001
    return [
        Error(
            f"AUDITLOG_INCLUDE_TRACKING_MODELS: {_label(model)} has no field "
            f"{field!r} ({key}).",
            id="idat.A002",
        )
        for key in ("exclude_fields", "mask_fields", "m2m_fields")
        for field in entry.get(key, [])
        if field not in names
    ]


def _check_unlisted_models(untracked: set[str]) -> list[CheckMessage]:
    """Every idat model is audited or deliberately untracked."""
    return [
        Error(
            f"{_label(model)} is not audited.",
            hint="Add it to AUDITLOG_INCLUDE_TRACKING_MODELS, or to "
            "AUDITLOG_UNTRACKED_MODELS if it should not be.",
            obj=model,
            id="idat.A003",
        )
        for model in apps.get_models()
        if model.__module__.startswith("idat.")
        and not auditlog.contains(model)
        and _label(model) not in untracked
    ]


@register(Tags.models)
def check_auditlog_registration(
    app_configs: Iterable[AppConfig] | None, **kwargs: object
) -> list[CheckMessage]:
    """Keeps AUDITLOG_INCLUDE_TRACKING_MODELS in sync with the models.

    Auditlog silently skips an unknown model label or field name, and a new model
    is not audited until it is listed.
    """
    errors: list[CheckMessage] = []

    for entry in settings.AUDITLOG_INCLUDE_TRACKING_MODELS:
        label = entry if isinstance(entry, str) else entry["model"]
        model = _get_model(label)
        if model is None:
            errors.append(_unknown_model(label, "AUDITLOG_INCLUDE_TRACKING_MODELS"))
        elif isinstance(entry, dict):
            errors += _check_field_config(model, entry)

    errors += [
        _unknown_model(label, "AUDITLOG_UNTRACKED_MODELS")
        for label in settings.AUDITLOG_UNTRACKED_MODELS
        if _get_model(label) is None
    ]
    errors += _check_unlisted_models(set(settings.AUDITLOG_UNTRACKED_MODELS))
    return errors


@register(Tags.admin)
def check_owner_lookups(
    app_configs: Iterable[AppConfig] | None, **kwargs: object
) -> list[CheckMessage]:
    """Checks that classes using OwnerAccessLogMixin have a valid owner_lookup.

    Ensures that owner_lookup is a path of forward foreign keys ending at the
    user model (else opening one of their objects fails)."""
    user_model = apps.get_model(settings.AUTH_USER_MODEL)
    errors: list[CheckMessage] = []
    for model in apps.get_models():
        if not admin.site.is_registered(model):
            continue
        model_admin = admin.site.get_model_admin(model)
        if not isinstance(model_admin, OwnerAccessLogMixin):
            continue
        try:
            fields = get_fields_from_path(model, model_admin.owner_lookup)
            # concrete: forward relations only, which owner_id can follow
            valid = fields[-1].related_model is user_model and all(
                field.concrete for field in fields
            )
        except AttributeError, FieldDoesNotExist, NotRelationField:
            valid = False
        if not valid:
            errors.append(
                Error(
                    f"{type(model_admin).__name__}.owner_lookup must be a path of "
                    'forward foreign keys to the user, e.g. "project__owner".',
                    obj=model_admin,
                    id="idat.A004",
                )
            )
    return errors
