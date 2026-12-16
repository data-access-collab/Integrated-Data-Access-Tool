from __future__ import annotations

import json

import pytest
from django import forms
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from django.utils.html import escape

from idat.core.forms.fields import YesNoField
from idat.dsa40_form_handler.models import (
    InputType,
    QuestionCategory,
    VLOPSEMappingConfiguration,
)
from idat.dsa40_form_handler.tests.factories import DsaQuestionFactory
from idat.dsa40_wizard.forms import (
    ClientFileField,
    FormQuestion,
    QuestionsForm,
    VlopseSelectionForm,
    add_controlling_questions,
    get_question_field,
)
from idat.dsa40_wizard.sections import SECTION_META
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory


class QuestionsFormTests(SimpleTestCase):
    def test_questions_form_requires_only_required_questions(self):
        required = DsaQuestionFactory.build(key="email", input_type=InputType.TEXT)
        optional = DsaQuestionFactory.build(key="nickname", input_type=InputType.TEXT)
        config = [FormQuestion(required, True), FormQuestion(optional, False)]

        with_required = QuestionsForm(
            data={"email": "a@example.org"}, form_questions=config
        )
        without_required = QuestionsForm(
            data={"nickname": "ada"}, form_questions=config
        )

        self.assertTrue(with_required.is_valid())
        self.assertFalse(without_required.is_valid())
        self.assertIn("email", without_required.errors)

    def test_questions_form_prefills_stored_answers(self):
        question = DsaQuestionFactory.build(key="email", input_type=InputType.TEXT)

        form = QuestionsForm(
            form_questions=[FormQuestion(question, True)],
            initial={"email": "a@example.org"},
        )

        self.assertEqual(form["email"].value(), "a@example.org")

    def test_selection_question_accepts_flat_option_list(self):
        question = DsaQuestionFactory.build(
            key="role",
            input_type=InputType.SELECTION,
            config={"type": "selection", "options": ["PI", "Co-PI"]},
        )
        config = [FormQuestion(question, True)]

        valid = QuestionsForm(data={"role": "Co-PI"}, form_questions=config)
        invalid = QuestionsForm(data={"role": "Maybe"}, form_questions=config)

        self.assertTrue(valid.is_valid())
        self.assertFalse(invalid.is_valid())


class ClientFileFieldTests(SimpleTestCase):
    def file_meta(self, **overrides) -> dict:
        return {
            "name": "cv.pdf",
            "size": 1024,
            "type": "application/pdf",
            "sha256": "a" * 64,
            **overrides,
        }

    def test_accepts_metadata_as_json_or_dict(self):
        field = ClientFileField()

        self.assertEqual(field.clean(json.dumps(self.file_meta())), self.file_meta())
        self.assertEqual(field.clean(self.file_meta()), self.file_meta())

    def test_rejects_malformed_metadata(self):
        field = ClientFileField()
        for value in [
            "not json",
            "[]",
            self.file_meta(sha256="xyz"),
            self.file_meta(size="1024"),
            self.file_meta(size=0),
            self.file_meta(name=""),
            self.file_meta(name="x" * 256),
            self.file_meta(name=1),
            self.file_meta(type=1),
            self.file_meta(type="x" * 256),
            self.file_meta(size=-1),
            self.file_meta(sha256="A" * 64),
            self.file_meta(extra="field"),
            {"name": "cv.pdf", "size": 1024},
        ]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                field.clean(value)

    def test_empty_value_is_rejected_only_when_required(self):
        with self.assertRaises(ValidationError):
            ClientFileField().clean("")
        self.assertIsNone(ClientFileField(required=False).clean(""))

    def test_widget_submits_metadata_only_via_hidden_input(self):
        question = DsaQuestionFactory.build(key="cv", input_type=InputType.FILE_UPLOAD)
        form = QuestionsForm(
            form_questions=[FormQuestion(question, True)],
            initial={"cv": self.file_meta()},
        )

        html = str(form["cv"])

        value = escape(json.dumps(self.file_meta()))
        self.assertInHTML(
            f'<input type="hidden" name="cv" value="{value}" x-ref="metadataInput">',
            html,
        )
        self.assertNotIn('type="file" name=', html)
        self.assertNotIn("required", html)
        # the default types
        self.assertIn('accept=".pdf,.docx"', html)

    def test_widget_passes_the_fields_types_to_the_browser(self):
        field = ClientFileField(types=(".png", ".txt"))

        html = field.widget.render("file", None)

        self.assertIn('accept=".png,.txt"', html)
        types = escape(json.dumps({".png": "image/png", ".txt": "text/plain"}))
        self.assertIn(f'data-types="{types}"', html)

    def test_unknown_types_are_rejected(self):
        with self.assertRaisesMessage(ValueError, ".exe"):
            ClientFileField(types=(".pdf", ".exe"))


