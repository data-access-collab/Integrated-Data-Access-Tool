from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus
from typing import ClassVar

import pytest
from auditlog.models import LogEntry
from django.contrib.messages import get_messages
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from idat.dsa40_applications.models import (
    AccessApplication,
    AccessCase,
    CaseEvent,
    VersionedUploadedFile,
    VLOPSEAnswer,
)
from idat.dsa40_applications.tests.factories import (
    AccessCaseFactory,
    ResearchProjectFactory,
)
from idat.dsa40_applications.views import CaseTimeline, ProjectOverview
from idat.dsa40_form_handler.models import InputType
from idat.dsa40_form_handler.tests.factories import VlopseQuestionFactory
from idat.users.tests.factories import UserFactory
from idat.vlopse.tests.factories import VlopseFactory

pytestmark = pytest.mark.django_db


def project_overview_url() -> tuple[str, object]:
    project = ResearchProjectFactory.create()
    return (
        reverse("dsa40_applications:project_overview", args=[project.pk]),
        project.owner,
    )


CASE_TABS = ["case_overview", "case_documents", "case_sharing", "case_reminders"]


def case_tab_url(name: str):
    """Returns a make_url for one tab of the case page."""

    def make_url() -> tuple[str, object]:
        case = AccessCaseFactory.create()
        return (
            reverse(f"dsa40_applications:{name}", args=[case.pk]),
            case.project.owner,
        )

    make_url.__name__ = name
    return make_url


# TODO: Maybe refactor to a factory (ones the File model has settled)
def upload_case_file(
    case: AccessCase, key: str, name: str, versions: int = 1
) -> list[VersionedUploadedFile]:
    """Uploads ``versions`` versions of a file to a file question of the case."""
    answer = VLOPSEAnswer.objects.create(
        application=AccessApplication.objects.get_or_create(access_case=case)[0],
        question=VlopseQuestionFactory.create(
            key=key, vlopse=case.vlopse, input_type=InputType.FILE_UPLOAD
        ),
    )
    return [
        VersionedUploadedFile.objects.create(
            vlopse_answer=answer,
            name=name,
            creator=case.project.owner,
            version=version,
            project=case.project,
            data=f"%PDF-1.4 v{version}".encode(),
        )
        for version in range(1, versions + 1)
    ]


def document_download_url() -> tuple[str, object]:
    case = AccessCaseFactory.create()
    (document,) = upload_case_file(case, "TEST-DOWNLOAD", "Ethics approval.pdf")
    return (
        reverse("dsa40_applications:document_download", args=[document.pk]),
        case.project.owner,
    )


@pytest.mark.parametrize(
    "make_url",
    [
        project_overview_url,
        *(case_tab_url(name) for name in CASE_TABS),
        document_download_url,
    ],
    ids=lambda make_url: make_url.__name__,
)
class TestProjectOwnerRequired:
    """Each view builds its URL and returns (url, project owner). A superuser opening
    someone else's project is written to the audit log."""

    def test_owner_gets_the_page(self, client, make_url) -> None:
        url, owner = make_url()
        client.force_login(owner)

        assert client.get(url).status_code == HTTPStatus.OK

    def test_superuser_gets_any_page(self, client, make_url) -> None:
        url, _owner = make_url()
        client.force_login(UserFactory.create(is_superuser=True))

        assert client.get(url).status_code == HTTPStatus.OK

    def test_other_user_gets_404(self, client, make_url) -> None:
        url, _owner = make_url()
        client.force_login(UserFactory.create())

        assert client.get(url).status_code == HTTPStatus.NOT_FOUND

    def test_anonymous_is_sent_to_login(self, client, make_url) -> None:
        url, _owner = make_url()

        response = client.get(url)

        assert response.status_code == HTTPStatus.FOUND
        assert response.url.startswith(reverse("account_login"))

    # Audit log (idat.core.audit.log_foreign_access)

    def access_entries(self) -> list[LogEntry]:
        return list(LogEntry.objects.filter(action=LogEntry.Action.ACCESS))

    def test_superuser_on_another_users_project_is_logged(
        self, client, make_url
    ) -> None:
        url, owner = make_url()
        superuser = UserFactory.create(is_superuser=True)
        client.force_login(superuser)

        client.get(url)

        (entry,) = self.access_entries()
        assert entry.actor == superuser
        assert entry.additional_data["owner"] == owner.pk
        assert entry.remote_addr is None  # Ensures AUDITLOG_DISABLE_REMOTE_ADDR is off

    def test_superuser_on_own_project_is_not_logged(self, client, make_url) -> None:
        url, owner = make_url()
        owner.is_superuser = True
        owner.save()
        client.force_login(owner)

        client.get(url)

        assert self.access_entries() == []


