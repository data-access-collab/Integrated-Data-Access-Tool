from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from pycountry import countries

from idat.dsa40_form_handler.amounts import parse_amount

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
    # operators that read a list answer's entries themselves (one dict per
    # entry); the others get each entry as one line of text (transform.py)
    takes_entries: bool = False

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


def _as_items(value: str | list[str | None] | None) -> list[str]:
    """An answer as its chosen items: a list as is, a text as one item."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [v for v in value if v is not None and str(v).strip()]


def _as_text(value: str | list[str | None] | None) -> str:
    return ", ".join(_as_items(value))


class ReportOperator(AbstractOperator):
    """Several answers as one text: one paragraph per answered source, headed by
    that source question's text when headings are given.

    - headings ``["Funding", "Publication"]``, inputs ``["EU", "Open access"]``
      -> ``"Funding\nEU\n\nPublication\nOpen access"``

    Unanswered sources are left out; nothing answered gives ``""``.
    """

    def __init__(self, headings: list[str] | None = None) -> None:
        self.headings = headings or []

    def _apply(self, inputs: Inputs) -> str:
        values = inputs if isinstance(inputs, list) else [inputs]
        # one source: its answer may itself be a list (multi-select)
        if len(self.headings) == 1 and len(values) != 1:
            values = [values]
        parts = []
        for i, value in enumerate(values):
            text = _as_text(value)
            if not text:
                continue
            heading = self.headings[i] if i < len(self.headings) else ""
            parts.append(f"{heading}\n{text}" if heading else text)
        return "\n\n".join(parts)


class DurationOperator(AbstractOperator):
    """A period from two dates ``[start, end]`` (``YYYY-MM-DD``, as the wizard
    stores them), with its length in whole months:

    - ``["2026-01-15", "2027-07-15"]`` -> ``"15 January 2026 – 15 July 2027 (18 months)"``

    An end that isn't a date (a text answer such as "until publication") is
    kept as written, without a length.
    """

    def _apply(self, inputs: Inputs) -> str:
        if not isinstance(inputs, list) or len(inputs) != 2:  # noqa: PLR2004
            msg = "Expected a start and an end date."
            raise TypeError(msg)
        start_raw, end_raw = inputs
        if not start_raw or not end_raw:
            msg = "Cannot make a duration without a start and an end."
            raise TypeError(msg)
        start = self._date(start_raw)
        if start is None:
            msg = f"Not a date: {start_raw}"
            raise ValueError(msg)
        end = self._date(end_raw)
        if end is None:
            return f"{self._format(start)} – {end_raw.strip()}"
        if end < start:
            msg = f"End {end_raw} is before start {start_raw}"
            raise ValueError(msg)
        months = (end.year - start.year) * 12 + end.month - start.month
        if end.day < start.day:
            months -= 1
        unit = "month" if months == 1 else "months"
        return f"{self._format(start)} – {self._format(end)} ({months} {unit})"

    @staticmethod
    def _date(value: str) -> date | None:
        try:
            return date.fromisoformat(value.strip())
        except AttributeError, ValueError:
            return None

    @staticmethod
    def _format(d: date) -> str:
        return f"{d.day} {d:%B %Y}"


class AddressOperator(AbstractOperator):
    """Address parts joined into one line, empty parts left out. A last part that
    is an ISO 3166-1 alpha-2 code (the wizard's country answer) becomes the
    country's name:

    - ``["Main St 1", "Berlin", "10115", None, "DE"]`` -> ``"Main St 1, Berlin, 10115, Germany"``
    """

    def _apply(self, inputs: Inputs) -> str:
        parts = _as_items(inputs if isinstance(inputs, list) else [inputs])
        if not parts:
            msg = "Cannot make an address from no parts."
            raise TypeError(msg)
        country = countries.get(alpha_2=parts[-1].strip().upper())
        if country is not None and len(parts[-1].strip()) == 2:  # noqa: PLR2004
            parts[-1] = country.name
        return ", ".join(p.strip() for p in parts)


class SetValueOperator(AbstractOperator):
    """Always the same text, whatever the inputs (e.g. Google's "New Research
    Program Application")."""

    def __init__(self, value: str) -> None:
        if not value:
            msg = "set-value needs a value."
            raise ValueError(msg)
        self.value = value

    def _apply(self, inputs: Inputs) -> str:
        return self.value


class MapOptionsOperator(AbstractOperator):
    """Our option(s) translated into the platform's, by a table {ours: theirs}.

    - ``{"Nonprofit /NGO": "Non-governmental organization (NGO)"}``
    - multi-select (a list, or a text of items joined by ", "): each item is
      translated, the results joined by ", " without repeats
    - ``"*"``: the translation of anything not in the table (e.g. every country
      outside the EEA -> ``"* None of the below *"``)
    - a translation ``""`` drops that item

    An item without translation and without ``"*"`` raises ``ValueError``.
    """

    FALLBACK = "*"

    def __init__(self, value_map: dict[str, str]) -> None:
        if not value_map:
            msg = "map-options needs a value_map."
            raise ValueError(msg)
        self.value_map = value_map

    def _apply(self, inputs: Inputs) -> str:
        if inputs is None:
            msg = "Cannot map an unanswered choice."
            raise TypeError(msg)
        items = self._items(inputs)
        if not items:
            msg = "Cannot map an unanswered choice."
            raise TypeError(msg)
        mapped = []
        for item in items:
            if item in self.value_map:
                mapped.append(self.value_map[item])
            elif self.FALLBACK in self.value_map:
                mapped.append(self.value_map[self.FALLBACK])
            else:
                msg = f"No translation for {item!r}"
                raise ValueError(msg)
        return ", ".join(dict.fromkeys(m for m in mapped if m))

    def _items(self, inputs: str | list[str | None]) -> list[str]:
        if isinstance(inputs, list):
            return _as_items(inputs)
        # a whole option first: options may contain ", " themselves
        if inputs in self.value_map or ", " not in inputs:
            return _as_items(inputs)
        return [i for i in inputs.split(", ") if i.strip()]


# ---- list answers: one object per entry, keyed by the list's entry questions
# (collab-list: {"collab-first-name": ..., "collab-organisation": ...}). The wizard
# doesn't ask lists as entries yet: until it does, these operations fail on their
# own question.


def _entries(value: object) -> list[dict[str, str]]:
    if value is None or value == "" or value == []:
        return []
    if isinstance(value, list) and all(isinstance(e, dict) for e in value):
        return value
    msg = "Needs the list's entries (one object per entry), not a text."
    raise TypeError(msg)


def _norm(text: object) -> str:
    return " ".join(str(text or "").split()).casefold()


def _entry_text(entry: dict[str, str], fields: list[str]) -> str:
    return " ".join(
        str(entry[f]).strip() for f in fields if str(entry.get(f) or "").strip()
    )


class SameOrgCollaboratorsOperator(AbstractOperator):
    """The collaborators from the researcher's own organisation.

    Inputs ``[collab-list, org-name]``: the entries whose ``collab-organisation``
    matches the researcher's organisation (case and spacing ignored), one line per
    collaborator with the entry questions the rule needs (``item_fields``, minus
    the organisation): G44 names, G45 emails. None: ``""``.
    """

    ORG_FIELD = "collab-organisation"
    takes_entries = True

    def __init__(self, item_fields: list[str] | None = None) -> None:
        self.fields = [f for f in item_fields or [] if f != self.ORG_FIELD] or [
            "collab-first-name",
            "collab-last-name",
        ]

    def same_org(self, entries: object, org: object) -> list[dict[str, str]]:
        own = _norm(org)
        if not own:
            msg = "Needs the researcher's organisation."
            raise TypeError(msg)
        return [e for e in _entries(entries) if _norm(e.get(self.ORG_FIELD)) == own]

    def _apply(self, inputs: Inputs) -> str:
        if not isinstance(inputs, list) or len(inputs) != 2:  # noqa: PLR2004
            msg = "Expected the collaborators and the researcher's organisation."
            raise TypeError(msg)
        lines = [_entry_text(e, self.fields) for e in self.same_org(*inputs)]
        return "\n".join(line for line in lines if line)


class HasSameOrgCollaboratorsOperator(SameOrgCollaboratorsOperator):
    """``"Yes"`` if a collaborator is from the researcher's own organisation, else
    ``"No"``.

    Inputs ``[collab-binary, collab-list, org-name]``: not collaborating
    (``"No"``) is ``"No"`` without looking at the list (it isn't asked then).
    """

    def _apply(self, inputs: Inputs) -> str:
        if not isinstance(inputs, list) or len(inputs) != 3:  # noqa: PLR2004
            msg = "Expected whether there are collaborators, the collaborators and the researcher's organisation."
            raise TypeError(msg)
        collaborating, entries, org = inputs
        if _norm(collaborating) == "no":
            return "No"
        return "Yes" if self.same_org(entries, org) else "No"


class FundingByTypeOperator(AbstractOperator):
    """The names of the funding sources of one kind, by the translation of their
    ``funding-type`` (``value_map``, the platform's funding-type question's table,
    e.g. Google G23): G24a the sources whose type becomes "Government agencies".

    Input: the ``funding-sources`` entries. Names joined by ``"; "``; none: ``""``.
    """

    TYPE_FIELD = "funding-type"
    takes_entries = True

    def __init__(
        self, kind: str, value_map: dict[str, str], item_fields: list[str] | None
    ) -> None:
        if not value_map:
            msg = f"The funding operation for {kind!r} needs a value_map (the funding types' translation)."
            raise ValueError(msg)
        self.kind = kind
        self.value_map = value_map
        self.fields = [f for f in item_fields or [] if f != self.TYPE_FIELD] or [
            "funding-source-name"
        ]

    def _apply(self, inputs: Inputs) -> str:
        names = [
            _entry_text(e, self.fields)
            for e in _entries(inputs)
            if self.value_map.get(e.get(self.TYPE_FIELD) or "") == self.kind
        ]
        return "; ".join(dict.fromkeys(n for n in names if n))


class FundingSharesOperator(AbstractOperator):
    """Each funding source with its amount and its share of the total.

    Input: the ``funding-sources`` entries (``funding-source-name``,
    ``funding-amount``, a number, and ``funding-currency``, EUR if not given).
    Shares need every amount to be a number, all in one currency; otherwise the
    sources are listed with their amounts as written.

    - ``"DFG: EUR 60,000 (60 %)\nEU: EUR 40,000 (40 %)\nTotal: EUR 100,000"``
    """

    NAME, AMOUNT, CURRENCY = "funding-source-name", "funding-amount", "funding-currency"
    takes_entries = True
    DEFAULT_CURRENCY = "EUR"  # funding-currency's first option, preselected

    def _apply(self, inputs: Inputs) -> str:
        entries = _entries(inputs)
        if not entries:
            return ""
        rows = []
        for e in entries:
            amount = str(e.get(self.AMOUNT) or "").strip()
            parsed = parse_amount(amount)
            # the entry's currency question, else one typed into the amount
            currency = (
                str(e.get(self.CURRENCY) or "").strip().upper()
                or (parsed.currency if parsed else "")
                or self.DEFAULT_CURRENCY
            )
            rows.append(
                (
                    str(e.get(self.NAME) or "").strip() or "Unnamed source",
                    f"{amount} {currency}"
                    if amount and parsed and not parsed.currency
                    else amount,
                    parsed._replace(currency=currency) if parsed else None,
                )
            )
        parsed = [p for _, _, p in rows]
        currencies = {p.currency for p in parsed if p}
        total = sum((p.value for p in parsed if p), Decimal(0))
        if any(p is None for p in parsed) or len(currencies) > 1 or total <= 0:
            return "\n".join(f"{n}: {a}" if a else n for n, a, _ in rows)
        cur = next(iter(currencies))
        lines = [
            f"{n}: {self._money(p.value, cur)} ({self._percent(p.value, total)})"
            for n, _, p in rows
        ]
        return "\n".join([*lines, f"Total: {self._money(total, cur)}"])

    @staticmethod
    def _money(value: Decimal, currency: str) -> str:
        amount = f"{value:,.2f}".removesuffix(".00")
        return f"{currency} {amount}" if currency else amount

    @staticmethod
    def _percent(part: Decimal, total: Decimal) -> str:
        share = part / total * 100
        return f"{share:.0f} %" if share == share.to_integral() else f"{share:.1f} %"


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
    return get_operator_by_identifier(
        operator.operation,
        value_map=operator.value_map,
        value=operator.value,
        item_fields=operator.item_fields,
    )


def get_operator_by_identifier(
    identifier: str,
    *,
    value_map: dict[str, str] | None = None,
    value: str = "",
    headings: list[str] | None = None,
    item_fields: list[str] | None = None,
) -> AbstractOperator:
    """The operator for a rule's operation. ``value_map`` (map-options) and
    ``value`` (set-value) come from the rule; ``headings`` (make-report) are the
    texts of the rule's source questions; ``item_fields`` are the entry questions
    a rule takes from a list.

    Raises ``ValueError`` for an unknown operation, or one missing its value_map
    or value. The mapper reads the implemented operations from the ``case``
    lines below (mappings/tools/gt.py).
    """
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
        case "join-semicolon":
            return JoinOperator("; ")
        case "make-report":
            return ReportOperator(headings)
        case "make-duration":
            return DurationOperator()
        case "make-address":
            return AddressOperator()
        case "set-value":
            return SetValueOperator(value)
        case "map-options":
            return MapOptionsOperator(value_map or {})
        case "GOOGLE-extract-same-org-collab-binary":
            return HasSameOrgCollaboratorsOperator(item_fields)
        case "GOOGLE-extract-same-org-collab":
            return SameOrgCollaboratorsOperator(item_fields)
        case "GOOGLE-gov-funding":
            return FundingByTypeOperator(
                "Government agencies", value_map or {}, item_fields
            )
        case "GOOGLE-priv-funding":
            return FundingByTypeOperator(
                "Private sector organizations", value_map or {}, item_fields
            )
        case "APPLE-funding-calc":
            return FundingSharesOperator()
        case _:
            msg = f"Invalid operator identifier: {identifier}"
            raise ValueError(msg)
