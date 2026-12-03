from __future__ import annotations

from collections import defaultdict
from functools import cached_property
from http import HTTPStatus
from io import BytesIO
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, HttpResponse, HttpResponseRedirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views import View
from django.views.generic.detail import DetailView, SingleObjectMixin
from django.views.generic.edit import UpdateView

from idat.core.audit import log_foreign_access
from idat.dsa40_applications.forms import CaseSettingsForm, CommunicationForm
from idat.dsa40_applications.models import (
    AccessCase,
    ResearchProject,
    VersionedUploadedFile,
)
from idat.dsa40_applications.service import apply_sharing_settings_to_project

if TYPE_CHECKING:
    from django.db.models import Model, QuerySet
    from django.http import HttpRequest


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
                "shared_documents": [],  # TODO: Add as soon as clarified
            }
        )

        return context


def redirect_to_case_tab(case: AccessCase, tab: str) -> HttpResponseRedirect:
    url = reverse("dsa40_applications:case_overview", args=[case.pk])
    return HttpResponseRedirect(f"{url}?tab={tab}")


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
        return redirect_to_case_tab(self.object, "timeline")

    def get_event_form(self, data=None, files=None) -> CommunicationForm:  # noqa: ANN001
        return CommunicationForm(data, files, case=self.object)

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        kwargs.setdefault("event_form", self.get_event_form())
        kwargs.setdefault("settings_form", CaseSettingsForm(instance=self.object))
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
        files = (
            VersionedUploadedFile.objects.filter(
                vlopse_answer__application__access_case=self.object
            )
            .select_related("creator")
            .order_by("-version")
        )
        history: defaultdict[int, list[VersionedUploadedFile]] = defaultdict(list)
        for file in files:
            history[file.vlopse_answer_id].append(file)
        file_documents = []
        for versions in history.values():
            newest = versions[0]
            newest.history = versions
            file_documents.append(newest)
        return sorted(file_documents, key=lambda document: document.name)


class CaseSharingUpdate(ProjectOwnerRequiredMixin, UpdateView):
    """Saves the case's sharing settings (CaseSettingsForm, Sharing tab).

    The switches post on change via htmx and keep their own state: the response is
    empty apart from the "saved" toast (HtmxMessagesMiddleware). An invalid form
    answers 422, so the page shows an error toast and switches back (toast.js).
    Without htmx it redirects to the Sharing tab with a message.
    """

    model = AccessCase
    form_class = CaseSettingsForm
    project_owner_lookup = "project__owner"
    http_method_names = ["post"]

    success_msg = _("Sharing settings saved.")
    failed_msg = _("Sharing settings could not be saved.")

    def form_valid(self, form: CaseSettingsForm) -> HttpResponse:
        self.object = form.save()
        messages.success(self.request, self.success_msg)
        if self.request.htmx:
            return HttpResponse()
        return redirect_to_case_tab(self.object, "sharing")

    def form_invalid(self, form: CaseSettingsForm) -> HttpResponse:
        if self.request.htmx:
            return HttpResponse(status=HTTPStatus.UNPROCESSABLE_CONTENT)
        messages.error(self.request, self.failed_msg)
        return redirect_to_case_tab(self.object, "sharing")


class CaseSharingApply(ProjectOwnerRequiredMixin, SingleObjectMixin, View):
    """Copies the case's saved sharing settings to the other cases of its project."""

    model = AccessCase
    project_owner_lookup = "project__owner"
    http_method_names = ["post"]

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        case = self.get_object()
        count = apply_sharing_settings_to_project(case)
        messages.success(
            request,
            ngettext(
                "Sharing settings applied to %(count)d other application.",
                "Sharing settings applied to %(count)d other applications.",
                count,
            )
            % {"count": count},
        )
        return redirect_to_case_tab(case, "sharing")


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
