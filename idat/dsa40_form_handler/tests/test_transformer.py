from idat.dsa40_form_handler.schema import (
    Answer,
    MappedAnswer,
    MappingError,
    PlatformMapping,
    PlatformMappingComplex,
)
from idat.dsa40_form_handler.validation.transform import AnswerTransformer

mapping: dict[str, PlatformMapping] = {
    "T1": PlatformMappingComplex(
        src=["first-name", "last-name"], operation="join-space"
    )
}
transformer = AnswerTransformer(mapping)


def test_invalid_argument():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(src="first-name", operation="join-space")
    }
    transformer = AnswerTransformer(mapping)
    res = transformer.map(
        [
            Answer(question_id="first-name", value="Joseph"),
        ]
    )

    err = res[0]
    assert isinstance(err, MappingError)
    assert err.errors
    assert err.errors[0].loc == ["first-name", "T1"]
    # TODO: error should be more specific
    assert err.errors[0].message == "transformation failed"


def test_missing_argument():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(
            src=["first-name", "last-name"], operation="join-space"
        )
    }
    transformer = AnswerTransformer(mapping)
    res = transformer.map(
        [
            Answer(question_id="first-name", value="Joseph"),
        ]
    )

    err = res[0]
    assert isinstance(err, MappingError)
    assert err.errors
    assert err.errors[0].loc == ["T1", "last-name"]
    assert err.errors[0].message == "missing required argument"


def test_invalid_value():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(
            src=["first-name", "last-name"], operation="join-space"
        )
    }
    transformer = AnswerTransformer(mapping)
    res = transformer.map(
        [
            Answer(question_id="first-name", value="Joseph"),
            Answer(question_id="last-name", value=None),
        ]
    )

    err = res[0]
    assert isinstance(err, MappingError)
    assert err.errors
    # TODO: loc should be only last-name
    assert err.errors[0].loc == ["first-name", "last-name", "T1"]
    # TODO: error should be more specific
    assert err.errors[0].message == "transformation failed"


def test_valid_join_spaces():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(
            src=["first-name", "last-name"], operation="join-space"
        )
    }
    transformer = AnswerTransformer(mapping)
    res = transformer.map(
        [
            Answer(question_id="first-name", value="Joseph"),
            Answer(question_id="last-name", value="Weizenbaum"),
        ]
    )

    res = res[0]
    assert isinstance(res, MappedAnswer)

    assert res.value == "Joseph Weizenbaum"


def test_valid_make_iso():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(src="country", operation="make-iso")
    }
    transformer = AnswerTransformer(mapping)
    res = transformer.map(
        [
            Answer(question_id="country", value="Germany"),
        ]
    )

    res = res[0]
    assert isinstance(res, MappedAnswer)

    assert res.value == "DEU"


def test_invalid_make_iso():
    mapping: dict[str, PlatformMapping] = {
        "T1": PlatformMappingComplex(src="country", operation="make-iso")
    }
    transformer = AnswerTransformer(mapping)
    res = transformer.map(
        [
            Answer(question_id="country", value="German"),
        ]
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
    transformer = AnswerTransformer(mapping)

    def mapped(role, other):
        res = transformer.map(
            [
                Answer(question_id="org-role", value=role),
                Answer(question_id="org-role-other", value=other),
            ]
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
    res = AnswerTransformer(mapping).map(
        [
            Answer(question_id="org-role", value=None),
            Answer(question_id="org-role-other", value="x"),
        ]
    )
    assert isinstance(res[0], MappingError)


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
        res = AnswerTransformer(mapping).map(
            [Answer(question_id=k, **v) for k, v in answers.items()]
        )
        return {r.question_id: getattr(r, "value", None) for r in res}

    hidden = {"value": None, "hidden": True, "when_hidden": "No collaborations"}
    assert mapped(**{"collab-list": hidden, "funding-sources": {"value": "EU"}}) == {
        "M27": "No collaborations",
        "AE25": "None",
        "B27": "No collaborations, EU",
    }

    # hidden without a default: nothing, as before (the operator rejects None)
    nothing = {"value": None, "hidden": True}
    assert mapped(**{"collab-list": nothing, "funding-sources": {"value": "EU"}}) == {
        "M27": None,
        "AE25": "None",
        "B27": None,
    }

    # shown but left empty: no default
    empty = {"value": None, "when_hidden": "No collaborations"}
    assert (
        mapped(**{"collab-list": empty, "funding-sources": {"value": "EU"}})["M27"]
        is None
    )
