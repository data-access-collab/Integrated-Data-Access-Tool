from __future__ import annotations

from django import forms
from django.test import SimpleTestCase, TestCase

from idat.dsa40_form_handler.models import (
    DSAQuestion,
    InputType,
    MappingRule,
    VLOPSEMappingConfiguration,
    VLOPSEQuestion,
)
from idat.dsa40_form_handler.tests.factories import DsaQuestionFactory
from idat.dsa40_wizard.forms import FormQuestion, QuestionsForm, get_question_field
from idat.dsa40_wizard.text_limits import TextLimit, text_limits
from idat.vlopse.tests.factories import VlopseFactory


def long_text(**config) -> DSAQuestion:
    return DsaQuestionFactory.build(
        key="summary",
        input_type=InputType.LONG_TEXT,
        config={"type": "long_text", **config} if config else {},
    )


class LongTextFieldTests(SimpleTestCase):
    def test_long_text_is_a_textarea(self):
        field = get_question_field(long_text())

        self.assertIsInstance(field, forms.CharField)
        self.assertIsInstance(field.widget, forms.Textarea)
        self.assertIsNone(field.max_length)

    def test_limits_and_placeholder_from_the_config(self):
        field = get_question_field(
            long_text(min_length=10, max_length=200, placeholder="e.g. how …")
        )

        self.assertEqual((field.min_length, field.max_length), (10, 200))
        attrs = field.widget_attrs(field.widget) | field.widget.attrs
        self.assertEqual(attrs["placeholder"], "e.g. how …")
        self.assertEqual(attrs["maxlength"], "200")
        with self.assertRaises(forms.ValidationError):
            field.clean("x" * 201)

    def test_text_takes_the_same_config(self):
        question = DsaQuestionFactory.build(
            input_type=InputType.TEXT,
            config={"type": "text", "max_length": 50, "placeholder": "Ada"},
        )
        field = get_question_field(question)

        self.assertIsInstance(field.widget, forms.TextInput)
        self.assertEqual(field.max_length, 50)
        self.assertEqual(field.widget.attrs["placeholder"], "Ada")

    def test_an_invalid_config_is_ignored(self):
        field = get_question_field(long_text(max_length="lots"))

        self.assertIsInstance(field.widget, forms.Textarea)
        self.assertIsNone(field.max_length)

    def test_renders_the_textarea_with_counter_placeholder_and_minimum(self):
        question = long_text(min_length=10, max_length=1500, placeholder="e.g. how …")
        form = QuestionsForm(form_questions=[FormQuestion(question, True)])

        html = form["summary"].as_field_group()

        self.assertIn("<textarea", html)
        self.assertIn('placeholder="e.g. how …"', html)
        self.assertIn('maxlength="1500"', html)
        self.assertIn("0 / 1500", html)
        self.assertIn("At least 10 characters.", html)


class PlatformTextLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.summary = DSAQuestion.objects.create(
            key="summary",
            text="Summary",
            input_type=InputType.LONG_TEXT,
            config={"type": "long_text", "max_length": 5000},
        )
        cls.method = DSAQuestion.objects.create(
            key="method", text="Method", input_type=InputType.LONG_TEXT
        )
        cls.vlopses = []
        for name, maximum in (("Video", 1500), ("Search", 3000)):
            vlopse = VlopseFactory.create(name=name)
            config = VLOPSEMappingConfiguration.objects.create(vlopse=vlopse)
            key = f"tl-{name.lower()}"
            VLOPSEQuestion.objects.create(
                key=key,
                text=key,
                vlopse=vlopse,
                config={"type": "text", "max_length": maximum},
            )
            MappingRule.objects.create(
                configuration=config, target=key, args=["summary"]
            )
            cls.vlopses.append(vlopse)
        # joined with another answer: limits their sum, not either field
        VLOPSEQuestion.objects.create(
            key="tl-joined",
            text="joined",
            vlopse=cls.vlopses[0],
            config={"max_length": 10},
        )
        MappingRule.objects.create(
            configuration=cls.vlopses[0].configuration,
            target="tl-joined",
            operation="join-space",
            args=["method", "summary"],
        )

    def form_questions(self) -> list[FormQuestion]:
        return [FormQuestion(self.summary, True), FormQuestion(self.method, False)]

    def test_the_lowest_maximum_of_the_selected_platforms(self):
        ids = [v.pk for v in self.vlopses]
        self.assertEqual(
            text_limits(ids, self.form_questions()),
            {"summary": TextLimit(1500, "Video")},
        )
        self.assertEqual(
            text_limits([self.vlopses[1].pk], self.form_questions()),
            {"summary": TextLimit(3000, "Search")},
        )

    def test_the_form_counts_down_to_the_platforms_maximum(self):
        form = QuestionsForm(
            data={"summary": "x" * 1501},
            form_questions=self.form_questions(),
            text_limits={"summary": TextLimit(1500, "Video")},
        )

        field = form.fields["summary"]
        self.assertEqual(field.max_length, 1500)
        self.assertIn("Video accepts at most 1,500 characters.", field.help_text)
        self.assertFalse(form.is_valid())
        self.assertIn("summary", form.errors)
        self.assertIn("1501 / 1500", form["summary"].as_field_group())

    def test_a_higher_platform_maximum_keeps_the_questions_own(self):
        form = QuestionsForm(
            form_questions=self.form_questions(),
            text_limits={"summary": TextLimit(9000, "Video")},
        )

        self.assertEqual(form.fields["summary"].max_length, 5000)
        self.assertNotIn("Video", form.fields["summary"].help_text)