def text_question(key: str, category: str):
    return DsaQuestionFactory.build(
        key=key, input_type=InputType.TEXT, category=category
    )


class QuestionsFormSectionsTests(SimpleTestCase):
    def make_form(self, questions, data=None, initial=None):
        return QuestionsForm(
            data=data,
            form_questions=[FormQuestion(q, True) for q in questions],
            initial=initial,
        )

    def test_sections_follow_category_order_with_other_last(self):
        form = self.make_form(
            [
                text_question("misc", QuestionCategory.GENERAL),
                text_question("title", QuestionCategory.RESEARCH_PROJECT),
                text_question("email", QuestionCategory.CONTACT),
                text_question("question", QuestionCategory.RESEARCH_PROJECT),
            ]
        )

        self.assertEqual(
            [(s.category, [f.name for f in s.fields]) for s in form.sections],
            [
                ("contact_details", ["email"]),
                ("research_project", ["title", "question"]),
                ("general", ["misc"]),
            ],
        )
        self.assertEqual(form.sections[-1].label, "Other")
        self.assertEqual(form.sections[0].label, "Contact details")

    def test_unknown_category_is_shown_under_other(self):
        form = self.make_form(
            [
                text_question("email", QuestionCategory.CONTACT),
                text_question("legacy", "no_such_category"),
            ]
        )

        self.assertEqual(
            [(s.category, [f.name for f in s.fields]) for s in form.sections],
            [("contact_details", ["email"]), ("general", ["legacy"])],
        )

    def test_every_category_has_section_meta(self):
        self.assertEqual(set(SECTION_META), set(QuestionCategory))

    def test_sections_link_their_neighbours(self):
        form = self.make_form(
            [
                text_question("email", QuestionCategory.CONTACT),
                text_question("title", QuestionCategory.RESEARCH_PROJECT),
                text_question("terms", QuestionCategory.LEGAL),
            ]
        )
        first, middle, last = form.sections

        self.assertIsNone(first.previous)
        self.assertIs(first.next, middle)
        self.assertIs(middle.previous, first)
        self.assertIs(middle.next, last)
        self.assertIsNone(last.next)

    def test_section_counts_answered_fields(self):
        form = self.make_form(
            [
                text_question("email", QuestionCategory.CONTACT),
                text_question("phone", QuestionCategory.CONTACT),
                text_question("name", QuestionCategory.CONTACT),
                text_question("title", QuestionCategory.RESEARCH_PROJECT),
            ],
            initial={"email": "a@example.org", "phone": "  ", "title": "Audit"},
        )
        contact, project = form.sections

        self.assertEqual((contact.answered, contact.total), (1, 3))
        self.assertFalse(contact.complete)
        self.assertTrue(project.complete)

    def test_initial_section_is_the_first_with_errors(self):
        questions = [
            text_question("email", QuestionCategory.CONTACT),
            text_question("title", QuestionCategory.RESEARCH_PROJECT),
        ]
        unbound = self.make_form(questions)
        invalid = self.make_form(questions, data={"email": "a@example.org"})
        invalid.is_valid()

        self.assertEqual(unbound.initial_section, "contact_details")
        self.assertEqual(invalid.initial_section, "research_project")
        self.assertTrue(invalid.sections[1].has_errors)


