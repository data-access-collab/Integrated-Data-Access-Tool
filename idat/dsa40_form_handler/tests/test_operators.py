from datetime import date

import pytest
from django.utils import translation

from idat.dsa40_form_handler.schema import Duration
from idat.dsa40_form_handler.validation.operator import (
    OperatorExecutionError,
    get_operator_by_identifier,
)


def apply(identifier: str, inputs, **params):
    return get_operator_by_identifier(identifier, **params).apply(inputs)


def test_unknown_operation_is_rejected():
    with pytest.raises(ValueError, match="Invalid operator identifier"):
        get_operator_by_identifier("META-make-org-tyoe")


def test_join_semicolon():
    assert apply("join-semicolon", ["A", None, "B"]) == "A; B"


class TestReport:
    def test_one_paragraph_per_answered_source_under_its_question(self):
        headings = ["Funding", "Publication", "Data"]
        out = apply("make-report", ["EU", None, ["Posts", "Ads"]], headings=headings)
        assert out == "Funding\nEU\n\nData\nPosts, Ads"

    def test_one_source_with_a_list_answer(self):
        out = apply("make-report", ["EU", "DFG"], headings=["Funding"])
        assert out == "Funding\nEU, DFG"

    def test_without_headings(self):
        assert apply("make-report", ["a", "b"]) == "a\n\nb"

    def test_nothing_answered_is_empty(self):
        assert apply("make-report", [None, ""], headings=["A", "B"]) == ""


class TestDuration:
    def test_dates_with_length_in_months(self):
        out = apply("make-duration", ["2026-01-15", "2027-07-15"])
        assert out == Duration(
            start=date(2026, 1, 15), end=date(2027, 7, 15), end_text=None
        )
        assert out.months == 18

    def test_renders_in_the_active_language(self):
        out = apply("make-duration", ["2026-01-15", "2027-07-15"])
        with translation.override("en"):
            assert str(out) == "15 January 2026 – 15 July 2027 (18 months)"
        with translation.override("de"):
            assert str(out) == "15 Januar 2026 – 15 Juli 2027 (18 months)"

    def test_unfinished_month_is_not_counted(self):
        assert apply("make-duration", ["2026-01-15", "2026-02-14"]).months == 0
        one = apply("make-duration", ["2026-01-15", "2026-02-15"])
        assert one.months == 1
        assert str(one).endswith("(1 month)")

    def test_text_end_is_kept(self):
        out = apply("make-duration", ["2026-01-15", "until publication"])
        assert out.end_text == "until publication"
        assert out.months is None
        assert str(out) == "15 January 2026 – until publication"

    def test_serializes_as_a_value(self):
        out = apply("make-duration", ["2026-01-15", "2027-07-15"])
        assert out.model_dump(mode="json") == {
            "start": "2026-01-15",
            "end": "2027-07-15",
            "end_text": None,
            "months": 18,
        }

    @pytest.mark.parametrize(
        "inputs",
        [["2026-01-15", None], ["soon", "2026-01-15"], ["2027-01-01", "2026-01-01"]],
    )
    def test_unusable_dates_fail(self, inputs):
        with pytest.raises(OperatorExecutionError):
            apply("make-duration", inputs)


class TestAddress:
    def test_parts_joined_and_country_named(self):
        out = apply("make-address", ["Main St 1", "Berlin", "10115", None, "DE"])
        assert out == "Main St 1, Berlin, 10115, Germany"

    def test_only_the_last_part_is_a_country(self):
        assert apply("make-address", ["CA", "Main St 1"]) == "CA, Main St 1"

    def test_no_parts_fail(self):
        with pytest.raises(OperatorExecutionError):
            apply("make-address", [None, ""])


class TestSetValue:
    def test_always_the_value(self):
        out = apply("set-value", None, value="New Research Program Application")
        assert out == "New Research Program Application"

    def test_needs_a_value(self):
        with pytest.raises(ValueError, match="needs a value"):
            get_operator_by_identifier("set-value")


