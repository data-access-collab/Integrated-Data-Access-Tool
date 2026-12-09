from __future__ import annotations

import json
import time
from http import HTTPStatus
from unittest import mock
from urllib.parse import quote

import pytest
from django.test import RequestFactory, TestCase
from django.urls import reverse

from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    MappingRule,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.dsa40_wizard.forms import VlopseSelectionForm
from idat.dsa40_wizard.state import (
    DRAFT_UNAVAILABLE_HEADER,
    FILE_KEY_HEADER,
    MAX_STATE_AGE,
    MAX_STATE_AGE_HEADER,
    STATE_POST_FIELD,
    STATE_REQUEST_HEADER,
    WIZARD_ID_HEADER,
    WizardState,
    dump_wizard_state,
    encode_file_encryption_key,
    load_wizard_state,
)
from idat.dsa40_wizard.steps import WizardStep, get_step_url
from idat.dsa40_wizard.views import (
    QuestionsStep,
    ReviewStep,
    SubmitStep,
    VlopseSelectionStep,
)
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory

# Example mappings for the Mastodon and TikTok VLOPSEs. Both ask for an institutional
# e-mail; Mastodon also asks for an optional project title, TikTok for the
# applicant's role. Keyed by config file name: the mock replaces reading the file,
# so looking the file up by the VLOPSE's name still runs.
PLATFORM_CONFIGS = {
    "mastodon": {"mastodon-email": "email", "mastodon-title": "project-title"},
    "tiktok": {"tiktok-email": "email", "tiktok-role": "role"},
}


def get_submit_url(step: WizardStep) -> str:
    return reverse("dsa40_wizard:wizard_submit", args=[step])


def get_save_url(step: WizardStep) -> str:
    return reverse("dsa40_wizard:wizard_save", args=[step])


HTMX_HEADERS = {"HX-Request": "true"}


def step_data(state: WizardState | None = None, data: dict | None = None) -> dict:
    """POST data of a wizard request: the form data plus the state token."""
    data = dict(data or {})
    if state is not None:
        data[STATE_POST_FIELD] = dump_wizard_state(state)
    return data


def create_state(
    vlopses: list[int], answers: dict | None = None, overrides: dict | None = None
) -> WizardState:
    return WizardState(
        wizard_id="draft-1",
        vlopses=vlopses,
        answers=answers or {},
        overrides=overrides or {},
    )


def response_state(response) -> WizardState:
    request = RequestFactory().post(
        "/", {STATE_POST_FIELD: response[STATE_REQUEST_HEADER]}
    )
    return load_wizard_state(request)


class WizardViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # replace the questions and vlopses seeded by the data migrations
        VLOPSEQuestion.objects.all().delete()
        DSAQuestion.objects.all().delete()
        Vlopse.objects.all().delete()
        VLOPSEMappingConfiguration.objects.all().delete()
        # named like the seeded VLOPSEs, unlike their config files
        cls.mastodon = VlopseFactory.create(name="Mastodon")
        cls.tiktok = VlopseFactory.create(name="TikTok")

        cls.mastodon_config = VLOPSEMappingConfiguration.objects.create(
            vlopse=cls.mastodon
        )
        for key, value in PLATFORM_CONFIGS["mastodon"].items():
            MappingRule.objects.create(
                configuration=cls.mastodon_config, target=key, args=[value]
            )
        config = VLOPSEMappingConfiguration.objects.create(vlopse=cls.tiktok)
        for key, value in PLATFORM_CONFIGS["tiktok"].items():
            MappingRule.objects.create(configuration=config, target=key, args=[value])

        for key, text in [
            ("email", "Institutional e-mail"),
            ("project-title", "Project title"),
            ("role", "Role in organisation"),
        ]:
            DsaQuestionFactory.create(key=key, text=text, input_type=InputType.TEXT)
        for key, vlopse, required in [
            ("mastodon-email", cls.mastodon, True),
            ("mastodon-title", cls.mastodon, False),
            ("tiktok-email", cls.tiktok, True),
            ("tiktok-role", cls.tiktok, True),
        ]:
            VlopseQuestionFactory.create(
                key=key, vlopse=vlopse, required=required, input_type=InputType.TEXT
            )

    def test_create_page_loads_first_step(self):
        response = self.client.get(reverse("dsa40_wizard:create"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertContains(
            response, f'hx-post="{get_step_url(WizardStep.CHOOSE_VLOPSES)}"'
        )

    def test_signup_and_login_links_return_to_the_wizard(self):
        """The top bar's sign-up and sign-in links come back here (?next=)."""
        url = reverse("dsa40_wizard:create")
        response = self.client.get(url)

        next_ = quote(url)  # like Django's urlencode: "/" stays
        self.assertContains(
            response, f'href="{reverse("account_signup")}?next={next_}"'
        )
        self.assertContains(response, f'href="{reverse("account_login")}?next={next_}"')

    def test_non_htmx_step_request_returns_shell_that_refetches_step_via_htmx(self):
        response = self.client.get(get_step_url(WizardStep.ENTER_DETAILS))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertContains(
            response, f'hx-post="{get_step_url(WizardStep.ENTER_DETAILS)}"'
        )
        self.assertNotIn(STATE_REQUEST_HEADER, response)
        # the shell's sidebar shows the requested step as current
        self.assertEqual(response.context["current_step"], WizardStep.ENTER_DETAILS)
        self.assertNotContains(response, 'hx-swap-oob="true"')

    def test_step_response_sends_sidebar_out_of_band(self):
        state = create_state([self.mastodon.pk], {})

        response = self.client.post(
            get_step_url(WizardStep.ENTER_DETAILS),
            data=step_data(state),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response.context["current_step"], WizardStep.ENTER_DETAILS)
        self.assertContains(response, '<div id="wizard-sidebar" hx-swap-oob="true">')
        # one sidebar item and one form section per question category
        self.assertContains(response, 'href="#section-general"', count=1)
        self.assertContains(response, 'id="section-general"', count=1)

    def test_history_restore_request_returns_shell_not_step_partial(self):
        headers = {**HTMX_HEADERS, "HX-History-Restore-Request": "true"}

        response = self.client.get(
            get_step_url(WizardStep.CHOOSE_VLOPSES), headers=headers
        )

        self.assertContains(
            response, f'hx-post="{get_step_url(WizardStep.CHOOSE_VLOPSES)}"'
        )
        self.assertNotIn(STATE_REQUEST_HEADER, response)

    def test_step_response_is_never_cached_and_varies_on_hx_request(self):
        response = self.client.post(
            get_step_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(),
            headers=HTMX_HEADERS,
        )

        # the response carries the state token and the file key
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("HX-Request", response["Vary"])

    def test_loading_a_step_replaces_the_url_instead_of_pushing(self):
        response = self.client.post(
            get_step_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.CHOOSE_VLOPSES)
        )
        self.assertNotIn("HX-Push-Url", response)

    def test_unknown_step_returns_404(self):
        response = self.client.post(
            get_step_url("no-such-step"), data=step_data(), headers=HTMX_HEADERS
        )

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def ensure_draft_is_unavailable(self, response):
        # no content to swap: wizard.js discards the draft and goes to the page
        self.assertEqual(response.status_code, HTTPStatus.NO_CONTENT)
        self.assertEqual(
            response[DRAFT_UNAVAILABLE_HEADER],
            reverse("dsa40_wizard:draft_unavailable"),
        )
        self.assertEqual(response[MAX_STATE_AGE_HEADER], str(MAX_STATE_AGE))
        self.assertNotIn(STATE_REQUEST_HEADER, response)

    def test_tampered_state_token_makes_draft_unavailable(self):
        response = self.client.post(
            get_step_url(WizardStep.REVIEW),
            data={STATE_POST_FIELD: "not-an-encrypted-token"},
            headers=HTMX_HEADERS,
        )

        self.ensure_draft_is_unavailable(response)

    def test_expired_state_token_makes_draft_unavailable(self):
        issued_at = time.time() - MAX_STATE_AGE - 60
        with mock.patch("cryptography.fernet.time.time", return_value=issued_at):
            data = step_data(create_state([self.mastodon.pk]))

        response = self.client.post(
            get_step_url(WizardStep.ENTER_DETAILS), data=data, headers=HTMX_HEADERS
        )

        self.ensure_draft_is_unavailable(response)

    def test_later_step_without_token_makes_draft_unavailable(self):
        # e.g. a step URL opened in another tab: its draft lives in the first tab
        response = self.client.post(
            get_step_url(WizardStep.REVIEW), data=step_data(), headers=HTMX_HEADERS
        )

        self.ensure_draft_is_unavailable(response)

    def test_first_step_without_token_starts_a_new_draft(self):
        response = self.client.post(
            get_step_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response_state(response)["vlopses"], [])

    def test_draft_unavailable_page_names_the_token_ttl(self):
        response = self.client.get(reverse("dsa40_wizard:draft_unavailable"))

        self.assertContains(response, "This draft is no longer available")
        hours = MAX_STATE_AGE // 3600
        self.assertContains(response, f"inactive for more than {hours} hours")

    def test_vlopse_step_preselects_previously_chosen_vlopses(self):
        state = create_state([self.mastodon.pk], {})

        response = self.client.post(
            get_step_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(state),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response.context["form"]["vlopses"].value(), [self.mastodon.pk]
        )

    def test_vlopse_step_rejects_empty_selection(self):
        response = self.client.post(
            get_submit_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(None, {}),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.CHOOSE_VLOPSES)
        )
        self.assertTrue(response.context["form"].has_error("vlopses", code="required"))
        message = VlopseSelectionForm.base_fields["vlopses"].error_messages["required"]
        self.assertContains(response, message)

    def test_vlopse_step_advances_to_questions_and_stores_selection(self):
        response = self.client.post(
            get_submit_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(None, {"vlopses": [self.mastodon.pk]}),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Push-Url"], get_step_url(WizardStep.ENTER_DETAILS)
        )
        self.assertContains(response, "Project title")
        self.assertNotContains(response, "Role in organisation")
        self.assertEqual(response_state(response)["vlopses"], [self.mastodon.pk])

    def test_deselecting_vlopse_drops_answers_that_only_dropped_needed(self):
        state = create_state(
            [self.mastodon.pk, self.tiktok.pk],
            {"email": "a@example.org", "role": "Researcher"},
        )

        response = self.client.post(
            get_submit_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(state, {"vlopses": [self.mastodon.pk]}),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response_state(response)["answers"], {"email": "a@example.org"}
        )

    def test_questions_step_without_vlopses_falls_back_to_selection(self):
        response = self.client.post(
            get_step_url(WizardStep.ENTER_DETAILS),
            data=step_data(create_state([])),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.CHOOSE_VLOPSES)
        )
        self.assertTemplateUsed(response, VlopseSelectionStep.template_name)

    def test_vlopse_step_rejects_vlopse_without_question_mapping(self):
        unmapped = VlopseFactory.create(name="Bluesky")

        response = self.client.post(
            get_submit_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(None, {"vlopses": [self.mastodon.pk, unmapped.pk]}),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.CHOOSE_VLOPSES)
        )
        self.assertTrue(
            response.context["form"].has_error("vlopses", code="unavailable")
        )
        self.assertContains(response, "Applications for Bluesky")
        self.assertEqual(response_state(response)["vlopses"], [])

    def test_deleted_vlopses_are_dropped_from_the_selection(self):
        deleted = VlopseFactory.create(name="Bluesky")
        deleted_pk = deleted.pk
        deleted.delete()

        response = self.client.post(
            get_step_url(WizardStep.ENTER_DETAILS),
            data=step_data(create_state([deleted_pk, self.mastodon.pk])),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.ENTER_DETAILS)
        )
        self.assertEqual(response_state(response)["vlopses"], [self.mastodon.pk])

    def test_later_step_with_only_deleted_vlopses_falls_back_to_selection(self):
        deleted = VlopseFactory.create(name="Bluesky")
        deleted_pk = deleted.pk
        deleted.delete()

        response = self.client.post(
            get_step_url(WizardStep.ENTER_DETAILS),
            data=step_data(create_state([deleted_pk])),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.CHOOSE_VLOPSES)
        )
        self.assertEqual(response_state(response)["vlopses"], [])

    def test_later_step_with_unavailable_vlopse_falls_back_to_selection(self):
        unmapped = VlopseFactory.create(name="Bluesky")
        state = create_state(
            [self.mastodon.pk, unmapped.pk], {"email": "a@example.org"}
        )

        for step in (WizardStep.ENTER_DETAILS, WizardStep.REVIEW, WizardStep.GENERATE):
            with self.subTest(step=step):
                response = self.client.post(
                    get_step_url(step), data=step_data(state), headers=HTMX_HEADERS
                )

                self.assertEqual(
                    response["HX-Replace-Url"], get_step_url(WizardStep.CHOOSE_VLOPSES)
                )
                self.assertContains(response, "Applications for Bluesky")
                self.assertEqual(
                    response.context["form"]["vlopses"].value(),
                    [self.mastodon.pk, unmapped.pk],
                )

    def test_questions_step_rejects_missing_required_answer(self):
        state = create_state([self.mastodon.pk], {})

        response = self.client.post(
            get_submit_url(WizardStep.ENTER_DETAILS),
            data=step_data(state, {"project-title": "Feed ranking audit"}),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.ENTER_DETAILS)
        )
        self.assertContains(response, "This field is required.")
        self.assertEqual(response_state(response)["answers"], {})

    def test_questions_step_advances_to_review_and_stores_answers(self):
        state = create_state([self.mastodon.pk], {})

        response = self.client.post(
            get_submit_url(WizardStep.ENTER_DETAILS),
            data=step_data(state, {"email": "a@example.org"}),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response["HX-Push-Url"], get_step_url(WizardStep.REVIEW))
        self.assertContains(response, "a@example.org")
        self.assertEqual(response_state(response)["answers"]["email"], "a@example.org")

    def test_saving_details_stores_answers_without_validating_them(self):
        DsaQuestionFactory.create(
            key="start", text="Project start", input_type=InputType.DATE_SELECT
        )
        VlopseQuestionFactory.create(
            key="mastodon-start",
            vlopse=self.mastodon,
            required=True,
            input_type=InputType.DATE_SELECT,
        )

        for target, arg in {
            "mastodon-email": "email",
            "mastodon-title": "project-title",
            "mastodon-start": "start",
        }.items():
            MappingRule.objects.create(
                configuration=self.mastodon_config, target=target, args=[arg]
            )

        response = self.client.post(
            get_save_url(WizardStep.ENTER_DETAILS),
            data=step_data(
                create_state([self.mastodon.pk]),
                {"email": "", "project-title": "Audit", "start": "2026-13"},
            ),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertNotIn("HX-Push-Url", response)
        self.assertNotIn("HX-Replace-Url", response)
        # required but empty and invalid answers are kept as entered
        self.assertEqual(
            response_state(response)["answers"],
            {"email": "", "project-title": "Audit", "start": "2026-13"},
        )
        # only the counts, out of band: no form, no errors
        self.assertTemplateUsed(response, "dsa40_wizard/_saved.html")
        self.assertContains(response, 'hx-swap-oob="true"')
        self.assertContains(response, "2/3")
        self.assertNotContains(response, "This field is required.")

    def test_saving_details_before_leaving_shows_the_next_step(self):
        response = self.client.post(
            f"{get_save_url(WizardStep.ENTER_DETAILS)}?next={WizardStep.CHOOSE_VLOPSES}",
            data=step_data(
                create_state([self.mastodon.pk]), {"project-title": "Audit"}
            ),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.CHOOSE_VLOPSES)
        )
        self.assertTemplateUsed(response, VlopseSelectionStep.template_name)
        # a question the request didn't send is stored unanswered
        self.assertEqual(
            response_state(response)["answers"],
            {"email": None, "project-title": "Audit"},
        )

    def test_saving_details_rejects_a_next_step_it_cannot_continue_to(self):
        response = self.client.post(
            f"{get_save_url(WizardStep.ENTER_DETAILS)}?next={WizardStep.REVIEW}",
            data=step_data(create_state([self.mastodon.pk])),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

    def test_only_the_details_step_can_be_saved(self):
        response = self.client.post(
            get_save_url(WizardStep.REVIEW),
            data=step_data(create_state([self.mastodon.pk])),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_review_advances_to_generate(self):
        # every question is stored, unanswered ones empty (QuestionsStep.update_state)
        answers = {"email": "a@example.org", "project-title": ""}
        state = create_state([self.mastodon.pk], answers)

        response = self.client.post(
            get_submit_url(WizardStep.REVIEW),
            data=step_data(state),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response["HX-Push-Url"], get_step_url(WizardStep.GENERATE))
        self.assertIn("application_previews", response.context)
        # answers are untouched: the review submits none
        self.assertEqual(response_state(response)["answers"], answers)

    def test_review_post_with_invalid_stored_answers_falls_back_to_questions(self):
        # a background save stores the empty required e-mail as entered
        answers = {"email": "", "project-title": "Feed ranking audit"}
        state = create_state([self.mastodon.pk], answers)

        response = self.client.post(
            get_submit_url(WizardStep.REVIEW),
            data=step_data(state),
            headers=HTMX_HEADERS,
        )

        # a POST that lands on another step pushes (render_step)
        self.assertEqual(
            response["HX-Push-Url"], get_step_url(WizardStep.ENTER_DETAILS)
        )
        self.assertTemplateUsed(response, QuestionsStep.template_name)
        self.assertEqual(response_state(response)["answers"], answers)

    def test_generate_shows_each_platforms_mapped_answers(self):
        state = create_state(
            [self.mastodon.pk, self.tiktok.pk],
            {"email": "a@example.org", "project-title": "", "role": "PI"},
        )

        response = self.client.post(
            get_step_url(WizardStep.GENERATE),
            data=step_data(state),
            headers=HTMX_HEADERS,
        )

        previews = response.context["application_previews"]
        self.assertEqual([p.vlopse.name for p in previews], ["Mastodon", "TikTok"])
        mastodon, tiktok = ({f.key: f.value for f in p.fields} for p in previews)
        self.assertEqual(
            mastodon, {"mastodon-email": "a@example.org", "mastodon-title": None}
        )
        self.assertEqual(tiktok["tiktok-role"], "PI")
        # the unanswered optional title is empty, not a mapping error
        self.assertFalse(any(f.error for p in previews for f in p.fields))

    @pytest.mark.skip(reason="Upstream refactoring")
    def test_generate_advances_to_submit(self):
        answers = {"email": "a@example.org", "project-title": "Audit"}
        state = create_state([self.mastodon.pk], answers)

        response = self.client.post(
            get_submit_url(WizardStep.GENERATE),
            data=step_data(state),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response["HX-Push-Url"], get_step_url(WizardStep.SUBMIT))
        self.assertTemplateUsed(response, SubmitStep.template_name)

    @pytest.mark.skip(reason="Upstream refactoring")
    def test_submit_with_invalid_stored_answers_falls_back_to_questions(self):
        # a background save stored the empty required e-mail as entered
        state = create_state([self.mastodon.pk], {"email": "", "project-title": ""})

        response = self.client.post(
            get_step_url(WizardStep.SUBMIT),
            data=step_data(state),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(
            response["HX-Replace-Url"], get_step_url(WizardStep.ENTER_DETAILS)
        )

    # def test_review_offers_overrides_only_for_questions_a_platform_asks(self):
    #     answers = {"email": "a@example.org", "project-title": "", "role": "PI"}
    #     state = create_state([self.mastodon.pk, self.tiktok.pk], answers)
    #
    #     response = self.client.post(
    #         get_step_url("review"), data=step_data(state), headers=HTMX_HEADERS
    #     )
    #
    #     rows = {
    #         row.field.name: [o.vlopse.name for o in row.overrides]
    #         for section in response.context["review_sections"]
    #         for row in section.rows
    #     }
    #     self.assertEqual(
    #         rows,
    #         {
    #             "email": ["Mastodon", "TikTok"],
    #             "project-title": ["Mastodon"],
    #             "role": ["TikTok"],
    #         },
    #     )
    #     self.assertContains(response, "Answer differently for TikTok")
    #
    # def test_review_offers_no_overrides_for_a_single_platform(self):
    #     state = create_state(
    #         [self.mastodon.pk], {"email": "a@example.org", "project-title": ""}
    #     )
    #
    #     response = self.client.post(
    #         get_step_url("review"), data=step_data(state), headers=HTMX_HEADERS
    #     )
    #
    #     sections = response.context["review_sections"]
    #     self.assertTrue(all(not r.overrides for s in sections for r in s.rows))
    #
    # def test_generate_applies_overrides_to_their_platform_only(self):
    #     state = create_state(
    #         [self.mastodon.pk, self.tiktok.pk],
    #         {"email": "a@example.org", "project-title": "", "role": "PI"},
    #         overrides={str(self.tiktok.pk): {"email": "tiktok@example.org"}},
    #     )
    #
    #     response = self.client.post(
    #         get_step_url("generate"), data=step_data(state), headers=HTMX_HEADERS
    #     )
    #
    #     mastodon, tiktok = (p.form for p in response.context["application_previews"])
    #     self.assertEqual(mastodon["mastodon-email"].value(), "a@example.org")
    #     self.assertEqual(tiktok["tiktok-email"].value(), "tiktok@example.org")

    def test_review_step_with_missing_or_invalid_stored_answers_falls_back(self):
        for answers in (
            # the questions step never stored the e-mail
            {"project-title": "Feed ranking audit"},
            # a background save stored the empty required e-mail as entered
            {"email": "", "project-title": "Feed ranking audit"},
        ):
            with self.subTest(answers=answers):
                response = self.client.post(
                    get_step_url(WizardStep.REVIEW),
                    data=step_data(create_state([self.mastodon.pk], answers)),
                    headers=HTMX_HEADERS,
                )

                self.assertEqual(
                    response["HX-Replace-Url"], get_step_url(WizardStep.ENTER_DETAILS)
                )
                self.assertContains(response, "Institutional e-mail")

    def test_step_response_carries_wizard_id_file_key_and_max_age(self):
        response = self.client.post(
            get_step_url(WizardStep.CHOOSE_VLOPSES),
            data=step_data(create_state([])),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response[WIZARD_ID_HEADER], "draft-1")
        self.assertEqual(
            response[FILE_KEY_HEADER], encode_file_encryption_key("draft-1")
        )
        self.assertEqual(response[MAX_STATE_AGE_HEADER], str(MAX_STATE_AGE))

    def test_file_and_date_answers_are_stored_and_file_shown_in_review(self):
        DsaQuestionFactory.create(
            key="cv", text="Curriculum Vitae", input_type=InputType.FILE_UPLOAD
        )
        VlopseQuestionFactory.create(
            key="mastodon-cv",
            vlopse=self.mastodon,
            required=True,
            input_type=InputType.FILE_UPLOAD,
        )
        DsaQuestionFactory.create(
            key="start", text="Project start", input_type=InputType.DATE_SELECT
        )
        VlopseQuestionFactory.create(
            key="mastodon-start",
            vlopse=self.mastodon,
            required=True,
            input_type=InputType.DATE_SELECT,
        )
        meta = {
            "name": "cv.pdf",
            "size": 2048,
            "type": "application/pdf",
            "sha256": "b" * 64,
        }

        for target, arg in {
            "mastodon-email": "email",
            "mastodon-cv": "cv",
            "mastodon-start": "start",
        }.items():
            MappingRule.objects.create(
                configuration=self.mastodon_config, target=target, args=[arg]
            )

        response = self.client.post(
            get_submit_url(WizardStep.ENTER_DETAILS),
            data=step_data(
                create_state([self.mastodon.pk]),
                {
                    "email": "a@example.org",
                    "cv": json.dumps(meta),
                    "start": "2026-01-31",
                },
            ),
            headers=HTMX_HEADERS,
        )

        self.assertEqual(response["HX-Push-Url"], get_step_url("review"))
        self.assertContains(response, "cv.pdf (2.0\xa0KB)")
        answers = response_state(response)["answers"]
        self.assertEqual(answers["cv"], meta)
        # the cleaned date goes into the token as an ISO string
        self.assertEqual(answers["start"], "2026-01-31")

    def test_htmx_get_to_a_step_is_not_allowed(self):
        # the token travels in the POST body only, never in a URL
        response = self.client.get(
            get_step_url(WizardStep.CHOOSE_VLOPSES), headers=HTMX_HEADERS
        )

        self.assertEqual(response.status_code, HTTPStatus.METHOD_NOT_ALLOWED)

    def test_post_to_the_plain_step_url_only_shows_the_step(self):
        # e.g. "Back" from Generate: must not confirm the review and move on
        answers = {"email": "a@example.org", "project-title": ""}
        state = create_state([self.mastodon.pk], answers)

        response = self.client.post(
            get_step_url(WizardStep.REVIEW), data=step_data(state), headers=HTMX_HEADERS
        )

        self.assertEqual(response["HX-Replace-Url"], get_step_url(WizardStep.REVIEW))
        self.assertNotIn("HX-Push-Url", response)
        self.assertTemplateUsed(response, ReviewStep.template_name)

    def test_shell_for_a_submit_url_loads_the_plain_step_url(self):
        # a plain page load of .../submit/ must not submit once the shell loads
        response = self.client.get(get_submit_url(WizardStep.REVIEW))

        self.assertContains(response, f'hx-post="{get_step_url("review")}"')
        self.assertNotContains(response, f'hx-post="{get_submit_url("review")}"')


# class SubmitApplicationTests(TestCase):
#     """Generate → submit: the draft becomes the signed-in user's AccessApplication."""
#
#     @classmethod
#     def setUpTestData(cls):
#         VLOPSEQuestion.objects.all().delete()
#         DSAQuestion.objects.all().delete()
#         Vlopse.objects.all().delete()
#         cls.mastodon = VlopseFactory.create(
#             name="Mastodon", modality="form", account_required=False
#         )
#         cls.tiktok = VlopseFactory.create(
#             name="TikTok",
#             modality="email",
#             application_link="mailto:research@tiktok.example",
#         )
#         for key, input_type in [
#             ("email", InputType.TEXT),
#             ("project-title", InputType.FILE_UPLOAD),
#             ("role", InputType.TEXT),
#         ]:
#             DsaQuestionFactory.create(key=key, input_type=input_type)
#         for key, vlopse in [
#             ("mastodon-email", cls.mastodon),
#             ("mastodon-title", cls.mastodon),
#             ("tiktok-email", cls.tiktok),
#             ("tiktok-role", cls.tiktok),
#         ]:
#             VlopseQuestionFactory.create(
#                 key=key, vlopse=vlopse, required=False, input_type=InputType.TEXT
#             )
#         cls.user = UserFactory.create(username="researcher")
#
#     def state(self, **answers) -> WizardState:
#         return create_state(
#             [self.mastodon.pk, self.tiktok.pk],
#             {"email": "a@example.org", "project-title": None, "role": "PI", **answers},
#             overrides={str(self.tiktok.pk): {"email": "tiktok@example.org"}},
#         )
#
#     def submit(self, state: WizardState, files: dict | None = None):
#         return self.client.post(
#             get_submit_url("generate"),
#             data=step_data(state, files),
#             headers=HTMX_HEADERS,
#         )
#
#     def test_anonymous_users_are_asked_to_sign_in_and_cannot_submit(self):
#         page = self.client.post(
#             get_step_url("generate"), data=step_data(self.state()), headers=HTMX_HEADERS
#         )
#         self.assertContains(page, f"{reverse('account_login')}?next=")
#
#         response = self.submit(self.state())
#
#         self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
#         self.assertFalse(ResearchProject.objects.exists())
#
#     def test_submit_step_shows_each_platforms_way_to_apply(self):
#         self.client.force_login(self.user)
#         self.submit(self.state())
#         application = ResearchProject.objects.get()
#
#         response = self.client.get(
#             reverse("dsa40_wizard:submit", args=[application.pk])
#         )
#
#         submissions = {
#             s.platform.vlopse.name: s for s in response.context["submissions"]
#         }
#         self.assertEqual(submissions["Mastodon"].kind, "form")
#         tiktok = submissions["TikTok"]
#         self.assertEqual(tiktok.email_to, "research@tiktok.example")
#         # the override, not the shared e-mail
#         self.assertIn("tiktok@example.org", tiktok.email_body)
#         self.assertNotIn("a@example.org", tiktok.email_body)