class QuestionFieldComponentTests(SimpleTestCase):
    def test_yes_no_selection_in_any_order_becomes_yes_no_field(self):
        yes_no = DsaQuestionFactory.build(
            input_type=InputType.SELECTION,
            config={"type": "selection", "options": ["Yes", "No"]},
        )
        no_yes = DsaQuestionFactory.build(
            input_type=InputType.SELECTION,
            config={"type": "selection", "options": ["No", "Yes"]},
        )
        other = DsaQuestionFactory.build(
            input_type=InputType.SELECTION,
            config={"type": "selection", "options": ["Yes", "No", "Maybe"]},
        )

        self.assertIsInstance(get_question_field(yes_no), YesNoField)
        self.assertIsInstance(get_question_field(no_yes), YesNoField)
        self.assertNotIsInstance(get_question_field(other), YesNoField)

    def test_selection_without_options_falls_back_to_text(self):
        for input_type in (InputType.SELECTION, InputType.MULTI_SELECT):
            question = DsaQuestionFactory.build(
                key="research-keywords", input_type=input_type
            )
            with (
                self.subTest(input_type=input_type),
                self.assertLogs("idat.dsa40_wizard.forms", "WARNING") as logs,
            ):
                form = QuestionsForm(form_questions=[FormQuestion(question, True)])

                self.assertIs(type(form.fields["research-keywords"]), forms.CharField)
                self.assertEqual(form["research-keywords"].component, "text")
                self.assertIn("research-keywords", logs.output[0])

    def test_bound_fields_name_their_component(self):
        questions = [
            DsaQuestionFactory.build(key="name", input_type=InputType.TEXT),
            DsaQuestionFactory.build(key="country", input_type=InputType.ISO_3166_1),
            DsaQuestionFactory.build(key="cv", input_type=InputType.FILE_UPLOAD),
            DsaQuestionFactory.build(key="start", input_type=InputType.DATE_SELECT),
            DsaQuestionFactory.build(
                key="role",
                input_type=InputType.SELECTION,
                config={"type": "selection", "options": ["PI", "Co-PI"]},
            ),
            DsaQuestionFactory.build(
                key="risks",
                input_type=InputType.MULTI_SELECT,
                config={"type": "selection", "options": ["A", "B"]},
            ),
            DsaQuestionFactory.build(
                key="ethics",
                input_type=InputType.SELECTION,
                config={"type": "selection", "options": ["Yes", "No"]},
            ),
            DsaQuestionFactory.build(key="misc", input_type="no_such_type"),
        ]
        form = QuestionsForm(form_questions=[FormQuestion(q, True) for q in questions])

        self.assertEqual(
            {f.name: f.component for f in form},
            {
                "name": "text",
                "country": "country",
                "cv": "file",
                "start": "date",
                "role": "select",
                "risks": "multi-select",
                "ethics": "yes-no",
                "misc": "text",
            },
        )


def mapped_vlopse(**fields: object) -> Vlopse:
    """A VLOPSE the picker offers: one with a question mapping."""
    vlopse = VlopseFactory.create(**fields)
    VLOPSEMappingConfiguration.objects.create(vlopse=vlopse)
    return vlopse


@pytest.mark.django_db
def test_picker_offers_only_active_vlopses_with_a_mapping():
    Vlopse.objects.all().delete()
    offered = mapped_vlopse(name="TikTok")
    mapped_vlopse(name="Meta", active=False)
    VlopseFactory.create(name="Temu")

    assert list(VlopseSelectionForm().fields["vlopses"].queryset) == [offered]


@pytest.mark.django_db
def test_platform_groups_follow_type_order_and_skip_empty_types():
    Vlopse.objects.all().delete()
    mapped_vlopse(name="Zalando", platform_type=Vlopse.PlatformType.MARKETPLACE)
    mapped_vlopse(name="TikTok", platform_type=Vlopse.PlatformType.SOCIAL_MEDIA)
    mapped_vlopse(name="Amazon", platform_type=Vlopse.PlatformType.MARKETPLACE)

    groups = VlopseSelectionForm().platform_groups

    assert [g.type for g in groups] == ["social_media", "marketplace"]
    assert groups[1].members == "Amazon, Zalando"
    assert [c.data["value"].instance.name for c in groups[1].choices] == [
        "Amazon",
        "Zalando",
    ]


