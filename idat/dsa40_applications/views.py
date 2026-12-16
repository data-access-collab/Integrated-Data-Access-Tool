from __future__ import annotations

from collections import defaultdict
from functools import cached_property
from io import BytesIO
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, HttpResponseRedirect
from django.urls import reverse
from django.views import View
from django.views.generic.detail import DetailView, SingleObjectMixin

from idat.core.audit import log_foreign_access
from idat.dsa40_applications.forms import CommunicationForm
from idat.dsa40_applications.models import (
    AccessCase,
    ResearchProject,
    VersionedUploadedFile,
    VLOPSEAnswer,
)

if TYPE_CHECKING:
    from django.db.models import Model, QuerySet
    from django.http import HttpRequest, HttpResponse


class ProjectOwnerRequiredMixin(LoginRequiredMixin):
    """Limits a model view (DetailView, UpdateView, ListView …) to objects of projects
    the signed-in user owns; superusers see everything.

    Anonymous users are sent to the login page. Objects of other users' projects are
    filtered out of the queryset. If no objects are found, renders 404.

    Set ``project_owner_lookup`` to the ORM path from the view's model to the
    project owner, e.g. ``"owner"`` on ResearchProject, ``"project__owner"`` on
    AccessCase, ``"access_case__project__owner"`` on AccessApplication.

    A superuser opening an object of someone else's project is written to the audit
    log (see idat.core.audit.log_foreign_access).
    """

    project_owner_lookup: ClassVar[str] = "project__owner"

    def get_queryset(self) -> QuerySet:
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        return queryset.filter(**{self.project_owner_lookup: self.request.user})

    def get_object(self, queryset: QuerySet | None = None) -> Model:
        obj = super().get_object(queryset)
        if self.request.user.is_superuser:
            log_foreign_access(self.request, obj, self.project_owner_lookup)
        return obj


class ProjectOverview(ProjectOwnerRequiredMixin, DetailView):
    model = ResearchProject
    project_owner_lookup = "owner"
    template_name = "dsa40_applications/project/overview.html"
    context_object_name = "project"

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)

        context.update(
            {
                "cases": self.object.access_cases.all(),
                "shared_answers": [],  # TODO: Add as soon as clarified
                "shared_documents": self.object.files.all(),
            }
        )

        return context

    @cached_property
    def case_files(self) -> list[VersionedUploadedFile]:
        """The newest version of each file uploaded to the case's applications, by
        name; ``document.history`` holds all its versions, newest first."""
        # FIXME: duplicate below, maybe add a mixin
        # Consider only checking most recent application for relevant names
        case = self.object
        used_names = VLOPSEAnswer.objects.filter(
            application__access_case=case, file__isnull=False
        ).values("file__name")

        versions = (
            VersionedUploadedFile.objects.filter(
                project_id=case.project_id, name__in=used_names
            )
            .select_related("creator")
            # Sorting in query
            .order_by("name", "-version")
        )

        history = defaultdict(list)
        for version in versions:
            history[version.name].append(version)

        files = []
        for series in history.values():
            newest = series[0]
            newest.history = series  # newest first
            files.append(newest)
        return files


class AccessCaseOverview(ProjectOwnerRequiredMixin, DetailView):
    model = AccessCase
    project_owner_lookup = "project__owner"
    template_name = "dsa40_applications/access_case/overview.html"
    context_object_name = "case"

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        """Logs a message from the log dialog; on errors the page is shown again
        with the dialog open."""
        self.object = self.get_object()
        form = self.get_event_form(request.POST, request.FILES)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(event_form=form))
        form.save()
        url = reverse("dsa40_applications:case_overview", args=[self.object.pk])
        return HttpResponseRedirect(f"{url}?tab=timeline")

    def get_event_form(self, data=None, files=None) -> CommunicationForm:  # noqa: ANN001
        return CommunicationForm(data, files, case=self.object)

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        kwargs.setdefault("event_form", self.get_event_form())
        context = super().get_context_data(**kwargs)
        state_events = list(
            # oldest first (CaseEvent.Meta.ordering)
            self.object.events.select_related(
                "access_application__access_case__vlopse", "communication"
            )
        )
        context.update(
            {
                "cases": self.object.project.access_cases.all(),
                "state_events": state_events,
                "case_files": self.case_files,
                "case_applications": list(
                    self.object.applications.order_by("-version")
                ),
            }
        )
        return context

    @cached_property
    def case_files(self) -> list[VersionedUploadedFile]:
        """The newest version of each file uploaded to the case's applications, by
        name; ``document.history`` holds all its versions, newest first."""
        # Consider only checking most recent application for relevant names
        case = self.object
        used_names = VLOPSEAnswer.objects.filter(
            application__access_case=case, file__isnull=False
        ).values("file__name")

        versions = (
            VersionedUploadedFile.objects.filter(
                project_id=case.project_id, name__in=used_names
            )
            .select_related("creator")
            # Sorting in query
            .order_by("name", "-version")
        )

        history = defaultdict(list)
        for version in versions:
            history[version.name].append(version)

        files = []
        for series in history.values():
            newest = series[0]
            newest.history = series  # newest first
            files.append(newest)
        return files


class DocumentDownload(ProjectOwnerRequiredMixin, SingleObjectMixin, View):
    """Sends one stored file version as an attachment."""

    model = VersionedUploadedFile
    project_owner_lookup = "project__owner"

    def get(self, request: HttpRequest, *args, **kwargs) -> FileResponse:
        document = self.get_object()
        return FileResponse(
            BytesIO(bytes(document.data)),
            as_attachment=True,
            filename=document.name,
        )
