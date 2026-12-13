from typing import TYPE_CHECKING

import pytest

from idat.dsa40_form_handler.schema import PlatformMappingComplex
from idat.dsa40_form_handler.validation.mapping import Mapping, QuestionMapping
from idat.dsa40_form_handler.validation.operator import JoinOperator
from idat.dsa40_form_handler.validation.transform import (
    Answer,
    AnswerTransformer,
    MappedAnswer,
    MappingError,
    Transformation,
)

if TYPE_CHECKING:
    from idat.dsa40_form_handler.schema import PlatformMapping

mapping = {
    "T1": PlatformMappingComplex(
        src=["first-name", "last-name"], operation="join-space"
    )
}
mapping = QuestionMapping({"T1": [Mapping("T1", ["first-name", "last-name"])]})
transformer = AnswerTransformer(
    mapping,
    [Transformation(Mapping("T1", ["first-name", "last-name"]), JoinOperator(" "))],
)


def build_mapping(raw_mapping: dict[str, PlatformMapping]):
    return QuestionMapping.from_raw({"vlopse": raw_mapping})


def build_transformation(sth: dict[str, PlatformMapping]):
    return Transformation.from_raw(*sth.popitem())


def build_transformer(raw_mapping: dict[str, PlatformMapping]) -> AnswerTransformer:
    """A transformer for all rules of one platform's raw mapping."""
    return AnswerTransformer(
        build_mapping(raw_mapping),
        [Transformation.from_raw(key, tgt) for key, tgt in raw_mapping.items()],
    )


def by_key(*answers: Answer) -> dict[str, Answer]:
    return {a.question_id: a for a in answers}


def test_missing_argument_gets_location_prepended():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(
            src=["first-name", "last-name"], operation="join-space"
        )
    }
    transformer = AnswerTransformer(
        build_mapping(mapping), [build_transformation(mapping)]
    )
    res = transformer.map(
        {"first-name": Answer(question_id="first-name", value="Joseph")}
    )

    err = res[0]
    assert isinstance(err, MappingError)
    assert [e.loc for e in err.errors] == [("T1", "last-name")]
    assert err.errors[0].message == "missing required argument"


def test_unanswered_join_element_succeedes():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(
            src=["first-name", "last-name"], operation="join-space"
        )
    }
    transformer = AnswerTransformer(
        build_mapping(mapping), [build_transformation(mapping)]
    )
    res = transformer.map(
        {
            "first-name": Answer(question_id="first-name", value="Joseph"),
            "last-name": Answer(question_id="last-name", value=None),
        }
    )

    assert res == [MappedAnswer(question_id="T1", value="Joseph")]


def test_invalid_value_reports_sources_then_targets():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(
            src=["first-name", "last-name"], operation="join-space"
        )
    }
    transformer = AnswerTransformer(
        build_mapping(mapping), [build_transformation(mapping)]
    )
    res = transformer.map(
        {
            "first-name": Answer(question_id="first-name", value="Joseph"),
            "last-name": Answer(question_id="last-name", value=["foo", "bar"]),
        }
    )

    err = res[0]
    assert isinstance(err, MappingError)
    assert [e.loc for e in err.errors] == [("first-name", "last-name"), ("T1",)]


def test_unanswered_identity_mapping_succeedes():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(src="name", operation="id")
    }
    transformer = AnswerTransformer(
        build_mapping(mapping), [build_transformation(mapping)]
    )
    res = transformer.map(
        {
            "name": Answer(question_id="name", value=None),
        }
    )

    assert res == [MappedAnswer(question_id="T1", value=None)]


def test_valid_join_spaces():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(
            src=["first-name", "last-name"], operation="join-space"
        )
    }
    transformer = AnswerTransformer(
        build_mapping(mapping), [build_transformation(mapping)]
    )
    res = transformer.map(
        {
            "first-name": Answer(question_id="first-name", value="Joseph"),
            "last-name": Answer(question_id="last-name", value="Weizenbaum"),
        }
    )

    assert res == [MappedAnswer(question_id="T1", value="Joseph Weizenbaum")]


