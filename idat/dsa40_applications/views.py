from __future__ import annotations

from collections import defaultdict
from enum import StrEnum
from http import HTTPStatus
from io import BytesIO
from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect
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


class CaseTab(StrEnum):
    """The tabs of the case page."""

    TIMELINE = "timeline"
    DOCUMENTS = "documents"
    SHARING = "sharing"
    REMINDERS = "reminders"

    @property
    def url_name(self) -> str:
        """The tab's URL name."""
        # the Timeline is the case page itself
        name = "case_overview" if self is CaseTab.TIMELINE else f"case_{self}"
        return f"dsa40_applications:{name}"


def redirect_to_case_tab(case: AccessCase, tab: CaseTab) -> HttpResponseRedirect:
    return redirect(tab.url_name, case.pk)


class CaseTabMixin(ProjectOwnerRequiredMixin):
    """One tab of the case page, each its own view and template
    (access_case/<tab>.html, extending access_case/base.html).

    Adds what the page around the tab needs on every tab.
    Each tab view then adds only its own data.
    """

    model = AccessCase
    project_owner_lookup = "project__owner"
    context_object_name = "case"
    tab: ClassVar[CaseTab]

    def get_template_names(self) -> list[str]:
        return [f"dsa40_applications/access_case/{self.tab}.html"]

    def get_event_form(self, data=None, files=None) -> CommunicationForm:  # noqa: ANN001
        return CommunicationForm(data, files, case=self.object)

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        kwargs.setdefault("event_form", self.get_event_form())
        context = super().get_context_data(**kwargs)
        case_applications = list(self.object.applications.order_by("-version"))
        context.update(
            {
                "tab": self.tab,
                "project": self.object.project,
                "case_applications": case_applications,
                "document_count": self.file_count() + (1 if case_applications else 0),
            }
        )
        return context

    def file_count(self) -> int:
        """The number of files uploaded to the case (every version counted once)."""
        return (
            VersionedUploadedFile.objects.filter(
                vlopse_answer__application__access_case=self.object
            )
            .values("vlopse_answer")
            .distinct()
            .count()
        )


class CaseTimeline(CaseTabMixin, DetailView):
    tab = CaseTab.TIMELINE

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["state_events"] = list(
            self.object.events.select_related(
                "access_application__access_case__vlopse", "communication"
            )
        )
        return context


class CaseLogMessage(CaseTimeline):
    """Logs a message from the log dialog (POST only). On errors the timeline is
    shown with the dialog open, whichever tab it was opened from."""

    http_method_names: ClassVar = ["post"]

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        self.object = self.get_object()
        form = self.get_event_form(request.POST, request.FILES)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(event_form=form))
        form.save()
        return redirect_to_case_tab(self.object, CaseTab.TIMELINE)


class CaseDocuments(CaseTabMixin, DetailView):
    tab = CaseTab.DOCUMENTS

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        return super().get_context_data(case_files=self.case_files(), **kwargs)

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


class CaseSharing(CaseTabMixin, UpdateView):
    """The Sharing tab; POST saves the case's sharing settings (CaseSettingsForm).

    The switches post on change via htmx and keep their own state: the response is
    empty apart from the "saved" toast (HtmxMessagesMiddleware). An invalid form
    answers 422, so the page shows an error toast and switches back (toast.js).
    Without htmx it redirects back to the tab, or shows it again with the errors.
    """

    tab = CaseTab.SHARING
    form_class = CaseSettingsForm

    success_msg = _("Sharing settings saved.")

    def form_valid(self, form: CaseSettingsForm) -> HttpResponse:
        self.object = form.save()
        messages.success(self.request, self.success_msg)
        if self.request.htmx:
            return HttpResponse()
        return redirect_to_case_tab(self.object, CaseTab.SHARING)

    def form_invalid(self, form: CaseSettingsForm) -> HttpResponse:
        if self.request.htmx:
            return HttpResponse(status=HTTPStatus.UNPROCESSABLE_CONTENT)
        return super().form_invalid(form)


class CaseReminders(CaseTabMixin, DetailView):
    tab = CaseTab.REMINDERS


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
        return redirect_to_case_tab(case, CaseTab.SHARING)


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
