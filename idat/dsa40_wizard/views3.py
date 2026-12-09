from __future__ import annotations

import logging
import typing
from http import HTTPStatus
from typing import Any, NamedTuple

from django.core.exceptions import SuspiciousOperation
from django.db.models import QuerySet
from django.http import (
    Http404,
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseBase,
    HttpResponseForbidden,
    HttpResponseNotAllowed,
    HttpResponseRedirect,
)
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import urlencode
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_headers
from django.views.generic import TemplateView
from django_htmx.http import push_url, replace_url

from idat.dsa40_applications.models import (
    ResearchProject,
)
from idat.dsa40_applications.service import (
    ApplicationFilesError,
    create_research_project,
)
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_form_handler.validation.questionaire import Questionaire
from idat.dsa40_wizard.forms2 import (
    FormQuestion,
    PlatformOverridesForm,
    QuestionsForm,
    VlopseSelectionForm,
    build_review_sections,
)
from idat.dsa40_wizard.help import HelpTips, find_help_tips
from idat.dsa40_wizard.services.preview import (
    VlopseApplicationPreview,
    build_application_previews,
)
from idat.dsa40_wizard.state import (
    DRAFT_UNAVAILABLE_HEADER,
    FILE_KEY_HEADER,
    FILE_POST_FIELD_PREFIX,
    MAX_STATE_AGE,
    MAX_STATE_AGE_HEADER,
    STATE_POST_FIELD,
    STATE_REQUEST_HEADER,
    WIZARD_DONE_HEADER,
    WIZARD_ID_HEADER,
    WizardState,
    WizardStateExpiredError,
    dump_wizard_state,
    encode_file_encryption_key,
    load_wizard_state,
)
from idat.dsa40_wizard.steps import WizardStep, get_step_url
from idat.vlopse.models import Vlopse

if typing.TYPE_CHECKING:
    from collections.abc import Callable

    from django import forms
    from django.http.request import HttpRequest

logger = logging.getLogger(__name__)


def is_submit(request: HttpRequest) -> bool:
    """Whether the request came through a step's submit URL (create/<step>/submit/)
    rather than its plain URL (shows the step)."""
    match = request.resolver_match
    return bool(match and match.view_name == "dsa40_wizard:wizard_submit")


def is_save(request: HttpRequest) -> bool:
    """Whether the request came through a step's save URL (create/<step>/save/)."""
    match = request.resolver_match
    return bool(match and match.view_name == "dsa40_wizard:wizard_save")


class WizardStepStatus(NamedTuple):
    """One wizard step relative to the current step."""

    slug: str
    number: int
    label: str
    state: str  # "done", "current", "upcoming"
    href: str  # done steps that have a view; else ""


def get_wizard_steps(current_step: WizardStep) -> list[WizardStepStatus]:
    """All steps in order, as seen from `current_step`: steps before it are marked
    'done', later ones 'upcoming'.
    """
    current = list(WizardStep).index(current_step)
    steps = []
    for index, step in enumerate(WizardStep):
        if index < current:
            state = "done"
        elif index == current:
            state = "current"
        else:
            state = "upcoming"
        href = get_step_url(step) if state == "done" and step in STEP_VIEWS else ""
        steps.append(WizardStepStatus(step.value, index + 1, step.label, state, href))
    return steps


def get_steps_context(current_step: WizardStep) -> dict[str, Any]:
    """The current step, the sidebar's steps and the WizardStep enum."""
    return {
        "current_step": current_step,
        "wizard_steps": get_wizard_steps(current_step),
        "WizardStep": WizardStep,
    }


def build_questionaire(vlopse: QuerySet[Vlopse]) -> Questionaire:
    """The questionaire of the selected VLOPSEs."""
    return FormService().build_questionaire(vlopse)


def login_url_back_to(step: WizardStep, url_name: str = "account_login") -> str:
    """Sign-in (or sign-up) URL that returns to the step. In the same tab the
    shell reloads the step from the draft in sessionStorage."""
    return f"{reverse(url_name)}?{urlencode({'next': get_step_url(step)})}"


def get_mapped_vlopse_questions(vlopse_ids: list[int]) -> list[FormQuestion]:
    """The DSA questions the selected VLOPSEs map to, each required if at least one
    of them requires it.
    """
    vlopses = Vlopse.objects.filter(id__in=vlopse_ids)
    return build_questionaire(vlopses).dsa_questions()


def has_vlopse_configs(state: WizardState) -> bool:
    """Whether at least one VLOPSE is selected and a valid config (question mapping)
    exists for each."""
    return VlopseSelectionForm(data={"vlopses": state["vlopses"]}).is_valid()


