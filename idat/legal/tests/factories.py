from __future__ import annotations

from factory import Faker, LazyFunction
from factory.django import DjangoModelFactory

from idat.legal.models import LegalDocument, LegalDocumentVersion


def _document(kind: str = LegalDocument.Kind.PRIVACY) -> LegalDocument:
    # the three documents exist from the data migration
    return LegalDocument.objects.get(kind=kind)


class LegalDocumentVersionFactory(DjangoModelFactory[LegalDocumentVersion]):
    document = LazyFunction(_document)
    lead = Faker("sentence")

    class Meta:
        model = LegalDocumentVersion