@pytest.mark.django_db
def test_platform_groups_open_with_selection_or_default_type():
    Vlopse.objects.all().delete()
    mapped_vlopse(name="TikTok", platform_type=Vlopse.PlatformType.SOCIAL_MEDIA)
    mapped_vlopse(name="Bing", platform_type=Vlopse.PlatformType.SEARCH_ENGINE)
    zalando = mapped_vlopse(
        name="Zalando", platform_type=Vlopse.PlatformType.MARKETPLACE
    )
    mapped_vlopse(name="Wikipedia", platform_type=Vlopse.PlatformType.KNOWLEDGE)

    groups = VlopseSelectionForm(data={"vlopses": [zalando.pk]}).platform_groups

    assert {g.type: g.open for g in groups} == {
        "social_media": True,
        "search_engine": True,
        "marketplace": True,
        "knowledge": False,
    }


@pytest.mark.django_db
def test_platform_groups_open_the_only_group():
    Vlopse.objects.all().delete()
    mapped_vlopse(name="Wikipedia", platform_type=Vlopse.PlatformType.KNOWLEDGE)
    mapped_vlopse(name="Other", platform_type=Vlopse.PlatformType.OTHER)
    assert [g.open for g in VlopseSelectionForm().platform_groups] == [False, False]

    Vlopse.objects.filter(name="Wikipedia").delete()
    assert [g.open for g in VlopseSelectionForm().platform_groups] == [True]


