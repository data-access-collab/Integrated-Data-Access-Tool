from __future__ import annotations

from typing import TYPE_CHECKING

from idat.legal.models import LegalDocument, LegalDocumentVersion, TermsAcceptance

if TYPE_CHECKING:
    from idat.users.models import User


def current_terms() -> LegalDocumentVersion | None:
    """The terms of use in effect, or None before the first version takes effect."""
    return (
        LegalDocumentVersion.objects.filter(document__kind=LegalDocument.Kind.TERMS)
        .in_effect()
        .first()
    )


def accept_terms(user: User, version: LegalDocumentVersion) -> TermsAcceptance:
    """Record that the user accepted this version of the terms of use."""
    acceptance, _ = TermsAcceptance.objects.get_or_create(user=user, version=version)
    return acceptance
