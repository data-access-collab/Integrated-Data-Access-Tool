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
    transformer = AnswerTransformer(mapping)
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
    transformer = AnswerTransformer(mapping)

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
