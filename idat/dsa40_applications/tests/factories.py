from __future__ import annotations

import hashlib

from factory import Faker, SubFactory
from factory.django import DjangoModelFactory

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    Answer,
    DSAAnswer,
    ResearchProject,
    VersionedUploadedFile,
    VLOPSEAnswer,
)
from idat.users.tests.factories import UserFactory
from idat.vlopse.tests.factories import VlopseFactory

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%EOF\n"


def file_metadata(name: str = "cv.pdf", data: bytes = PDF_BYTES) -> dict:
    """Wizard metadata of a file as ClientFileField stores it"""
    return {
        "name": name,
        "size": len(data),
        "type": "application/pdf",
        "sha256": hashlib.sha256(data).hexdigest(),
    }


class ResearchProjectFactory(DjangoModelFactory[ResearchProject]):
    title = Faker("sentence")
    owner = SubFactory(UserFactory)

    class Meta:
        model = ResearchProject
        skip_postgeneration_save = True


class AccessCaseFactory(DjangoModelFactory[AccessCase]):
    project = SubFactory(ResearchProjectFactory)
    vlopse = SubFactory(VlopseFactory)

    class Meta:
        model = AccessCase
        skip_postgeneration_save = True


class AccessApplicationFactory(DjangoModelFactory[AccessApplication]):
    access_case = SubFactory(AccessCaseFactory)
    submitted_at = Faker("date_time")

    class Meta:
        model = AccessApplication


class DSAAnswerFactory(DjangoModelFactory[DSAAnswer]):
    project = SubFactory(ResearchProjectFactory)

    class Meta:
        model = DSAAnswer


class AnswerFactory(DjangoModelFactory[Answer]):
    project = SubFactory(ResearchProjectFactory)

    class Meta:
        model = Answer


class VLOPSEAnswerFactory(DjangoModelFactory[VLOPSEAnswer]):
    application = SubFactory(AccessApplicationFactory)

    class Meta:
        model = VLOPSEAnswer


class UploadedFileFactory(DjangoModelFactory[VersionedUploadedFile]):
    # TODO: use Faker here
    name = "cv.pdf"
    sha256 = hashlib.sha256(PDF_BYTES).hexdigest()
    data = PDF_BYTES

    class Meta:
        model = VersionedUploadedFile