class TestProjectOverview:
    def test_renders_project(self, client) -> None:
        project = ResearchProjectFactory.create()
        client.force_login(project.owner)

        response = client.get(
            reverse("dsa40_applications:project_overview", args=[project.pk])
        )

        assert response.status_code == HTTPStatus.OK
        assert response.context["project"] == project

    def test_lists_only_the_projects_cases_by_platform_name(self, client) -> None:
        project = ResearchProjectFactory.create()
        zeta = AccessCaseFactory.create(
            project=project, vlopse=VlopseFactory.create(name="Zeta test platform")
        )
        alpha = AccessCaseFactory.create(
            project=project, vlopse=VlopseFactory.create(name="Alpha test platform")
        )
        AccessCaseFactory.create()  # another project's case
        client.force_login(project.owner)

        response = client.get(
            reverse("dsa40_applications:project_overview", args=[project.pk])
        )

        assert list(response.context["cases"]) == [alpha, zeta]

    def test_unknown_project_is_404(self, client, user) -> None:
        client.force_login(user)

        response = client.get(
            reverse("dsa40_applications:project_overview", args=[999_999])
        )

        assert response.status_code == HTTPStatus.NOT_FOUND


class TestCaseTabs:
    @staticmethod
    def get(client, case, name="case_overview"):
        return client.get(reverse(f"dsa40_applications:{name}", args=[case.pk]))

    @pytest.mark.parametrize("name", CASE_TABS)
    def test_renders_the_case_with_its_tab(self, client, name) -> None:
        case = AccessCaseFactory.create()
        client.force_login(case.project.owner)

        response = self.get(client, case, name)

        assert response.status_code == HTTPStatus.OK
        assert response.context["case"] == case
        assert response.context["tab"] == (
            "timeline" if name == "case_overview" else name.removeprefix("case_")
        )

    def test_renders_case(self, client) -> None:
        case = AccessCaseFactory.create()
        client.force_login(case.project.owner)

        response = client.get(
            reverse("dsa40_applications:case_overview", args=[case.pk])
        )

        assert response.status_code == HTTPStatus.OK
        assert response.context["case"] == case

    def test_unknown_case_is_404(self, client, user) -> None:
        client.force_login(user)

        response = client.get(
            reverse("dsa40_applications:case_overview", args=[999_999])
        )

        assert response.status_code == HTTPStatus.NOT_FOUND

    def test_lists_only_the_cases_state_events_oldest_first(self, client) -> None:
        case = AccessCaseFactory.create()
        draft = AccessApplication.objects.create(access_case=case).caseevent_set.get()
        AccessApplication.objects.create(access_case=AccessCaseFactory.create())
        today = timezone.localdate()
        later = CaseEvent.objects.create(
            access_case=case,
            state=AccessApplication.State.ACCEPTED,
            event_date=today + timedelta(days=2),
        )
        earlier = CaseEvent.objects.create(
            access_case=case,
            state=AccessApplication.State.PENDING,
            event_date=today + timedelta(days=1),
        )
        client.force_login(case.project.owner)

        response = client.get(
            reverse("dsa40_applications:case_overview", args=[case.pk])
        )

        assert response.context["state_events"] == [draft, earlier, later]

    def test_lists_the_application_versions_newest_first(self, client) -> None:
        case = AccessCaseFactory.create()
        first = AccessApplication.objects.create(access_case=case)
        second = AccessApplication.objects.create(access_case=case)
        AccessApplication.objects.filter(pk=first.pk).update(
            created_at=timezone.now() - timedelta(days=1)
        )
        client.force_login(case.project.owner)

        response = client.get(
            reverse("dsa40_applications:case_overview", args=[case.pk])
        )

        assert list(response.context["case_applications"]) == [second, first]

    def test_lists_the_newest_version_of_each_case_document(self, client) -> None:
        case = AccessCaseFactory.create()
        other_case = AccessCaseFactory.create(project=case.project)
        ethics_v1, ethics_v2 = upload_case_file(
            case, "TEST-DOC-1", "Ethics approval.pdf", versions=2
        )
        (agreement,) = upload_case_file(case, "TEST-DOC-2", "Data use agreement.pdf")
        upload_case_file(other_case, "TEST-DOC-3", "Other platform.pdf")
        client.force_login(case.project.owner)

        response = self.get(client, case, "case_documents")

        documents = response.context["case_files"]
        assert documents == [agreement, ethics_v2]
        assert [d.history for d in documents] == [[agreement], [ethics_v2, ethics_v1]]

    def test_document_count_counts_files_once_plus_the_application(
        self, client
    ) -> None:
        case = AccessCaseFactory.create()
        upload_case_file(case, "TEST-DOC-1", "Ethics approval.pdf", versions=2)
        upload_case_file(case, "TEST-DOC-2", "Data use agreement.pdf")
        client.force_login(case.project.owner)

        response = self.get(client, case)

        # two files (one with two versions) and the application they hang on
        assert response.context["document_count"] == 3


