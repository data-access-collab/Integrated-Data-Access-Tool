from __future__ import annotations

from typing import TYPE_CHECKING

from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from idat.legal.models import LegalDocument, LegalDocumentVersion
from idat.legal.rendering import build_page

if TYPE_CHECKING:
    from django.http import HttpRequest, HttpResponse


def _render_version(
    request: HttpRequest, version: LegalDocumentVersion
) -> HttpResponse:
    current = version.document.current_version()
    return render(
        request,
        "legal/document.html",
        {
            "document": version.document,
            "version": version,
            "page": build_page(version),
            "current": current,
            "state": version_state(version, current),
        },
    )


def version_state(
    version: LegalDocumentVersion, current: LegalDocumentVersion | None
) -> str:
    """'draft', 'current', 'upcoming' (effective later) or 'superseded'."""
    if not version.is_published:
        return "draft"
    if current is not None and current.pk == version.pk:
        return "current"
    # published versions always have an effective date (check constraint)
    if version.effective_date and version.effective_date > timezone.localdate():
        return "upcoming"
    return "superseded"


def document_view(request: HttpRequest, kind: str) -> HttpResponse:
    """Shows the version in effect today."""
    document = get_object_or_404(LegalDocument, kind=kind)
    version = document.current_version()
    if version is None:
        raise Http404
    return _render_version(request, version)


def version_view(request: HttpRequest, kind: str, number: int) -> HttpResponse:
    """Shows any published version (also old and upcoming ones);
    drafts for staff only."""
    versions = LegalDocumentVersion.objects.select_related("document")
    if not request.user.is_staff:
        versions = versions.published()
    version = get_object_or_404(versions, document__kind=kind, number=number)
    return _render_version(request, version)


def history_view(request: HttpRequest, kind: str) -> HttpResponse:
    """Shows the version history of a legal document."""
    document = get_object_or_404(LegalDocument, kind=kind)
    versions = list(document.versions.published().order_by("-number"))
    if not versions:
        raise Http404
    current = document.current_version()
    return render(
        request,
        "legal/history.html",
        {
            "document": document,
            "rows": [
                (version, version_state(version, current)) for version in versions
            ],
            "current": current,
        },
    )
