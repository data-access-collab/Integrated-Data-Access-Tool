from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import DetailView, ListView

from idat.dsa40_applications.models import AccessApplication, Answer, ResearchProject
from idat.dsa40_wizard.forms import FormQuestion, QuestionsForm
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from django.http import HttpRequest


class OwnApplicationsMixin(LoginRequiredMixin):
    """Only the user's own applications; others' are 404."""

    request: HttpRequest

    def get_queryset(self) -> QuerySet[AccessApplication]:
        return AccessApplication.objects.filter(
            access_case__project__owner=self.request.user
        )


class GenerateSubmissionTabView(OwnApplicationsMixin, ListView):
    template_name = "dsa40_applications/application_list.html"
    context_object_name = "applications"

    def get_queryset(self) -> QuerySet[Vlopse]:
        return ResearchProject.objects.filter(owner=self.request.user).first()
        return super().get_queryset()


def answers_form(answers: list[Answer]) -> QuestionsForm:
    """The answers, read-only (for _answers.html)."""
    form = QuestionsForm(
        data={a.question.key: a.value for a in answers},
        form_questions=[FormQuestion(a.question, required=False) for a in answers],
    )
    form.is_valid()
    return form


@dataclass
class PlatformOverrides:
    """The answers one platform gets instead of the shared ones."""

    platform: AccessApplication
    form: QuestionsForm

    @property
    def count(self) -> int:
        return 42


class ResearchProjectDetailView(OwnApplicationsMixin, DetailView):
    def get_object(self, queryset: QuerySet | None = None) -> AccessApplication:
        assert (
            self.request.user.is_authenticated
        )  # type guard TODO: just copied, do it like this?
        # TODO: this doesnt use this limited queryset from OwnApplicationsMixin right??
        return self.get_queryset().get(pk=self.kwargs["pk"])


class GenerateSubmissionView(ResearchProjectDetailView):
    template_name = "dsa40_form_handler/generate.html"
    context_object_name = "application"

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        application: AccessApplication = self.object
        # TODO: Fix application print
        answers = application.answers.all()
        shared = application.project.answers.all()
        assert len(answers) > 0, "Should be vlopse answers"
        assert len(shared) > 0, "Should be dsa answers"
        platforms = application.vlopse
        overrides = PlatformOverrides(
            platforms,
            answers_form([a for a in answers if answers]),
        )
        # if any(a.platform_application_id == platform.pk for a in answers)

        return super().get_context_data(
            vlopse=platforms,
            answers_form=shared,
            override=overrides,
            **kwargs,
        )
