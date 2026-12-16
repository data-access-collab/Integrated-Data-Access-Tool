from __future__ import annotations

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


class VersionedUploadedFileFactory(DjangoModelFactory[VersionedUploadedFile]):
    creator = SubFactory(UserFactory)
    project = SubFactory(ResearchProjectFactory)

    class Meta:
        model = VersionedUploadedFile
