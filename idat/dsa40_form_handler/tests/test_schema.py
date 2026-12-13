import pytest
from pydantic import ValidationError

from idat.dsa40_form_handler.schema import Condition, Operator


@pytest.mark.parametrize(
    ("operator", "value"),
    [
        ("eq", "Yes"),
        ("neq", "No"),
        ("in", ["University", "NGO"]),
        ("not_in", ["Other"]),
        ("contains", "Government agencies"),
        ("not_contains", "Government agencies"),
        ("answered", ""),
        ("empty", ""),
    ],
)
def test_condition_accepts_value_of_its_operator(operator, value):
    c = Condition(question_id="TU7", operator=operator, value=value)
    assert c.operator == Operator(operator)
    assert c.value == value


def test_condition_without_value_defaults_to_empty():
    assert Condition(question_id="X1", operator="answered").value == ""


@pytest.mark.parametrize(
    ("operator", "value"),
    [
        ("in", "University"),
        ("in", []),
        ("eq", ["Yes"]),
        ("answered", "Yes"),
        ("between", "1"),
    ],
)
def test_condition_rejects_value_that_does_not_fit(operator, value):
    with pytest.raises(ValidationError):
        Condition(question_id="TU7", operator=operator, value=value)
