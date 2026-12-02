from __future__ import annotations

from typing import TYPE_CHECKING

from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html

from idat.legal.models import (
    LegalDocument,
    LegalDocumentVersion,
    TermsAcceptance,
)

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from django.http import HttpRequest, HttpResponse


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    """The three documents come from a migration; only their titles are edited here."""

    list_display = ["title", "kind", "current"]
    readonly_fields = ["kind", "current", "versions_link"]
    fields = ["kind", "title", "current", "versions_link"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: LegalDocument | None = None
    ) -> bool:
        return False

    @admin.display(description="In effect")
    def current(self, obj: LegalDocument) -> str:
        version = obj.current_version()
        return f"Version {version.number}" if version else "-"

    @admin.display(description="Versions")
    def versions_link(self, obj: LegalDocument) -> str:
        url = reverse("admin:legal_legaldocumentversion_changelist")
        return format_html(
            '<a href="{}?document__id__exact={}">All versions</a>', url, obj.pk
        )


@admin.register(LegalDocumentVersion)
class LegalDocumentVersionAdmin(admin.ModelAdmin):
    """Versions are edited here, published ones too (to fix typos).

    Publish and "Duplicate as new draft" are actions in the list.
    """

    list_display = [
        "document",
        "number",
        "status",
        "effective_date",
        "in_effect",
        "change_summary",
    ]
    list_filter = ["document", "status"]
    list_select_related = ["document"]
    readonly_fields = ["number", "status", "published_at", "updated_at", "preview"]
    fieldsets = [
        (
            None,
            {
                "fields": [
                    "document",
                    ("number", "status"),
                    ("effective_date", "published_at"),
                    "updated_at",
                    "change_summary",
                    "preview",
                ]
            },
        ),
        ("Page", {"fields": ["lead", "body"]}),
    ]
    actions = ["publish", "duplicate"]

    def formfield_for_dbfield(self, db_field, request, **kwargs):  # noqa: ANN001, ANN201
        if db_field.name == "body":
            kwargs["widget"] = forms.Textarea(attrs={"rows": 40, "cols": 100})
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def get_readonly_fields(
        self, request: HttpRequest, obj: LegalDocumentVersion | None = None
    ) -> list[str]:
        # the document of an existing version doesn't change
        if obj is not None:
            return [*self.readonly_fields, "document"]
        return self.readonly_fields

    def has_delete_permission(
        self, request: HttpRequest, obj: LegalDocumentVersion | None = None
    ) -> bool:
        if obj is not None and not obj.can_be_deleted:
            return False
        return super().has_delete_permission(request, obj)

    def get_actions(self, request: HttpRequest, *args, **kwargs) -> dict:
        # The bulk delete would skip can_be_deleted; delete versions one by one.
        actions = super().get_actions(request, *args, **kwargs)
        actions.pop("delete_selected", None)
        return actions

    @admin.display(description="In effect", boolean=True)
    def in_effect(self, obj: LegalDocumentVersion) -> bool:
        current = obj.document.current_version()
        return current is not None and current.pk == obj.pk

    @admin.display(description="Page")
    def preview(self, obj: LegalDocumentVersion) -> str:
        if not obj.pk:
            return "-"
        label = "Preview draft" if not obj.is_published else "View on site"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">{}</a>',
            obj.get_absolute_url(),
            label,
        )

    @admin.action(description="Publish selected drafts")
    def publish(
        self, request: HttpRequest, queryset: QuerySet[LegalDocumentVersion]
    ) -> None:
        drafts = queryset.filter(status=LegalDocumentVersion.Status.DRAFT)
        published = []
        for version in drafts:
            version.publish()
            published.append(f"{version} (effective {version.effective_date:%d %b %Y})")
        if published:
            self.message_user(request, f"Published: {', '.join(published)}.")
        if skipped := queryset.count() - len(published):
            self.message_user(
                request,
                f"{skipped} already published version(s) skipped.",
                messages.WARNING,
            )

    @admin.action(description="Duplicate as new draft")
    def duplicate(
        self, request: HttpRequest, queryset: QuerySet[LegalDocumentVersion]
    ) -> HttpResponse | None:
        copies = [version.duplicate() for version in queryset]
        if len(copies) == 1:
            return redirect("admin:legal_legaldocumentversion_change", copies[0].pk)
        self.message_user(
            request, f"Created drafts: {', '.join(str(copy) for copy in copies)}."
        )
        return None


@admin.register(TermsAcceptance)
class TermsAcceptanceAdmin(admin.ModelAdmin):
    """A record of consent: read-only."""

    list_display = ["user", "version", "accepted_at"]
    list_filter = ["version"]
    search_fields = ["user__email"]
    list_select_related = ["user", "version__document"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: TermsAcceptance | None = None
    ) -> bool:
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: TermsAcceptance | None = None
    ) -> bool:
        return False
