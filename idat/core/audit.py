"""Helpers for django-auditlog (configured in config.settings.base, AUDITLOG_*)."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from auditlog.models import LogEntry

if TYPE_CHECKING:
    from django.db.models import Model
    from django.http import HttpRequest


def redact(value: str) -> str:
    """Mask a tracked field completely.

    auditlog's default mask keeps the second half of the value visible; this
    keeps only the fact that it changed.
    """
    return "[redacted]" if value and value != "None" else ""


def owner_id(obj: Model, owner_lookup: str) -> int:
    """Follows an ORM path such as "project__owner" from ``obj`` to the owner's id."""
    *path, last = owner_lookup.split("__")
    for name in path:
        obj = getattr(obj, name)
    return getattr(obj, f"{last}_id")


def log_foreign_access(request: HttpRequest, obj: Model, owner_lookup: str) -> None:
    """Logs an ``access`` entry when the signed-in user opens ``obj`` and someone
    else owns it (``owner_lookup`` leads to the owner). Opening your own objects is
    not logged. AuditlogMiddleware adds the actor (the signed-in user)
    and the correlation id (cid)."""
    owner = owner_id(obj, owner_lookup)
    if owner == request.user.pk:
        return
    match = request.resolver_match
    LogEntry.objects.log_create(
        obj,
        action=LogEntry.Action.ACCESS,
        force_log=True,
        additional_data={
            "owner": owner,
            "view": match.view_name if match else "",
            "path": request.get_full_path(),
        },
    )


class OwnerAccessLogMixin:
    """ModelAdmin mixin: writes an ``access`` audit entry when staff open an object
    someone else owns in the admin (change, delete and history pages; see
    log_foreign_access).

    Attributes:
        owner_lookup: the ORM path from the admin's model to the owner, e.g.
            "access_case__project__owner".
    """

    owner_lookup: ClassVar[str]

    def get_object(
        self, request: HttpRequest, object_id: str, from_field: str | None = None
    ) -> Model | None:
        obj = super().get_object(request, object_id, from_field)
        if obj is not None:
            log_foreign_access(request, obj, self.owner_lookup)
        return obj