class TestLogCommunication:
    DATA: ClassVar = {
        "message_direction": "SENT",
        "sent_type": "SENT_INQUIRY",
        "event_date": "2026-10-31",
        "message": "When will you decide?",
    }

    def post(self, client, case, **data):
        return client.post(
            reverse("dsa40_applications:case_log_message", args=[case.pk]),
            {**self.DATA, **data},
        )

    def test_valid_form_logs_the_message_and_returns_to_the_timeline(
        self, client
    ) -> None:
        case = AccessCaseFactory.create()
        client.force_login(case.project.owner)

        response = self.post(client, case)

        assert response.status_code == HTTPStatus.FOUND
        assert response.url == reverse(
            "dsa40_applications:case_overview", args=[case.pk]
        )
        event = case.events.get()
        assert event.communication.message == "When will you decide?"

    def test_invalid_form_shows_the_timeline_again(self, client) -> None:
        case = AccessCaseFactory.create()
        client.force_login(case.project.owner)

        response = self.post(client, case, message="")

        assert response.status_code == HTTPStatus.OK
        assert response.context["tab"] == "timeline"
        assert "message" in response.context["event_form"].errors
        assert not case.events.exists()

    def test_other_user_cannot_log(self, client) -> None:
        case = AccessCaseFactory.create()
        client.force_login(UserFactory.create())

        response = self.post(client, case)

        assert response.status_code == HTTPStatus.NOT_FOUND
        assert not case.events.exists()


class TestCaseSharing:
    @staticmethod
    def post(client, case, view="case_sharing", **data):
        return client.post(reverse(f"dsa40_applications:{view}", args=[case.pk]), data)

    def test_saves_the_settings_and_returns_to_the_sharing_tab(self, client) -> None:
        case = AccessCaseFactory.create(allow_citation=True)
        client.force_login(case.project.owner)

        # an unchecked switch is not posted, so it switches the setting off
        response = self.post(client, case, allow_in_stats="on")

        assert response.status_code == HTTPStatus.FOUND
        assert response.url == reverse(
            "dsa40_applications:case_sharing", args=[case.pk]
        )
        case.refresh_from_db()
        assert case.allow_in_stats
        assert not case.allow_citation
        assert not case.allow_research

    def test_htmx_save_answers_with_the_saved_toast(self, client) -> None:
        case = AccessCaseFactory.create()
        client.force_login(case.project.owner)

        response = client.post(
            reverse("dsa40_applications:case_sharing", args=[case.pk]),
            {"allow_research": "on"},
            headers={"HX-Request": "true"},
        )

        assert response.status_code == HTTPStatus.OK
        # the message went out with this response (HtmxMessagesMiddleware)
        assert b'hx-swap-oob="beforeend"' in response.content
        assert get_messages(response.wsgi_request).used
        case.refresh_from_db()
        assert case.allow_research

    def test_get_shows_the_sharing_tab_with_the_form(self, client) -> None:
        case = AccessCaseFactory.create()
        client.force_login(case.project.owner)

        response = client.get(
            reverse("dsa40_applications:case_sharing", args=[case.pk])
        )

        assert response.status_code == HTTPStatus.OK
        assert response.context["form"].instance == case


