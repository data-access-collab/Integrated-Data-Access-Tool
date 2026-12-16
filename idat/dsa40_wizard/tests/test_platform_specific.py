from __future__ import annotations

from django.core.management import call_command
from django.test import TestCase

from idat.dsa40_form_handler.models import DSAQuestion, MappingRule
from idat.dsa40_form_handler.services.form_engine import FormService
from idat.dsa40_wizard.forms import QuestionsForm
from idat.vlopse.models import Vlopse

KEY = "test-access-mode"
ANSWERS = {
    "email-inst": "a@x.org",
    "first-name": "Pirmin",
    "last-name": "Passugg",
    "prev-experience": "",
    "org-addr-country": "CH",
    "data-acc-start": "1999-01-01",
    "data-acc-end": "2022-01-01",
    "cv": None,
    # Platform specific
    "test8": "REST API",
    "Z5": "Music archive",
}


class PlatformSpecificTestCase(TestCase):
    fixtures = ["mastodon", "myspace", "platform_specific_question"]

    @classmethod
    def setUpTestData(cls):
        call_command("load_mappings", "mastodon", "myspace")
        cls.mastodon = Vlopse.objects.get(name="mastodon")
        cls.myspace = Vlopse.objects.get(name="myspace")
        cls.platform_specific = DSAQuestion.objects.get(key=KEY)

    def questionnaire(self, *vlopses):
        pks = [v.pk for v in vlopses or (self.mastodon, self.myspace)]
        return FormService().build_questionnaire(Vlopse.objects.filter(pk__in=pks))

    def form(self, *vlopses, **kwargs) -> QuestionsForm:
        """A form of the platform-specific question only."""
        form_questions = self.questionnaire(*vlopses).form_questions()
        asked = [*kwargs.pop("also", []), KEY]
        return QuestionsForm(
            form_questions=[fq for fq in form_questions if fq.question.key in asked],
            **kwargs,
        )

    def asked(self, *vlopses) -> list[tuple]:
        return [
            (fq.required, fq.field_names)
            for fq in self.questionnaire(*vlopses).form_questions()
            if fq.question.key == KEY
        ]


class QuestionnaireTests(PlatformSpecificTestCase):
    def test_is_not_asked_when_no_selected_platform_has_a_question(self):
        self.platform_specific.config["questions"] = {str(self.mastodon.pk): "test8"}
        self.platform_specific.save()

        assert self.asked(self.myspace) == []

    def test_skips_a_platform_whose_question_does_not_exist(self):
        self.platform_specific.config["questions"][str(self.mastodon.pk)] = "gone"
        self.platform_specific.save()

        assert self.asked() == [(False, ["Z5"])]

    def test_is_asked_once_when_a_mapping_rule_names_it_too(self):
        MappingRule.objects.create(
            configuration=self.mastodon.configuration, target="test8", args=[KEY]
        )

        assert self.asked() == [(True, ["test8", "Z5"])]


class FormTests(PlatformSpecificTestCase):
    def test_groups_one_field_per_platform(self):
        form = self.form()

        (group,) = form.platform_questions
        assert group.question == self.platform_specific
        assert [(p.name, p.field.name, p.required) for p in group.platforms] == [
            ("mastodon", "test8", True),
            ("myspace", "Z5", False),
        ]
        assert KEY not in form.fields

    def test_is_one_row_in_the_section_of_the_dsa_question(self):
        form = self.form()

        (section,) = form.sections
        assert section.category == "technical"
        assert section.rows == [(form.platform_questions[0], None)]
        assert section.total == 2

    def test_each_platform_accepts_only_its_own_options(self):
        assert self.form(data={"test8": "REST API", "Z5": "Music archive"}).is_valid()

        form = self.form(data={"test8": "REST API", "Z5": "REST API"})
        assert list(form.errors) == ["Z5"]  # TODO adjut this as rpeview test

    def test_renders_a_tab_per_platform_with_its_options(self):
        html = self.form().platform_questions[0].as_field_group()

        assert html.count('role="tab"') == 2
        assert html.count('role="tabpanel"') == 2
        assert "How do you want to access the data?" in html
        for name, option in [("test8", "Streaming API"), ("Z5", "Profile archive")]:
            assert f'name="{name}"' in html
            assert option in html

    def test_only_the_fields_of_platforms_that_require_an_answer_are_marked(self):
        form = self.form()
        mastodon, myspace = (
            p.field.as_field_group() for p in form.platform_questions[0].platforms
        )

        assert ">*</span>" in mastodon
        assert ">*</span>" not in myspace

    def test_shows_the_help_icon_of_a_platforms_own_tip(self):
        form = self.form()
        form.fields["test8"].help_tip = "test8"

        html = form.platform_questions[0].as_field_group()

        assert html.count('data-help-tip="test8"') == 1
        assert 'data-help-tip="Z5"' not in html
