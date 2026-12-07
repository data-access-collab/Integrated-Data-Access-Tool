from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from pycountry import countries

if TYPE_CHECKING:
    from idat.dsa40_form_handler.schema import PlatformMapping

Inputs = str | list[str | None] | None


class OperatorExecutionError(Exception):
    """Raised when an operator cannot process its inputs.

    Wraps both ``TypeError`` (wrong input shape) and ``ValueError`` (invalid
    input value) so callers only need to handle one exception type. The
    ``inputs`` field preserves the original value(s) for error reporting.
    """

    def __init__(self, message: str, inputs: Inputs) -> None:
        list_inputs = inputs if isinstance(inputs, list) else [inputs]
        super().__init__({"message": message, "inputs": list_inputs})


class AbstractOperator(ABC):
    @abstractmethod
    def _apply(self, inputs: Inputs) -> str:
        """Transform *inputs* into a single output string.

        Raise ``TypeError`` when the input shape is wrong (e.g. a list where a
        string is expected). Raise ``ValueError`` when the value itself is
        invalid (e.g. an unrecognised country name).
        """
        ...

    def apply(self, inputs: Inputs) -> str:
        """Public entry point; delegates to ``_apply`` with uniform error handling."""
        try:
            return self._apply(inputs)
        except TypeError as e:
            message = e.args[0]
            raise OperatorExecutionError(message, inputs) from None

        except ValueError as e:
            message = e.args[0]
            raise OperatorExecutionError(message, inputs) from None


class Alpha2ToAlpha3Operator(AbstractOperator):
    """Convert a country ISO 3166-1 alpha-2 code string to its alpha-3 code.

    Accepts a single string (e.g. ``"DE"``), returns the three-letter code
    (``"DEU"``).
    """

    def _apply(self, inputs: Inputs) -> str:
        if inputs is None:
            msg = "Cannot create ISO from None argument."
            raise TypeError(msg)
        if isinstance(inputs, list):
            msg = "Cannot create ISO from list argument."
            raise TypeError(msg)
        result = countries.get(alpha_2=inputs)
        if not result:
            msg = f"Unknown country {inputs}"
            raise ValueError(msg)
        return result.alpha_3


class NameToISO(AbstractOperator):
    """Convert a country name string to its ISO 3166-1 alpha-3 code.

    Accepts a single string (e.g. ``"Germany"``), returns the three-letter code
    (``"DEU"``). Currently supports English names only.
    """

    def _apply(self, inputs: Inputs) -> str:
        if inputs is None:
            msg = "Cannot create ISO from None argument."
            raise TypeError(msg)
        if isinstance(inputs, list):
            msg = "Cannot create ISO from list argument."
            raise TypeError(msg)
        result = countries.get(name=inputs)
        if not result:
            msg = f"Unknown country {inputs}"
            raise ValueError(msg)
        return result.alpha_3


class JoinOperator(AbstractOperator):
    """Join a list of strings into one using a fixed delimiter.

    Accepts a ``list[str]`` (e.g. ``["Jane", "Doe"]``), returns the joined
    string (``"Jane Doe"`` for a space delimiter).
    """

    delimiter: str

    def __init__(self, delimiter: str) -> None:
        self.delimiter = delimiter

    def _apply(self, inputs: Inputs) -> str:
        if inputs is None:
            msg = "Cannot join None type"
            raise TypeError(msg)
        if isinstance(inputs, str):
            msg = "Cannot join str type"
            raise TypeError(msg)
        inputs = [i for i in inputs if i is not None]
        return self.delimiter.join(inputs)


class NoopOperator(AbstractOperator):
    """Pass a single string through unchanged.

    Used for direct field mappings that require no transformation.
    """

    def _apply(self, inputs: Inputs) -> str:
        return inputs


class OrOtherOperator(AbstractOperator):
    """A choice, with its "Other" option replaced by the free text that came with it.

    Inputs: ``[choice, other]``, the answers to a choice question and to the text
    question shown while "Other" is chosen (DSAQuestion.show_when). The wizard
    clears the text unless that option is chosen, so a text means "Other" was picked:

    - ``["Professor", None]`` -> ``"Professor"``
    - ``["Other", "Data journalist"]`` -> ``"Data journalist"``
    - multi-select, joined by ", ":
      ``["Posts, Other", "Stories"]`` -> ``"Posts, Stories"``

    Options are matched by their leading word "Other" ("Other", "Other [free form]").
    Without a matching option the text is appended. No choice raises ``TypeError``.
    """

    OTHER_PREFIX = "other"

    def _apply(self, inputs: Inputs) -> str:
        if not isinstance(inputs, list) or len(inputs) != 2:  # noqa: PLR2004
            msg = "Expected a choice and its other text."
            raise TypeError(msg)
        choice, other = inputs
        if choice is None:
            msg = "Cannot map an unanswered choice."
            raise TypeError(msg)
        other = (other or "").strip()
        if not other:
            return choice
        items = choice.split(", ")
        replaced = [other if self._is_other(item) else item for item in items]
        if replaced == items:
            replaced.append(other)
        return ", ".join(dict.fromkeys(replaced))

    def _is_other(self, item: str) -> bool:
        word = item.strip().split(" ", 1)[0].lower()
        return word == self.OTHER_PREFIX


def hydrate_operator(operator: PlatformMapping) -> AbstractOperator:
    """Instantiate the correct operator for a VLOPSE mapping entry.

    *operator* is either a bare string (direct field mapping -> ``NoopOperator``)
    or a ``PlatformMappingComplex`` whose ``operation`` field selects the
    operator:

    - ``"join-space"``: ``JoinOperator(" ")``: list of strings joined by a space
    - ``"join-comma"``: ``JoinOperator(", ")``: list of strings joined by ``", "

    # ISO 3166-1 Conversions
    - ``"make-iso"``:   ``Alpha2ToAlpha3Operator``: name (en) -> alpha-3
    - ``"name-to-iso"``: ``NameToISO``: name (en) ->  alpha-3
    - ``"alpha2-to-alpha3"``: ``Alpha2ToAlpha3Operator``: alpha-2 code -> alpha-3
    ``

    Raises ``ValueError`` for unrecognised operation strings.
    """
    if isinstance(operator, str) or operator.operation is None:
        return NoopOperator()
    return get_operator_by_identifier(operator.operation)


def get_operator_by_identifier(identifier: str) -> AbstractOperator:
    match identifier:
        case "id":
            return NoopOperator()
        case "make-iso":
            # FIXME: Deprecated, use name-to-iso or alpha2-to-alpha3 instead
            return Alpha2ToAlpha3Operator()
        case "name-to-iso":
            return NameToISO()
        case "alpha2-to-alpha3":
            return Alpha2ToAlpha3Operator()
        case "join-space":
            return JoinOperator(" ")
        case "join-comma":
            return JoinOperator(", ")
        case "or-other":
            return OrOtherOperator()
        case _:
            msg = f"Invalid operator identifier: {identifier}"
            raise ValueError(msg)
