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
    type: Literal["text"]
    max_length: int | None = None

    def validate_answer(self, value: str) -> str | None:
        if self.max_length and len(value) > self.max_length:
            return f"Must not exceed {self.max_length} characters"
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


ConstraintConfig = Annotated[Selection | Text | ISO_3166_1, Field(discriminator="type")]


config_adapter = TypeAdapter(ConstraintConfig)