def can_override(vlopse_ids: list[int]) -> bool:
    """Platform-specific answers only make sense with more than one platform: with
    one, its answers are the shared ones."""
    return len(vlopse_ids) > 1


def prune_overrides(
    overrides: dict[str, dict[str, Any]], vlopse_ids: list[int]
) -> dict[str, dict[str, Any]]:
    """Keep the overrides of selected VLOPSEs for questions they still map."""
    if not can_override(vlopse_ids):
        return {}
    pruned = {}
    for vlopse_id in vlopse_ids:
        answers = overrides.get(str(vlopse_id))
        if not answers:
            continue
        keys = {fq.question.key for fq in get_mapped_vlopse_questions([vlopse_id])}
        if kept := {k: v for k, v in answers.items() if k in keys}:
            pruned[str(vlopse_id)] = kept
    return pruned


def get_shell_context(load_url: str, current_step: WizardStep) -> dict[str, Any]:
    """Context of the wizard shell (dsa40_wizard/base.html). Both WizardFormView and
    the plain page loads of WizardFormStep render the shell: add shell values here.
    """
    return {
        "load_url": load_url,
        **get_steps_context(current_step),
        "state_ttl": int(MAX_STATE_AGE / 60 / 60),
    }


def draft_unavailable_response() -> HttpResponse:
    """Tell wizard.js the draft can't be loaded: it discards the draft (token, file key,
    stored files) and goes to the draft unavailable page."""
    response = HttpResponse(status=HTTPStatus.NO_CONTENT)
    response[DRAFT_UNAVAILABLE_HEADER] = reverse("dsa40_wizard:draft_unavailable")
    response[MAX_STATE_AGE_HEADER] = str(MAX_STATE_AGE)
    return response


class WizardFormView(TemplateView):
    """Entry view for DSA 40 application wizard"""

    template_name = "dsa40_wizard/base.html"

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        shell = get_shell_context(
            reverse("dsa40_wizard:wizard_step", args=[WizardStep.CHOOSE_VLOPSES]),
            WizardStep.CHOOSE_VLOPSES,
        )
        return super().get_context_data(**shell, **kwargs)


