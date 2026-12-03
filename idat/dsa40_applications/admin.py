from __future__ import annotations

from typing import ClassVar

from django.contrib import admin

from idat.core.audit import IdatAuditlogMixin, OwnerAccessLogMixin
from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    Communication,
)
from idat.dsa40_applications.service import SHARING_FIELDS


class AccessApplicationInline(admin.TabularInline):
    model = AccessApplication
    extra = 0
    readonly_fields = ["created_at"]

    def has_add_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False

    def has_change_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False


@admin.register(AccessCase)
class AccessCaseAdmin(OwnerAccessLogMixin, IdatAuditlogMixin, admin.ModelAdmin):
    owner_lookup = "project__owner"
    auditlog_field_filters: ClassVar = {
        "sharing": ("Only sharing settings", SHARING_FIELDS)
    }

    list_display = ["case", "project", "vlopse", "case_state"]
    list_filter = ["vlopse"]
    list_select_related = ["project", "vlopse"]
    search_fields = ["project__title"]
    readonly_fields = ["created_at", "updated_at"]
    inlines = [AccessApplicationInline]

    @admin.display(description="Case", ordering="pk")
    def case(self, obj: AccessCase) -> str:
        return f"Case {obj.pk}"

    @admin.display(description="Case state")
    def case_state(self, obj: AccessCase) -> str:
        return obj.case_state.label


class CommunicationInline(admin.StackedInline):
    model = Communication
    extra = 0
    readonly_fields = ["created_at", "updated_at"]


@admin.register(CaseEvent)
class CaseEventAdmin(OwnerAccessLogMixin, admin.ModelAdmin):
    owner_lookup = "access_case__project__owner"
    list_display = [
        "id",
        "event_date",
        "state",
        "access_case",
        "project",
        "access_application",
    ]
    list_filter = ["state", "event_date"]
    list_select_related = [
        "access_case__vlopse",
        "access_case__project",
        "access_application__access_case__vlopse",
    ]
    search_fields = ["access_case__vlopse__name", "access_case__project__title"]
    raw_id_fields = ["access_case", "access_application"]
    date_hierarchy = "event_date"
    readonly_fields = ["created_at", "updated_at"]
    inlines = [CommunicationInline]

    @admin.display(description="Project", ordering="access_case__project")
    def project(self, obj: CaseEvent) -> str:
        name = str(obj.access_case.project)
        max_len = 25
        if len(name) > max_len:
            return name[:max_len] + "..."
        return name


@admin.register(Communication)
class CommunicationAdmin(OwnerAccessLogMixin, admin.ModelAdmin):
    owner_lookup = "event__access_case__project__owner"
    list_display = [
        "id",
        "message_type",
        "message_direction",
        "event",
        "case",
        "project",
        "message_withheld",
        "created_at",
    ]
    list_filter = ["message_direction", "message_type", "message_withheld"]
    list_select_related = ["event__access_case__vlopse", "event__access_case__project"]
    search_fields = ["event__access_case__vlopse__name"]
    raw_id_fields = ["event"]
    readonly_fields = ["created_at", "updated_at"]

    @admin.display(description="Access case", ordering="event__access_case")
    def case(self, obj: Communication) -> str:
        return str(obj.event.access_case)

    @admin.display(description="Project", ordering="event__access_case__project")
    def project(self, obj: Communication) -> str:
        name = str(obj.event.access_case.project)
        max_len = 25
        if len(name) > max_len:
            return name[:max_len] + "..."
        return name
