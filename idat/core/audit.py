"""Helpers for django-auditlog (configured in config.settings.base, AUDITLOG_*)."""

from __future__ import annotations

import csv
from typing import TYPE_CHECKING, ClassVar
from urllib.parse import unquote

from auditlog import get_logentry_model
from auditlog.mixins import AuditlogHistoryAdminMixin
from auditlog.models import LogEntry
from auditlog.render import get_field_verbose_name
from django.contrib.admin.views.main import PAGE_VAR
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.template.response import TemplateResponse
from django.utils import timezone
from django.utils.text import capfirst
from django.utils.timezone import localtime

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from django.db.models import Model, QuerySet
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


class IdatAuditlogMixin(AuditlogHistoryAdminMixin):
    """ModelAdmin mixin: Extends auditlog's *Audit log* column and history page
    (AuditlogHistoryAdminMixin, django-auditlog 3.4) with field filters, a CSV
    download of the entries shown and an *Audit log* button on the change form.

    Attributes:
        auditlog_field_filters: ``{key: (label, fields)}``. ``?only=<key>`` keeps
            the entries that changed one of ``fields`` and limits the CSV rows to
            them; each filter gets a link on the history page.

    Note:
        The history view replaces auditlog's: check its context against auditlog's
        view on upgrades.
    """

    show_auditlog_history_link = True
    auditlog_history_template = "admin/auditlog/history.html"

    # adds an "Audit log" button next to "History"; an admin with its own change
    # form template extends this one:
    change_form_template = "admin/auditlog/change_form.html"
    auditlog_field_filters: ClassVar[dict[str, tuple[str, Sequence[str]]]] = {}

    def auditlog_history_view(
        self,
        request: HttpRequest,
        object_id: str,
        extra_context: dict | None = None,
    ) -> HttpResponse:
        obj = self.get_object(request, unquote(object_id))
        if obj is None:
            raise Http404
        if not self.has_view_permission(request, obj):
            raise PermissionDenied

        active = request.GET.get("only")
        if active not in self.auditlog_field_filters:
            active = None
        fields = self.auditlog_field_filters[active][1] if active else None
        entries = (
            get_logentry_model()
            .objects.get_for_object(obj)
            .select_related("actor")
            .order_by("-timestamp")
        )
        if fields is not None:
            entries = entries.filter(changes__has_any_keys=list(fields))
        if request.GET.get("format") == "csv":
            v = timezone.now().strftime("%Y%m%d-%H%M%S")
            return auditlog_csv(
                entries,
                filename=f"{self.opts.model_name}-{obj.pk}_audit-log_{v}.csv",
                fields=fields,
            )

        paginator = self.get_paginator(request, entries, self.auditlog_history_per_page)
        page_obj = paginator.get_page(request.GET.get(PAGE_VAR, 1))
        context = {
            **self.admin_site.each_context(request),
            "title": f"Audit log: {obj}",
            "module_name": str(capfirst(self.opts.verbose_name_plural)),
            "page_range": paginator.get_elided_page_range(page_obj.number),
            "page_var": PAGE_VAR,
            "pagination_required": paginator.count > self.auditlog_history_per_page,
            "object": obj,
            "opts": self.opts,
            "log_entries": page_obj,
            "field_filters": [
                (key, label) for key, (label, _) in self.auditlog_field_filters.items()
            ],
            "active_filter": active,
            **(extra_context or {}),
        }
        return TemplateResponse(request, self.auditlog_history_template, context)


def auditlog_csv(
    entries: QuerySet, *, filename: str, fields: Iterable[str] | None = None
) -> HttpResponse:
    """The log entries as CSV, one row per changed field (an entry without field
    changes, e.g. an access, gets one row). ``fields`` limits the rows to those
    fields. Values are the stored ones, not shortened for display."""
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(["Time", "Actor", "Action", "Field", "Old value", "New value"])
    for entry in entries:
        meta = [
            localtime(entry.timestamp).isoformat(),
            str(entry.actor or "system"),
            entry.get_action_display(),
        ]
        changes = {
            name: values
            for name, values in entry.changes_dict.items()
            if fields is None or name in fields
        }
        if not changes:
            writer.writerow([*meta, "", "", ""])
        for name, values in changes.items():
            if isinstance(values, list | tuple) and len(values) == 2:  # noqa: PLR2004
                old, new = values
            else:  # e.g. a many-to-many change
                old, new = "", values
            writer.writerow([*meta, get_field_verbose_name(entry, name), old, new])
    return response