class TestCaseSharingApply:
    @staticmethod
    def post(client, case, view="case_sharing", **data):
        return client.post(reverse(f"dsa40_applications:{view}", args=[case.pk]), data)

    def test_apply_copies_the_settings_to_the_projects_other_cases(
        self, client
    ) -> None:
        case = AccessCaseFactory.create(allow_in_stats=True, allow_research=True)
        sibling = AccessCaseFactory.create(project=case.project, allow_citation=True)
        elsewhere = AccessCaseFactory.create()
        client.force_login(case.project.owner)

        response = self.post(client, case, view="case_sharing_apply")

        assert response.status_code == HTTPStatus.FOUND
        assert response.url == reverse(
            "dsa40_applications:case_sharing", args=[case.pk]
        )
        sibling.refresh_from_db()
        assert (
            sibling.allow_in_stats,
            sibling.allow_citation,
            sibling.allow_research,
        ) == (True, False, True)
        elsewhere.refresh_from_db()
        assert not elsewhere.allow_in_stats

    @pytest.mark.parametrize("view", ["case_sharing", "case_sharing_apply"])
    def test_other_user_cannot_change_settings(self, client, view) -> None:
        case = AccessCaseFactory.create(allow_in_stats=True)
        sibling = AccessCaseFactory.create(project=case.project)
        client.force_login(UserFactory.create())

        response = self.post(client, case, view=view)

        assert response.status_code == HTTPStatus.NOT_FOUND
        case.refresh_from_db()
        sibling.refresh_from_db()
        assert case.allow_in_stats
        assert not sibling.allow_in_stats


class TestDocumentDownload:
    def test_sends_the_version_as_attachment(self, client) -> None:
        case = AccessCaseFactory.create()
        v1, _v2 = upload_case_file(
            case, "TEST-DOWNLOAD", "Ethics approval.pdf", versions=2
        )
        client.force_login(case.project.owner)

        response = client.get(
            reverse("dsa40_applications:document_download", args=[v1.pk])
        )

        assert response.status_code == HTTPStatus.OK
        assert b"".join(response.streaming_content) == b"%PDF-1.4 v1"
        assert response["Content-Type"] == "application/pdf"
        assert response["Content-Disposition"].startswith("attachment;")


def owned_project() -> list:
    return [ResearchProjectFactory.create()]


def owned_cases() -> list:
    project = ResearchProjectFactory.create()
    return AccessCaseFactory.create_batch(2, project=project)


def owner_of(obj: object) -> object:
    if isinstance(obj, AccessCase):
        return obj.project.owner
    return obj.owner


@pytest.mark.parametrize(
    ("view_class", "make_objects"),
    [
        (ProjectOverview, owned_project),
        (CaseTimeline, owned_cases),
    ],
)
class TestProjectOwnerLookup:
    """get_queryset filters by the view's project_owner_lookup."""

    def get_queryset(self, view_class, user) -> list:
        request = RequestFactory().get("/")
        request.user = user
        view = view_class()
        view.setup(request)
        return list(view.get_queryset())

    def test_returns_only_the_owners_objects(self, view_class, make_objects) -> None:
        own = make_objects()
        others = make_objects()

        queryset = self.get_queryset(view_class, owner_of(own[0]))

        assert set(queryset) == set(own)
        assert not set(queryset) & set(others)

    def test_superuser_gets_all_objects(self, view_class, make_objects) -> None:
        objects = make_objects() + make_objects()

        queryset = self.get_queryset(view_class, UserFactory.create(is_superuser=True))

        assert set(queryset) == set(objects)