class ShowWhenTests(SimpleTestCase):
    """Questions asked only while another one has given values (show_when)."""

    def question(
        self,
        key,
        input_type=InputType.TEXT,
        options=None,
        show_when=None,
        category="collaboration",
    ):
        config = {"type": "selection", "options": options} if options else None
        return DsaQuestionFactory.build(
            key=key,
            input_type=input_type,
            config=config,
            show_when=show_when,
            category=category,
        )

    def collab(self):
        binary = self.question("collab-binary", InputType.SELECTION, ["Yes", "No"])
        when_yes = {"question": "collab-binary", "values": ["Yes"]}
        listing = self.question("collab-list", show_when=when_yes)
        lead = self.question(
            "collab-lead", InputType.SELECTION, ["Yes", "No"], show_when=when_yes
        )
        name = self.question("org-name")
        return [
            FormQuestion(listing, True),
            FormQuestion(name, True),
            FormQuestion(binary, True),
            FormQuestion(lead, True),
        ]

    def role(self, input_type=InputType.SELECTION):
        role = self.question(
            "org-role", input_type, ["Professor", "Other"], category="affiliation"
        )
        # in another section on purpose: it shows under org-role anyway
        other = self.question(
            "org-role-other",
            show_when={"question": "org-role", "values": ["Other"]},
            category="general",
        )
        return [FormQuestion(other, True), FormQuestion(role, True)]

    def test_dependents_are_required_only_while_shown(self):
        yes = QuestionsForm(
            data={"collab-binary": "true", "collab-list": "", "org-name": "X"},
            form_questions=self.collab(),
        )
        no = QuestionsForm(
            data={"collab-binary": "false", "collab-list": "", "org-name": "X"},
            form_questions=self.collab(),
        )

        self.assertFalse(yes.is_valid())
        self.assertIn("collab-list", yes.errors)
        self.assertIn("collab-lead", yes.errors)
        self.assertTrue(no.is_valid(), no.errors)

    def test_hidden_answers_are_cleared(self):
        form = QuestionsForm(
            data={
                "collab-binary": "false",
                "collab-list": "Ada, TU Berlin",
                "collab-lead": "true",
                "org-name": "X",
            },
            form_questions=self.collab(),
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["collab-list"], "")
        self.assertEqual(form.cleaned_data["collab-lead"], "")

    def test_other_text(self):
        chosen = QuestionsForm(
            data={"org-role": "Other", "org-role-other": ""}, form_questions=self.role()
        )
        stale = QuestionsForm(
            data={"org-role": "Professor", "org-role-other": "Data journalist"},
            form_questions=self.role(),
        )

        self.assertIn("org-role-other", chosen.errors)
        self.assertTrue(stale.is_valid(), stale.errors)
        self.assertEqual(stale.cleaned_data["org-role-other"], "")

    def test_multi_select_other(self):
        form = QuestionsForm(
            data={"org-role": ["Professor", "Other"], "org-role-other": ""},
            form_questions=self.role(InputType.MULTI_SELECT),
        )

        self.assertIn("org-role-other", form.errors)

    def test_dependents_move_under_their_question(self):
        form = QuestionsForm(
            initial={"collab-binary": "Yes"}, form_questions=self.collab()
        )
        [section] = form.sections

        rows = [(f.name, d and d.shown) for f, d in section.rows]
        self.assertEqual(
            rows,
            [
                ("org-name", None),
                ("collab-binary", None),
                ("collab-list", True),
                ("collab-lead", True),
            ],
        )
        self.assertEqual(section.total, 4)

    def test_chains_move_together(self):
        ask = self.question("prev-application", InputType.SELECTION, ["Yes", "No"])
        affil = self.question(
            "org-affil-binary",
            InputType.SELECTION,
            ["Yes", "No"],
            show_when={"question": "prev-application", "values": ["Yes"]},
        )
        org = self.question(
            "org-type", show_when={"question": "org-affil-binary", "values": ["Yes"]}
        )
        name = self.question("org-name")
        questions = [FormQuestion(q, True) for q in (org, affil, name, ask)]
        form = QuestionsForm(form_questions=questions)

        self.assertEqual(
            [f.name for f in form.sections[0].fields],
            ["org-name", "prev-application", "org-affil-binary", "org-type"],
        )

    def test_not_asked_lists_hidden_questions_with_their_default(self):
        questions = self.collab()
        questions[0].question.when_hidden = "No collaborations are planned"
        form = QuestionsForm(initial={"collab-binary": "No"}, form_questions=questions)

        self.assertEqual(
            form.not_asked(),
            {"collab-list": "No collaborations are planned", "collab-lead": ""},
        )
        self.assertEqual(
            form.sections[0].dependents["collab-list"].when_hidden,
            "No collaborations are planned",
        )

    def test_hidden_dependents_are_not_counted_or_reviewed(self):
        form = QuestionsForm(
            initial={"collab-binary": "No"}, form_questions=self.collab()
        )
        [section] = form.sections

        self.assertEqual(
            [f.name for f in section.review_fields], ["org-name", "collab-binary"]
        )
        self.assertEqual(section.total, 2)

    def test_dependent_in_another_section_stays_there(self):
        form = QuestionsForm(initial={"org-role": "Other"}, form_questions=self.role())
        affiliation, general = form.sections

        self.assertEqual([f.name for f, _d in affiliation.rows], ["org-role"])
        [(field, dependent)] = general.rows
        self.assertEqual(field.name, "org-role-other")
        self.assertTrue(dependent.shown)

    def test_chains_hide_with_their_question(self):
        ask = self.question("prev-application", InputType.SELECTION, ["Yes", "No"])
        affil = self.question(
            "org-affil-binary",
            InputType.SELECTION,
            ["Yes", "No"],
            show_when={"question": "prev-application", "values": ["Yes"]},
        )
        org = self.question(
            "org-type", show_when={"question": "org-affil-binary", "values": ["Yes"]}
        )
        questions = [FormQuestion(q, True) for q in (ask, affil, org)]
        form = QuestionsForm(
            data={"prev-application": "false", "org-affil-binary": "true"},
            form_questions=questions,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertFalse(form.is_shown("org-type"))
        self.assertEqual([f.name for f in form.sections[0].asked], ["prev-application"])

    def test_rule_without_its_question_in_the_form_does_not_apply(self):
        listing = self.collab()[0]
        form = QuestionsForm(data={"collab-list": ""}, form_questions=[listing])

        self.assertEqual(form.rules, {})
        self.assertIn("collab-list", form.errors)

    def test_loops_are_ignored(self):
        a = self.question("a", show_when={"question": "b", "values": ["x"]})
        b = self.question("b", show_when={"question": "a", "values": ["x"]})
        with self.assertLogs("idat.dsa40_wizard.forms", "WARNING"):
            form = QuestionsForm(
                form_questions=[FormQuestion(a, True), FormQuestion(b, True)]
            )

        self.assertTrue(form.is_shown("a") or form.is_shown("b"))


class ShowWhenAndOrTests(SimpleTestCase):
    """show_when with several conditions: {"all": [...]} (AND), {"any": [...]} (OR)."""

    def questions(self, match):
        def q(key, options=None, show_when=None):
            config = {"type": "selection", "options": options} if options else None
            return DsaQuestionFactory.build(
                key=key,
                input_type=InputType.SELECTION if options else InputType.TEXT,
                config=config,
                show_when=show_when,
                category="collaboration",
            )

        binary = q("collab-binary", ["Yes", "No"])
        kind = q("org-type", ["Academic", "Nonprofit /NGO", "Other"])
        rule = {
            match: [
                {"question": "collab-binary", "values": ["Yes"]},
                {"question": "org-type", "values": ["Nonprofit /NGO", "Other"]},
            ]
        }
        listing = q("collab-list", show_when=rule)
        return [FormQuestion(x, True) for x in (binary, kind, listing)]

    def shown(self, match, binary, kind):
        form = QuestionsForm(
            initial={"collab-binary": binary, "org-type": kind},
            form_questions=self.questions(match),
        )
        return form.is_shown("collab-list")

    def test_all(self):
        self.assertTrue(self.shown("all", "Yes", "Other"))
        self.assertFalse(self.shown("all", "Yes", "Academic"))
        self.assertFalse(self.shown("all", "No", "Other"))

    def test_any(self):
        self.assertTrue(self.shown("any", "Yes", "Academic"))
        self.assertTrue(self.shown("any", "No", "Nonprofit /NGO"))
        self.assertFalse(self.shown("any", "No", "Academic"))

    def test_rule_json_has_every_condition(self):
        form = QuestionsForm(
            initial={"collab-binary": "Yes", "org-type": "Other"},
            form_questions=self.questions("all"),
        )
        dependent = form.sections[0].dependents["collab-list"]

        self.assertTrue(dependent.shown)
        self.assertEqual(
            json.loads(dependent.rule_json),
            {
                "match": "all",
                "conditions": [
                    {"question": "collab-binary", "values": ["Yes"]},
                    {"question": "org-type", "values": ["Nonprofit /NGO", "Other"]},
                ],
            },
        )

    def test_conditions_on_questions_outside_the_form_are_dropped(self):
        binary, _kind, listing = self.questions("any")
        form = QuestionsForm(
            initial={"collab-binary": "No"}, form_questions=[binary, listing]
        )

        self.assertEqual(form.rules["collab-list"].questions, ["collab-binary"])
        self.assertFalse(form.is_shown("collab-list"))

    def test_bound_and_cleared(self):
        form = QuestionsForm(
            data={"collab-binary": "true", "org-type": "Academic", "collab-list": "x"},
            form_questions=self.questions("all"),
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["collab-list"], "")

    @pytest.mark.skip(reason="needs adjustment removed question service")
    def test_every_conditions_question_is_added(self):
        binary, kind, listing = (fq.question for fq in self.questions("all"))
        service = AddControllingQuestionsTests.Service([binary, kind])

        result = add_controlling_questions([FormQuestion(listing, True)], service)

        self.assertEqual(
            [fq.question.key for fq in result],
            ["collab-binary", "org-type", "collab-list"],
        )


@pytest.mark.skip(reason="needs adjustment removed question service")
class AddControllingQuestionsTests(SimpleTestCase):
    class Service:
        def __init__(self, questions):
            self.questions = {q.key: q for q in questions}

        def get_all_unified_for(self, keys):
            return [self.questions[k] for k in keys if k in self.questions]

    def test_adds_the_question_a_dependent_needs(self):
        binary = DsaQuestionFactory.build(key="collab-binary")
        affil = DsaQuestionFactory.build(key="prev-application")
        binary.show_when = {"question": "prev-application", "values": ["Yes"]}
        listing = DsaQuestionFactory.build(
            key="collab-list",
            show_when={"question": "collab-binary", "values": ["Yes"]},
        )
        name = DsaQuestionFactory.build(key="org-name")
        service = self.Service([binary, affil])

        result = add_controlling_questions(
            [FormQuestion(name, False), FormQuestion(listing, True)], service
        )

        self.assertEqual(
            [(fq.question.key, fq.required) for fq in result],
            [
                ("org-name", False),
                ("prev-application", True),
                ("collab-binary", True),
                ("collab-list", True),
            ],
        )

    def test_keeps_questions_already_asked(self):
        binary = DsaQuestionFactory.build(key="collab-binary")
        listing = DsaQuestionFactory.build(
            key="collab-list",
            show_when={"question": "collab-binary", "values": ["Yes"]},
        )
        questions = [FormQuestion(binary, False), FormQuestion(listing, True)]

        self.assertEqual(
            add_controlling_questions(questions, self.Service([])), questions
        )
