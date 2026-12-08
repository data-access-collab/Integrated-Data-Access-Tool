from __future__ import annotations

from django.test import SimpleTestCase, TestCase
from django.utils.datastructures import MultiValueDict

from idat.dsa40_form_handler.form_field_types import ListConfig
from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    MappingRule,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.schema import Answer
from idat.dsa40_form_handler.services.question_seed import upsert_dsa_questions
from idat.dsa40_form_handler.validation.mapping import Mapping
from idat.dsa40_form_handler.validation.operator import (
    NoopOperator,
    get_operator_by_identifier,
)
from idat.dsa40_form_handler.validation.transform import Transformation, entry_lines
from idat.dsa40_wizard.forms import FormQuestion, QuestionsForm
from idat.dsa40_wizard.lists import (
    ListField,
    ListOptions,
    fold_entry_questions,
    list_options,
)
from idat.dsa40_wizard.services.preview import build_mapping_input
from idat.dsa40_wizard.steps import WizardStep, get_step_url
from idat.dsa40_wizard.tests.test_views import HTMX_HEADERS, create_state, step_data
from idat.vlopse.models import Vlopse
from idat.vlopse.tests.factories import VlopseFactory

CONFIG = {
    "type": "list",
    "entries": [
        {"key": "c-email"},
        {"key": "c-google"},
        {"key": "c-gmail"},
        {"key": "c-first", "width": "half"},
        {"key": "c-last", "width": "half"},
    ],
    "noun": "researcher",
    "add_label": "Add researcher",
    "name_from": ["c-first", "c-last"],
}


def entry_questions() -> list[FormQuestion]:
    return [
        FormQuestion(DSAQuestion(key="c-email", text="E-mail"), True),
        FormQuestion(
            DSAQuestion(
                key="c-google",
                text="Google account?",
                input_type=InputType.SELECTION,
                config={"type": "selection", "options": ["Yes", "No"]},
            ),
            False,
        ),
        FormQuestion(
            DSAQuestion(
                key="c-gmail",
                text="Google e-mail",
                show_when={"question": "c-google", "values": ["No"]},
            ),
            True,
        ),
        FormQuestion(DSAQuestion(key="c-first", text="First name"), True),
        FormQuestion(DSAQuestion(key="c-last", text="Last name"), False),
    ]


def list_field(**kwargs) -> ListField:
    return ListField(
        config=ListConfig.model_validate(CONFIG),
        entry_questions=entry_questions(),
        **kwargs,
    )


ADA = {"c-email": "ada@uni.example", "c-google": "Yes", "c-first": "Ada", "c-last": "L"}