class TestMapOptions:
    ORG = {
        "Nonprofit /NGO": "Non-governmental organization (NGO)",
        "Government agency": "Government agency",
        "Other": "Other",
    }

    def test_single_choice(self):
        out = apply("map-options", "Nonprofit /NGO", value_map=self.ORG)
        assert out == "Non-governmental organization (NGO)"

    def test_multi_select_list_and_text(self):
        value_map = {"a": "X", "b": "X", "c": "Y", "d": ""}
        assert apply("map-options", ["a", "b", "c", "d"], value_map=value_map) == (
            "X, Y"
        )
        assert apply("map-options", "a, c", value_map=value_map) == "X, Y"

    def test_an_option_with_a_comma_is_one_item(self):
        value_map = {"Self-funded (i.e., by you)": "Self-funded"}
        assert (
            apply("map-options", "Self-funded (i.e., by you)", value_map=value_map)
            == "Self-funded"
        )

    def test_fallback(self):
        value_map = {"DE": "Germany", "*": "* None of the below *"}
        assert apply("map-options", "US", value_map=value_map) == (
            "* None of the below *"
        )

    def test_untranslated_option_fails(self):
        with pytest.raises(OperatorExecutionError, match="No translation"):
            apply("map-options", "Postdoc", value_map=self.ORG)

    def test_unanswered_fails(self):
        with pytest.raises(OperatorExecutionError):
            apply("map-options", None, value_map=self.ORG)

    def test_needs_a_value_map(self):
        with pytest.raises(ValueError, match="needs a value_map"):
            get_operator_by_identifier("map-options")


COLLABS = [
    {"collab-first-name": "Ada", "collab-last-name": "Lovelace",
     "collab-email": "ada@uni.example", "collab-organisation": "Uni Example"},
    {"collab-first-name": "Alan", "collab-last-name": "Turing",
     "collab-email": "alan@other.example", "collab-organisation": "Other Lab"},
    {"collab-first-name": "Grace", "collab-last-name": "Hopper",
     "collab-email": "grace@uni.example", "collab-organisation": " uni  example "},
]


class TestSameOrgCollaborators:
    def test_names_of_the_same_org(self):
        fields = ["collab-first-name", "collab-last-name", "collab-organisation"]
        out = apply(
            "GOOGLE-extract-same-org-collab",
            [COLLABS, "Uni Example"],
            item_fields=fields,
        )
        assert out == "Ada Lovelace\nGrace Hopper"

    def test_the_entry_questions_the_rule_needs(self):
        out = apply(
            "GOOGLE-extract-same-org-collab",
            [COLLABS, "Uni Example"],
            item_fields=["collab-email", "collab-organisation"],
        )
        assert out == "ada@uni.example\ngrace@uni.example"

    def test_none_from_the_same_org(self):
        assert apply("GOOGLE-extract-same-org-collab", [COLLABS, "Elsewhere"]) == ""

    def test_text_instead_of_entries_fails(self):
        with pytest.raises(OperatorExecutionError, match="entries"):
            apply("GOOGLE-extract-same-org-collab", ["Ada (Uni Example)", "Uni"])

    @pytest.mark.parametrize(
        ("inputs", "expected"),
        [
            (["Yes", COLLABS, "Uni Example"], "Yes"),
            (["Yes", COLLABS, "Elsewhere"], "No"),
            (["Yes", [], "Uni Example"], "No"),
            # not collaborating: the list isn't asked (it holds its when_hidden text)
            (["No", "No collaborations are planned.", "Uni Example"], "No"),
        ],
    )
    def test_binary(self, inputs, expected):
        assert apply("GOOGLE-extract-same-org-collab-binary", inputs) == expected


FUNDING = [
    {"funding-type": "Governmental Institutions", "funding-source-name": "BMBF",
     "funding-amount": "60000"},
    {"funding-type": "Commercial interests", "funding-source-name": "ACME",
     "funding-amount": "30000", "funding-currency": "EUR"},
    {"funding-type": "Philanthropies", "funding-source-name": "Foundation X",
     "funding-amount": "10000"},
]
G23 = {
    "Governmental Institutions": "Government agencies",
    "Commercial interests": "Private sector organizations",
    "Philanthropies": "Other third parties (besides your own organization)",
}


class TestFunding:
    def test_government_and_private_follow_the_type_translation(self):
        fields = ["funding-type", "funding-source-name"]
        gov = apply("GOOGLE-gov-funding", FUNDING, value_map=G23, item_fields=fields)
        priv = apply("GOOGLE-priv-funding", FUNDING, value_map=G23, item_fields=fields)
        assert (gov, priv) == ("BMBF", "ACME")

    def test_needs_the_type_translation(self):
        with pytest.raises(ValueError, match="value_map"):
            get_operator_by_identifier("GOOGLE-gov-funding")

    def test_shares(self):
        assert apply("APPLE-funding-calc", FUNDING) == (
            "BMBF: EUR 60,000 (60 %)\n"
            "ACME: EUR 30,000 (30 %)\n"
            "Foundation X: EUR 10,000 (10 %)\n"
            "Total: EUR 100,000"
        )

    def test_several_currencies_are_listed_without_shares(self):
        funding = [
            {**FUNDING[0]},
            {**FUNDING[1], "funding-currency": "USD"},
        ]
        assert apply("APPLE-funding-calc", funding) == (
            "BMBF: 60000 EUR\nACME: 30000 USD"
        )

    def test_no_sources(self):
        assert apply("APPLE-funding-calc", None) == ""
