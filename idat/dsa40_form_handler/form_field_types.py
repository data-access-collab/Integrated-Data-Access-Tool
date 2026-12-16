import pathlib
from typing import Annotated, Literal

from pycountry import countries
from pydantic import BaseModel, Field, TypeAdapter


class ISO_3166_1(BaseModel):  # noqa: N801
    type: Literal["iso-3166-1"]

    def validate_answer(self, value: str) -> str | None:
        country = countries.get(name=value)
        if country is None:
            return f"Invalid selection: {value}"
        return None


class ShowCondition(BaseModel):
    """One condition of a ShowWhen: the question `question` (a key) has one of
    `values`."""

    question: str
    values: list[str] = Field(min_length=1)


class ShowWhen(BaseModel):
    """When a DSAQuestion is asked (DSAQuestion.show_when): only while its
    conditions hold, all of them (match="all", AND) or any (match="any", OR), e.g.
    collab-list while collab-binary is "Yes", or org-role-other while org-role is
    "Other".

    Stored as one condition, {"question": key, "values": [...]}, or as
    {"all": [condition, ...]} / {"any": [condition, ...]}; read it with from_json.
    The wizard shows the question right under the question of the first condition,
    requires it while the conditions hold (if it is required) and clears it
    otherwise.
    """

    match: Literal["all", "any"] = "all"
    conditions: list[ShowCondition] = Field(min_length=1)

    @classmethod
    def from_json(cls, raw: object) -> ShowWhen:
        """Parse the stored form; raises pydantic.ValidationError when invalid."""
        if isinstance(raw, dict) and len(raw) == 1 and ("all" in raw or "any" in raw):
            [(match, conditions)] = raw.items()
            return cls(match=match, conditions=conditions)
        return cls(conditions=[raw])

    @property
    def questions(self) -> list[str]:
        return [c.question for c in self.conditions]


class Selection(BaseModel):
    # TODO: rename property name
    type: Literal["selection"]
    options: list[str]
    multiple: bool = False

    def validate_answer(self, value: str | list[str]) -> str | None:
        if isinstance(value, list) and not self.multiple:
            return "Only one selection allowed"
        values = value if isinstance(value, list) else [value]
        invalid = [v for v in values if v not in self.options]
        if invalid:
            return f"""Invalid option(s): {", ".join(invalid)}.
            Possible: {", ".join(self.options)}"""
        return None


class Boolean(BaseModel):
    type: Literal["boolean"]

    def validate_answer(self, value: str) -> str | None:
        if value.lower() not in ["yes", "no", "true", "false"]:
            return f"Invalid boolean {value}"
        return None


class Text(BaseModel):
    """A text answer: one line ("text") or prose in a textarea ("long_text").

    - min_length / max_length: characters; the wizard shows max_length as an
      "n / max" counter on a textarea (a platform may lower it, see
      dsa40_wizard.text_limits)
    - placeholder: an example answer shown in the empty field, for orientation
    """

    type: Literal["text", "long_text"]
    min_length: int | None = Field(default=None, ge=1)
    max_length: int | None = Field(default=None, ge=1)
    placeholder: str = ""

    def validate_answer(self, value: str) -> str | None:
        if self.max_length and len(value) > self.max_length:
            return f"Must not exceed {self.max_length} characters"
        if self.min_length and len(value) < self.min_length:
            return f"Must have at least {self.min_length} characters"
        return None


class FileUpload(BaseModel):
    type: Literal["file_upload"]

    def validate_answer(self, value: str) -> str | None:
        try:
            p = pathlib.Path(value)
            if not p.name:
                return f"{value} does not look like a file name."

        except ValueError:
            return f"{value} does not look like a file name."
        return None


class DateRange(BaseModel):
    type: Literal["daterange"]
    begin: Literal["TODO"]


class DateSelect(BaseModel):
    type: Literal["date_select"]


class ListEntryQuestion(BaseModel):
    """One question of each entry of a list, and its width in the entry's layout:
    "half"-width questions next to each other share a row."""

    key: str
    width: Literal["full", "half"] = "full"


class ListConfig(BaseModel):
    """A list question (input_type "list", e.g. collab-list, funding-sources),
    answered in entries (Figma: Form / Item Block). Each entry asks the entry
    questions, DSAQuestions of their own; the answer is a list of entries
    ({entry question key: value}). From the mapper's card.

    - noun / add_label: "researcher" / "Add researcher"
    - name_from: the entry questions that name an entry in its header ("Ada
      Lovelace"); "New {noun}" until they are answered
    - min / max: how many entries (max: also the lowest of the selected
      platforms, MappingRule.max_items)
    - link_by: the entry question that identifies a registered researcher
      (collab-email); not used yet
    """

    type: Literal["list"]
    entries: list[ListEntryQuestion] = Field(min_length=1)
    noun: str = "entry"
    add_label: str = ""
    name_from: list[str] = []
    min: int = Field(default=0, ge=0)
    max: int | None = Field(default=None, ge=1)
    link_by: str = ""

    @property
    def keys(self) -> list[str]:
        return [e.key for e in self.entries]

    @property
    def nouns(self) -> str:
        """The noun in the plural ("researchers", "funding sources")."""
        return f"{self.noun}s"

    def validate_answer(self, value: object) -> str | None:
        if not isinstance(value, list) or not all(isinstance(e, dict) for e in value):
            return "Expected a list of entries"
        if len(value) < self.min:
            return f"At least {self.min} {self.noun}(s) needed"
        if self.max is not None and len(value) > self.max:
            return f"At most {self.max} {self.noun}(s) allowed"
        return None


class PlatformSpecific(BaseModel):
    """A question that is specific for each VLOPSE.
    Instead of "really" asking the DSA question, it just refers to each
    VLOPSEQuestion that asks for the same answer, conceptually.
    """

    type: Literal["vlopse_specific"]
    questions: dict[int, str] = Field(min_length=1)

    def validate_answer(self, value: object) -> str | None:
        # TODO: validate something
        return None


ConstraintConfig = Annotated[
    Selection | Text | ISO_3166_1 | ListConfig | PlatformSpecific,
    Field(discriminator="type"),
]


config_adapter = TypeAdapter(ConstraintConfig)