class ListFieldTests(SimpleTestCase):
    def test_collects_entries_in_number_order_with_gaps(self):
        data = MultiValueDict(
            {
                "team-5": [""],
                "team-5-c-email": ["b@uni.example"],
                "team-5-c-first": ["Bo"],
                "team-0": [""],
                "team-0-c-email": ["ada@uni.example"],
                "team-0-c-first": ["Ada"],
            }
        )
        entries = list_field().widget.value_from_datadict(data, {}, "team")

        self.assertEqual([e["c-first"] for e in entries], ["Ada", "Bo"])
        self.assertEqual(entries[0]["c-email"], "ada@uni.example")

    def test_stored_entries_are_taken_as_they_are(self):
        widget = list_field().widget
        self.assertEqual(widget.value_from_datadict({"team": [ADA]}, {}, "team"), [ADA])

    def test_clean_drops_blank_entries_and_keeps_answers(self):
        cleaned = list_field().clean([ADA, {"c-email": "", "c-first": ""}])

        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned[0]["c-first"], "Ada")
        self.assertEqual(cleaned[0]["c-gmail"], "")  # follow-up not asked: cleared

    def test_follow_up_is_required_only_after_its_answer(self):
        field = list_field()
        with self.assertRaisesMessage(Exception, "1 entry has answers to fix."):
            field.clean([{**ADA, "c-google": "No"}])
        cleaned = field.clean([{**ADA, "c-google": "No", "c-gmail": "ada@gmail.com"}])
        self.assertEqual(cleaned[0]["c-gmail"], "ada@gmail.com")

    def test_required_list_needs_an_entry(self):
        with self.assertRaisesMessage(Exception, "Add at least one researcher."):
            list_field(required=True).clean([{"c-email": ""}])
        self.assertEqual(list_field(required=False).clean([]), [])

    def test_at_most_the_lowest_platform_maximum(self):
        field = list_field(options=ListOptions(max_entries=1, max_platform="Google"))
        with self.assertRaisesMessage(Exception, "At most 1 entries are possible."):
            field.clean([ADA, ADA])

    def test_entries_show_name_status_and_layout(self):
        form = self.form(initial={"team": [ADA, {"c-first": "Bo"}]})
        first, second = form["team"].entry_forms

        self.assertEqual(first.prefix, "team-0")
        self.assertEqual(first.title, "Ada L")
        self.assertEqual(first.status, "complete")
        self.assertEqual(second.status, "incomplete")
        self.assertEqual((second.required_answered, second.required_total), (1, 2))
        # first + last name share a row; the Google e-mail follows up its trigger
        rows = [([f.name for f, _ in r.fields], r.follow_up) for r in first.rows]
        self.assertIn((["c-first", "c-last"], False), rows)
        self.assertIn((["c-gmail"], True), rows)
        self.assertIn("team-0-c-google", first.rows[2].fields[0][1].rule_json)
        self.assertFalse(first.open)

    def test_an_entry_to_fix_opens_first(self):
        form = self.form(data={"team-0-c-email": "x", "team-3-c-first": ""})
        form.is_valid()
        entries = form["team"].entry_forms
        self.assertEqual([e.prefix for e in entries], ["team-0", "team-1"])
        self.assertTrue(entries[0].open)
        self.assertEqual(entries[0].status, "error")

    def test_renders_the_item_block(self):
        form = self.form(initial={"team": [ADA]})
        html = form["team"].as_field_group()

        self.assertIn("Add researcher", html)
        self.assertIn('name="team-0-c-email"', html)
        self.assertIn('name="team-__prefix__-c-email"', html)  # the blank entry
        self.assertIn("Ada L", html)

    @staticmethod
    def form(**kwargs) -> QuestionsForm:
        form = QuestionsForm(form_questions=[], **kwargs)
        form.fields["team"] = list_field(label="Team", required=False)
        return form


class MappingEntriesTests(SimpleTestCase):
    def test_entry_lines_take_the_rules_entry_questions(self):
        lines = entry_lines(
            [ADA, {"c-first": "Bo", "c-email": ""}], ["c-first", "c-last", "c-email"]
        )
        self.assertEqual(lines, ["Ada · L · ada@uni.example", "Bo"])

    def test_operators_without_entries_get_one_line_per_entry(self):
        transformation = Transformation(
            Mapping("p1", ["team"]),
            get_operator_by_identifier("join-comma"),
            item_fields=["c-first", "c-last"],
        )
        answer = Answer(question_id="team", value=[ADA, {"c-first": "Bo"}])
        self.assertEqual(transformation.transform([answer]), "Ada · L, Bo")

    def test_id_joins_entries_by_line(self):
        transformation = Transformation(
            Mapping("p1", ["team"]), NoopOperator(), item_fields=["c-first"]
        )
        answer = Answer(question_id="team", value=[ADA, {"c-first": "Bo"}])
        self.assertEqual(transformation.transform([answer]), "Ada\nBo")

    def test_entry_questions_get_the_answers_of_all_entries(self):
        mapping_input = build_mapping_input(
            {"team": [ADA, {**ADA, "c-first": "Bo"}, {"c-first": ""}]}, {}
        )
        self.assertEqual(mapping_input["c-first"].value, ["Ada", "Bo"])
        self.assertEqual(mapping_input["c-email"].value, ["ada@uni.example"])


class ListQuestionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.team = DSAQuestion.objects.create(
            key="team", text="Team", input_type=InputType.LIST, config=CONFIG
        )
        for fq in entry_questions():
            fq.question.save()
        cls.other = DSAQuestion.objects.create(key="other", text="Other")
        cls.vlopse = VlopseFactory.create(name="Search")
        config = VLOPSEMappingConfiguration.objects.create(vlopse=cls.vlopse)
        for key, required in (("s1", True), ("s2", False), ("s3", True)):
            VLOPSEQuestion.objects.create(
                key=key, text=key, vlopse=cls.vlopse, required=required
            )
        MappingRule.objects.create(
            configuration=config,
            target="s1",
            args=["team"],
            item_fields=["c-first", "c-email"],
            max_items=9,
        )
        MappingRule.objects.create(
            configuration=config, target="s2", args=["team"], item_fields=["c-last"]
        )
        MappingRule.objects.create(configuration=config, target="s3", args=["c-gmail"])

    def test_entry_questions_are_asked_within_their_list(self):
        folded = fold_entry_questions(
            [
                FormQuestion(self.other, False),
                FormQuestion(DSAQuestion.objects.get(key="c-first"), False),
                FormQuestion(DSAQuestion.objects.get(key="c-email"), True),
                FormQuestion(self.team, False),
            ]
        )
        self.assertEqual(
            [(fq.question.key, fq.required) for fq in folded],
            [("other", False), ("team", True)],
        )

    def test_list_options_from_the_platforms_rules(self):
        options = list_options([self.vlopse.pk], [FormQuestion(self.team, True)])

        self.assertEqual(
            options["team"],
            ListOptions(frozenset({"c-first", "c-email", "c-gmail"}), 9, "Search"),
        )

    def test_questions_form_builds_the_list_field(self):
        form = QuestionsForm(
            form_questions=[FormQuestion(self.team, True)],
            list_options=list_options(
                [self.vlopse.pk], [FormQuestion(self.team, True)]
            ),
        )
        field = form.fields["team"]

        self.assertIsInstance(field, ListField)
        self.assertEqual(
            {fq.question.key: fq.required for fq in field.entry_questions},
            {
                "c-email": True,
                "c-google": False,
                "c-gmail": True,
                "c-first": True,
                "c-last": False,
            },
        )


class QuestionSeedTests(TestCase):
    def test_upserts_questions_with_list_config(self):
        DSAQuestion.objects.create(key="seed-a", text="old")
        entries = [
            {"id": "seed-a", "text_en": "A", "category": "general", "type": "text"},
            {
                "id": "seed-list",
                "text_en": "List",
                "category": "collaboration",
                "type": "list",
                "list": CONFIG,
                "show_when": {"question": "seed-a", "values": ["Yes"]},
                "when_hidden": "None",
            },
        ]
        self.assertEqual(upsert_dsa_questions(DSAQuestion, entries), (1, 1))
        self.assertEqual(DSAQuestion.objects.get(key="seed-a").text, "A")
        seeded = DSAQuestion.objects.get(key="seed-list")
        self.assertEqual(seeded.input_type, InputType.LIST)
        self.assertEqual(seeded.config["noun"], "researcher")
        self.assertEqual(seeded.when_hidden, "None")


class GenerateWithListsTests(TestCase):
    """The whole path: list answers in the wizard state, mapped on Generate."""

    @classmethod
    def setUpTestData(cls):
        # replace the questions and platforms seeded by the data migrations
        VLOPSEQuestion.objects.all().delete()
        DSAQuestion.objects.all().delete()
        Vlopse.objects.all().delete()
        DSAQuestion.objects.create(
            key="team", text="Team", input_type=InputType.LIST, config=CONFIG
        )
        for fq in entry_questions():
            fq.question.save()
        cls.vlopse = VlopseFactory.create(name="Search")
        config = VLOPSEMappingConfiguration.objects.create(vlopse=cls.vlopse)
        for key in ("s-emails", "s-team"):
            VLOPSEQuestion.objects.create(key=key, text=key, vlopse=cls.vlopse)
        MappingRule.objects.create(
            configuration=config,
            target="s-emails",
            args=["team"],
            operation="join-comma",
            item_fields=["c-email"],
        )
        MappingRule.objects.create(configuration=config, target="s-team", args=["team"])
        # the platform has no question "s-gone" (questions not reseeded yet)
        MappingRule.objects.create(configuration=config, target="s-gone", args=["team"])

    def test_generate_maps_the_entries_and_leaves_out_unknown_questions(self):
        alan = {"c-email": "alan@uni.example", "c-google": "Yes", "c-first": "Alan"}
        state = create_state([self.vlopse.pk], {"team": [ADA, alan]})

        with self.assertLogs(
            "idat.dsa40_form_handler.services.form_engine", "WARNING"
        ) as logs:
            response = self.client.post(
                get_step_url(WizardStep.GENERATE),
                data=step_data(state),
                headers=HTMX_HEADERS,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["HX-Replace-Url"], get_step_url(WizardStep.GENERATE))
        (preview,) = response.context["application_previews"]
        form = preview.form
        self.assertEqual(form["s-emails"].value(), "ada@uni.example, alan@uni.example")
        self.assertIn("Ada", form["s-team"].value())
        self.assertIn("Alan", form["s-team"].value())
        self.assertNotIn("s-gone", form.fields)
        self.assertEqual(preview.mapping_errors, {})
        self.assertIn("s-gone", logs.output[0])