# responses carry the state token and file key: never cache
@method_decorator(never_cache, name="dispatch")
# same URL, shell or step partial depending on HX-Request: keep caches apart
@method_decorator(vary_on_headers("HX-Request"), name="dispatch")
class WizardFormStep(View):
    """Base view for wizard form steps"""

    step: WizardStep
    next_step: type[WizardFormStep] | None = None
    template_name: str
    form_class: type[forms.Form]
    state: WizardState
    can_save: bool = False

    def vlopses(self) -> QuerySet[Vlopse]:
        """The single selected VLOPSE, or None if multiple are selected."""

        return Vlopse.objects.filter(pk__in=self.state["vlopses"])

    def questionaire(self) -> Questionaire:
        """The questionaire of the stored VLOPSE selection."""
        print(f"ACTIVE VLOPSES: {self.vlopses()=}")
        return build_questionaire(self.vlopses())

    def form_questions(self) -> list[FormQuestion]:
        """The DSA questions of the stored VLOPSE selection."""
        return get_mapped_vlopse_questions(self.state["vlopses"])

    def dispatch(self, request: HttpRequest, *args, **kwargs) -> HttpResponseBase:
        if is_save(request) and not self.can_save:
            raise Http404
        if not request.htmx or request.htmx.history_restore_request:
            # plain page load (reload, typed URL) or browser back/forward: the
            # server can't see sessionStorage, so return the base view and let
            # htmx re-request. htmx swaps a history restore into <body>, so the
            # step partial would replace the whole page layout.
            return render(
                request,
                "dsa40_wizard/base.html",
                # the plain step URL, so loading the shell never submits
                get_shell_context(get_step_url(self.step), self.step),
            )
        if request.method != "POST":
            # the state token travels in the POST body only
            return HttpResponseNotAllowed(["POST"])

        state = self.load_draft()
        if state is None:
            return draft_unavailable_response()
        self.state = state

        if redirect_to := self.check_prerequisites():
            return redirect_to
        # every step request is a POST (it carries the token): the URL, not the
        # method, tells a form submit (or save) from showing the step
        if is_save(request):
            handler = self.save
        elif is_submit(request):
            handler = self.post
        else:
            handler = self.get
        return handler(request, *args, **kwargs)

    def load_draft(self) -> WizardState | None:
        """The request's wizard state, or None if the draft can't be loaded: its token
        expired, was tampered with or encrypted with a rotated secret, or there is none
        on a later step (e.g. its URL opened in another tab). Without a token, only the
        first step starts a new draft."""
        if (
            not self.request.POST.get(STATE_POST_FIELD)
            and self.step != WizardStep.CHOOSE_VLOPSES
        ):
            return None
        try:
            state = load_wizard_state(self.request)
        except WizardStateExpiredError, SuspiciousOperation:
            return None
        if state["vlopses"]:
            existing = set(
                Vlopse.objects.filter(id__in=state["vlopses"]).values_list(
                    "id", flat=True
                )
            )
            state["vlopses"] = [i for i in state["vlopses"] if i in existing]
        return state

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        return self.render_step(self.get_form())

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = self.get_form(data=request.POST)
        if not form.is_valid():
            return self.render_step(form)
        self.update_state(form)
        return self.go_to(self.next_step)

    def get_form_kwargs(self) -> dict[str, Any]:
        return {}

    def get_form(self, data: dict | None = None) -> forms.Form:
        return self.form_class(data=data, **self.get_form_kwargs())

    def update_state(self, form: forms.Form) -> None:
        """Update self.state in place."""
        raise NotImplementedError

    def save(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        """Handle the save URL (steps with can_save only)."""
        raise NotImplementedError

    def check_prerequisites(self) -> HttpResponse | None:
        """Returns the response of the step to show if checks fail via self.go_to(),
        None otherwise.
        """
        return None

    def get_step_context(self) -> dict[str, Any]:
        """Extra template context, applied however the step gets rendered."""
        return {}

    def get_help_tips(self, form: forms.Form) -> HelpTips:
        """The help panel's tips: those of the step."""
        return find_help_tips(self.step)

    def go_to(self, step_cls: type[WizardFormStep] | None) -> HttpResponse:
        """Render another step with the current state, without its dispatch;
        check_prerequisites still applies.
        """
        # TODO: Handle None (or drop it from possibilities)
        nxt = step_cls()
        nxt.setup(self.request)
        nxt.state = self.state
        return nxt.check_prerequisites() or nxt.render_step(nxt.get_form())

    def render_step(
        self, form: forms.Form, context: dict | None = None
    ) -> HttpResponse:
        context = {**self.get_step_context(), **(context or {})}
        response = render(
            self.request,
            "dsa40_wizard/_step.html",
            {
                "step_template": self.template_name,
                **get_steps_context(self.step),
                # "Step 1 of 5"
                "step_number": list(WizardStep).index(self.step) + 1,
                "step_count": len(WizardStep),
                "form": form,
                "help_tips": self.get_help_tips(form),
                **context,
            },
        )

        response = self.add_response_headers(response)
        url = get_step_url(self.step)
        requested_step = self.request.resolver_match.kwargs.get("step")
        if is_submit(self.request) and requested_step != self.step:
            # submitted and moved on to another step: new browser history entry
            push_url(response, url)
        else:
            # load, back/forward, redirect or validation errors: a push would add
            # a duplicate entry and drop the forward history
            replace_url(response, url)
        return response

    def add_response_headers(self, response: HttpResponse) -> HttpResponse:
        """Re-issue the wizard state token (sliding expiry) and send this draft's ID,
        file key and TTL."""
        response[STATE_REQUEST_HEADER] = dump_wizard_state(self.state)
        response[WIZARD_ID_HEADER] = self.state["wizard_id"]
        response[FILE_KEY_HEADER] = encode_file_encryption_key(self.state["wizard_id"])
        response[MAX_STATE_AGE_HEADER] = str(MAX_STATE_AGE)
        return response


class VlopseSelectionStep(WizardFormStep):
    step = WizardStep.CHOOSE_VLOPSES
    template_name = "dsa40_wizard/_vlopse_selection_form.html"
    form_class = VlopseSelectionForm

    def get_form_kwargs(self) -> dict[str, Any]:
        return {"initial": {"vlopses": self.state["vlopses"]}}

    def get_form(self, data: dict | None = None) -> forms.Form:
        if data is None and self.state["vlopses"]:
            # bound to the stored selection, so the step shows why it is invalid
            data = {"vlopses": self.state["vlopses"]}
        return super().get_form(data)

    def update_state(self, form: forms.Form) -> None:
        """Update state in place and drop answers and overrides no selected VLOPSE
        needs anymore."""
        vlopse_ids = [v.id for v in form.cleaned_data["vlopses"]]
        active_qs = {str(dsa_q.key) for dsa_q in self.questionaire().sources.values()}
        print(f"BEFORE: {self.state=}, {active_qs=}")
        self.state["vlopses"] = vlopse_ids
        active_qs = {
            str(dsa_q) for dsa_q in self.questionaire().dsa_questions_dict().keys()
        }
        self.state["answers"] = {
            k: v for k, v in self.state["answers"].items() if k in active_qs
        }
        self.state["overrides"] = prune_overrides(self.state["overrides"], vlopse_ids)


class QuestionsStep(WizardFormStep):
    step = WizardStep.ENTER_DETAILS
    template_name = "dsa40_wizard/_questions_form.html"
    form_class = QuestionsForm

    can_save = True
    save_allowed_next_steps: dict[str, type[WizardFormStep]] = {
        WizardStep.CHOOSE_VLOPSES: VlopseSelectionStep
    }

    def check_prerequisites(self) -> HttpResponse | None:
        """Checks that at least one VLOPSE is selected and each has a config."""
        if not has_vlopse_configs(self.state):
            return self.go_to(VlopseSelectionStep)
        return None

    def get_form_kwargs(self) -> dict[str, Any]:
        return {
            "form_questions": self.form_questions(),
            "initial": self.state["answers"],
        }

    def update_state(self, form: forms.Form) -> None:
        self.state["answers"] = dict(form.cleaned_data)

    def get_help_tips(self, form: QuestionsForm) -> HelpTips:
        """The tips of the step and of the form's sections and questions; fields
        with an accordion tip get a help icon."""
        tips = find_help_tips(self.step, form)
        form.set_help_tips(tips)
        return tips

    def save(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        """Store the entered answers without enforcing them, refresh the token and
        update the sections' answered counts (out of band; the form isn't swapped, so
        focus and input stay). With ?next=<step>, show that step afterwards instead."""
        next_step = request.GET.get("next")
        if next_step and next_step not in self.save_allowed_next_steps:
            return HttpResponseBadRequest()
        self.save_answers(self.get_form(data=request.POST))
        if next_step:
            return self.go_to(self.save_allowed_next_steps[next_step])
        response = render(
            request,
            "dsa40_wizard/_saved.html",
            {
                # unbound: counts from the stored answers, no errors before a submit
                "form": self.get_form(),
                **get_steps_context(self.step),
            },
        )
        return self.add_response_headers(response)

    def save_answers(self, form: QuestionsForm) -> None:
        """Store an answer for every question: cleaned if valid, else as entered,
        so nothing typed is lost."""
        form.is_valid()
        self.state["answers"] = {
            name: form.cleaned_data[name]
            if name in form.cleaned_data
            else form[name].data
            for name in form.fields
        }


class ReviewStep(WizardFormStep):
    """Renders the DSAQuestion answers read-only to review. With several platforms,
    each answer can be replaced for single platforms (state["overrides"])."""

    step = WizardStep.REVIEW
    template_name = "dsa40_wizard/_review.html"
    form_class = QuestionsForm
    # the same questions and answers as the questions step, read-only
    get_form_kwargs = QuestionsStep.get_form_kwargs
    # bound override forms of a rejected submit, shown instead of the stored ones
    override_forms: list[PlatformOverridesForm] | None = None

    def get_answers_form(self) -> QuestionsForm:
        """The stored answers, bound and validated."""
        form = self.form_class(data=self.state["answers"], **self.get_form_kwargs())
        form.is_valid()
        return form

    def get_override_forms(
        self, data: dict | None = None
    ) -> list[PlatformOverridesForm]:
        """One override form per selected VLOPSE (none with a single one), unbound
        with the stored overrides, or bound to `data`."""
        vlopse_ids = self.state["vlopses"]
        if not can_override(vlopse_ids):
            return []
        vlopses = Vlopse.objects.in_bulk(vlopse_ids)
        return [
            PlatformOverridesForm(
                data=data,
                vlopse=vlopses[vlopse_id],
                form_questions=get_mapped_vlopse_questions([vlopse_id]),
                initial=self.state["overrides"].get(str(vlopse_id), {}),
            )
            for vlopse_id in vlopse_ids
            if vlopse_id in vlopses
        ]

    def get_step_context(self) -> dict[str, Any]:
        override_forms = self.override_forms
        if override_forms is None:
            override_forms = self.get_override_forms()
        return {
            "review_sections": build_review_sections(
                self.get_answers_form(), override_forms
            )
        }

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = self.get_answers_form()
        if form.errors:
            return self.go_to(QuestionsStep)
        return self.render_step(form)

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        # confirm the stored answers, store the submitted overrides and move on
        form = self.get_answers_form()
        if form.errors:
            override_forms = self.get_override_forms(data=request.POST)
            if not all(f.is_valid() for f in override_forms):
                self.override_forms = override_forms
                return self.render_step(form)
            self.state["overrides"] = {
                str(f.vlopse.pk): overrides
                for f in override_forms
                if (overrides := f.overrides())
            }
        return self.go_to(self.next_step)

    def get_form(self, data: dict | None = None) -> forms.Form:
        # reached via go_to: show the stored answers, not an empty form
        return self.get_answers_form()

    def check_prerequisites(self) -> HttpResponse | None:
        """Checks that at least one VLOPSE is selected and each has a config, and that
        the questions step stored an answer for every mapped question."""
        if not has_vlopse_configs(self.state):
            return self.go_to(VlopseSelectionStep)
        answers = self.state["answers"]
        if any(fq.question.key not in answers for fq in self.form_questions()):
            return self.go_to(QuestionsStep)
        return None


class GenerateStep(ReviewStep):
    """Renders one read-only application preview per selected VLOPSE: the stored
    answers mapped to the VLOPSE's questions."""

    step = WizardStep.GENERATE
    template_name = "dsa40_wizard/_generate.html"

    def get_step_context(self) -> dict[str, list[VlopseApplicationPreview]]:
        dsa_questions = {fq.question.key: fq.question for fq in self.form_questions()}
        return {
            "application_previews": build_application_previews(
                self.state["vlopses"], self.state["answers"], dsa_questions
            ),
        }


class SubmitStep(GenerateStep):
    step = WizardStep.SUBMIT
    template_name = "dsa40_wizard/_submit.html"

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        # TODO: Allow application creation if logged in
        # TODO: Validate uploaded files against their content (type, size, SHA-256)
        """Save the draft as an AccessApplication of the logged-in user, with the
        files the browser uploads (file-<question key>), and tell wizard.js to
        discard the draft and show the submit step (WIZARD_DONE_HEADER)."""
        if not request.user.is_authenticated:
            # the page offers sign-in instead: files only go to the server then
            return HttpResponseForbidden()
        form = self.get_answers_form()
        if form.errors:
            return self.go_to(QuestionsStep)
        files = {
            name.removeprefix(FILE_POST_FIELD_PREFIX): upload
            for name, upload in request.FILES.items()
            if name.startswith(FILE_POST_FIELD_PREFIX)
        }
        try:
            application = create_research_project(
                request.user, self.state, files, self.form_questions()
            )
            print(f"Created {application=}")
        except ApplicationFilesError as err:
            msg = "Unable to create application."
            logger.exception(msg)
            return self.render_step(
                form,
                {
                    "file_errors": {
                        form.fields[key].label if key in form.fields else key: msg
                        for key, msg in err.errors.items()
                    }
                },
            )
        response = HttpResponse(status=HTTPStatus.NO_CONTENT)
        response[WIZARD_DONE_HEADER] = reverse(
            "dsa40_wizard:submit", args=[application.pk]
        )
        url = reverse("dsa40_applications:case_overview", args=[application.pk])
        print(f"Alright going to {url=}")
        return HttpResponseRedirect(f"{url}")

    def get_research_project(self) -> ResearchProject:
        project = get_object_or_404(
            ResearchProject.objects.filter(owner=self.request.user),
            pk=self.kwargs["pk"],
        )
        return project

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        return super().get_context_data(
            current_step=WizardStep.SUBMIT,
            project=self.get_research_project(),
            # the earlier steps belong to the discarded draft: no links
            wizard_urls={},
            **kwargs,
        )


class WizardDraftUnavailableView(TemplateView):
    template_name = "dsa40_wizard/draft_unavailable.html"
    extra_context = {"state_ttl": int(MAX_STATE_AGE / 60 / 60)}


VlopseSelectionStep.next_step = QuestionsStep
QuestionsStep.next_step = ReviewStep
ReviewStep.next_step = GenerateStep
GenerateStep.next_step = SubmitStep


STEP_VIEWS: dict[WizardStep, Callable[..., HttpResponseBase]] = {
    view.step: view.as_view()
    for view in (
        VlopseSelectionStep,
        QuestionsStep,
        ReviewStep,
        GenerateStep,
        SubmitStep,
    )
}


def route_wizard_step(request: HttpRequest, step: WizardStep) -> HttpResponseBase:
    """Route create/<step>/ (show), create/<step>/submit/ (submit, see is_submit) and
    create/<step>/save/ (save, see is_save) to the view of that WizardStep slug: one URL
    pattern each for all steps, so links are built by slug. 404 for unknown steps and
    steps without a view yet (submit)."""
    view = STEP_VIEWS.get(step)
    if view is None:
        raise Http404
    return view(request)