@pytest.mark.skip(reason="Also done by thingy now right?")
def test_valid_make_iso():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(src="country", operation="make-iso")
    }
    transformer = AnswerTransformer(
        build_mapping(mapping), [build_transformation(mapping)]
    )
    res = transformer.map(
        {
            "country": Answer(question_id="country", value="Germany"),
        }
    )

    res = res[0]
    assert isinstance(res, MappedAnswer)

    assert res.value == "DEU"


@pytest.mark.skip(reason="FIXME!")
def test_invalid_make_iso():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(src="country", operation="make-iso")
    }
    transformer = AnswerTransformer(
        build_mapping(mapping), [build_transformation(mapping)]
    )

    res = transformer.map(
        {
            "country": Answer(question_id="country", value="German"),
        }
    )

    err = res[0]
    assert isinstance(err, MappingError)
    assert err.errors
    # TODO: loc should be only last-name
    assert err.errors[0].loc == ["country", "T1"]
    # TODO: error should be more specific
    assert err.errors[0].message == "transformation failed"


def test_or_other():
    mapping: dict[str, PlatformMapping] = {
        "G11": PlatformMappingComplex(
            src=["org-role", "org-role-other"], operation="or-other"
        )
    }
    transformer = build_transformer(mapping)

    def mapped(role, other):
        res = transformer.map(
            by_key(
                Answer(question_id="org-role", value=role),
                Answer(question_id="org-role-other", value=other),
            )
        )
        assert isinstance(res[0], MappedAnswer), res
        return res[0].value

    assert mapped("Professor", None) == "Professor"
    assert mapped("Professor", "") == "Professor"
    assert mapped("Other", "Data journalist") == "Data journalist"
    assert mapped("Posts, Other", "Stories") == "Posts, Stories"
    assert mapped("Other [free form]", " MFA keys ") == "MFA keys"


def test_or_other_needs_a_choice():
    mapping: dict[str, PlatformMapping] = {
        "G11": PlatformMappingComplex(
            src=["org-role", "org-role-other"], operation="or-other"
        )
    }
    res = build_transformer(mapping).map(
        by_key(
            Answer(question_id="org-role", value=None),
            Answer(question_id="org-role-other", value="x"),
        )
    )
    assert isinstance(res[0], MappingError)


@pytest.mark.skip(reason="Needs integration")
def test_when_hidden():
    """A hidden answer gets the platform's override, else the question's default;
    an answer that was asked stays empty."""
    mapping: dict[str, PlatformMapping] = {
        "M27": "collab-list",
        "AE25": PlatformMappingComplex(
            src="collab-list", when_hidden={"collab-list": "None"}
        ),
        "B27": PlatformMappingComplex(
            src=["collab-list", "funding-sources"], operation="join-comma"
        ),
    }

    def mapped(**answers):
        res = build_transformer(mapping).map(
            by_key(*(Answer(question_id=k, **v) for k, v in answers.items()))
        )
        return {r.question_id: getattr(r, "value", None) for r in res}

    hidden = {"value": None, "hidden": True, "when_hidden": "No collaborations"}
    assert mapped(**{"collab-list": hidden, "funding-sources": {"value": "EU"}}) == {
        "M27": "No collaborations",
        "AE25": "None",
        "B27": "No collaborations, EU",
    }

    # hidden without a default: nothing for it; join-* skips the empty part
    nothing = {"value": None, "hidden": True}
    assert mapped(**{"collab-list": nothing, "funding-sources": {"value": "EU"}}) == {
        "M27": None,
        "AE25": "None",
        "B27": "EU",
    }

    # shown but left empty: no default
    empty = {"value": None, "when_hidden": "No collaborations"}
    assert (
        mapped(**{"collab-list": empty, "funding-sources": {"value": "EU"}})["M27"]
        is None
    )
