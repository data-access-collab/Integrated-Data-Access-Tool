from __future__ import annotations

from typing import TYPE_CHECKING

from django.test import TestCase
from django.utils.translation import gettext_lazy as _

from idat.dsa40_form_handler.forms import AdminConfigForm
from idat.vlopse.tests.factories import VlopseFactory

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import VLOPSEMappingConfiguration

MASTODON = {
    "mappings": {
        "X1": {"src": ["first-name", "last-name"], "operation": "join-space"},
        "X2": "email-inst",
        "X3": {"src": "org-addr-country", "operation": "make-iso"},
        "X4": "data-acc-start",
        "X5": "data-acc-end",
        "X6": "cv",
        "X7": "prev-experience",
    },
    "conditions": {
        "data-acc-end": [
            {
                "question_id": "data-acc-start",
                "operator": "eq",
                "value": "01-07-1992",
            }
        ]
    },
}


class TestConfigurationCreationForm(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vlopse = VlopseFactory.create()

    def test_empty_mappings_and_conditions_passes(self):

        form = AdminConfigForm(
            {"vlopse": self.vlopse.pk, "mappings": [], "conditions": []}
        )

        assert form.is_valid(), form.errors.as_text()

    def test_mappings_are_required(self):
        form = AdminConfigForm({"vlopse": self.vlopse.pk, "conditions": []})

        assert not form.is_valid(), form.errors.as_text()
        assert len(form.errors) == 1
        assert "mappings" in form.errors
        assert form.errors["mappings"][0] == _("This field is required.")

    def test_conditions_are_required(self):
        form = AdminConfigForm({"vlopse": self.vlopse.pk, "mappings": []})

        assert not form.is_valid(), form.errors.as_text()
        assert len(form.errors) == 1
        assert "conditions" in form.errors
        assert form.errors["conditions"][0] == _("This field is required.")

    def test_parse_simple_mapping(self):
        form = AdminConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {"test1": "test2"},
                "conditions": [],
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.mappings.count() == 1

    def test_parse_complex_mapping(self):
        form = AdminConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {"test1": {"src": [], "operation": "foobar"}},
                "conditions": [],
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.mappings.count() == 1

    def test_parse_multiple_mappings(self):
        # TODO
        form = AdminConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {
                    "test1": {"src": [], "operation": "foo"},
                    "test2": {"src": [], "operation": "bar"},
                },
                "conditions": [],
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.mappings.count() == 2

    def test_parse_condition(self):
        form = AdminConfigForm(
            {
                "vlopse": self.vlopse.pk,
                "mappings": {},
                "conditions": {
                    "test1": [
                        {"question_id": "foo", "operator": "some", "value": "something"}
                    ]
                },
            }
        )

        assert form.is_valid(), form.errors.as_text()
        model: VLOPSEMappingConfiguration = form.save()
        assert model.conditions.count() == 1

    def test_parsing_mastodon(self):
        form = AdminConfigForm({"vlopse": self.vlopse.pk, **MASTODON})
        assert form.is_valid(), form.errors.as_text()
        model = form.save()
        assert model.mappings.count() == 7
        assert model.conditions.count() == 1
        assert (
            AdminConfigForm(instance=model).initial["mappings"] == MASTODON["mappings"]
        )
        assert (
            AdminConfigForm(instance=model).initial["conditions"]
            == MASTODON["conditions"]
        )
