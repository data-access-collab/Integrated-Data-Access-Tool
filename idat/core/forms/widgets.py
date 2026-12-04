from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django import forms
from django.utils.safestring import mark_safe

if TYPE_CHECKING:
    from collections.abc import Mapping


class YesNoWidget(forms.RadioSelect):
    """Yes / No answer, rendered as a Yes-No Toggle (<c-yes-no-toggle>)."""

    ui_component = "yes-no"

    def id_for_label(self, id_: str, index: str | None = None) -> str:
        # RadioSelect returns "" for the group; the toggle needs the id for its first
        # radio and the -error / -help ids
        return id_ if index is None else super().id_for_label(id_, index)


class CountrySelect(forms.Select):
    """ISO 3166-1 country, shown as a searchable Country Select (<c-country-select>)."""

    ui_component = "country"


class TileRadioSelect(forms.RadioSelect):
    """Radio buttons shown as tiles, each with its label as title and an optional icon
    and description.

    ``html_labels``: the choice labels are our own markup (e.g. "A message I
    <b>sent</b>") and are marked safe.

    Each option (``radio.data`` when iterating the BoundField) gets ``icon`` (a
    <c-icon> name) and ``description``, next to Django's ``label``, for
    <c-tile-radio-group>.
    """

    ui_component = "tile-radio"

    def __init__(
        self,
        attrs: dict[str, Any] | None = None,
        choices: Any = (),  # noqa: ANN401
        *,
        html_labels: bool = False,
        icons: Mapping[str, str] | None = None,
        descriptions: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(attrs, choices)
        self.html_labels = html_labels
        self.icons = icons or {}
        self.descriptions = descriptions or {}

    def create_option(  # noqa: PLR0913, PLR0917 — Django's signature
        self,
        name: str,
        value: Any,  # noqa: ANN401
        label: Any,  # noqa: ANN401
        selected: bool,
        index: int,
        subindex: int | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        option = super().create_option(
            name, value, label, selected, index, subindex, attrs
        )
        if self.html_labels:
            option["label"] = mark_safe(str(label))  # noqa: S308
        option["icon"] = self.icons.get(value, "")
        option["description"] = self.descriptions.get(value, "")
        return option
