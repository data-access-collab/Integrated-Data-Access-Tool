from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from idat.dsa40_form_handler.validation.config import (
    VLOPSEConfiguration,
    get_vlopse_configuration_for,
)
from idat.dsa40_form_handler.validation.mapping import QuestionMapping, hydrate_mapping
from idat.dsa40_form_handler.validation.operator import hydrate_operator
from idat.dsa40_form_handler.validation.transform import Transformation

if TYPE_CHECKING:
    from django.db.models import QuerySet

    from idat.dsa40_form_handler.schema import Condition as ConditionSchema
    from idat.dsa40_form_handler.schema import PlatformMapping
    from idat.vlopse.models import Vlopse


class ConfigService:
    """The VLOPSE mapping configurations stored in the database (see the
    load_mappings command): their mapping rules and conditions."""

    def load(self, vlopses: QuerySet[Vlopse]) -> list[VLOPSEConfiguration]:
        return [self.read_from_file(vlopse.name) for vlopse in vlopses]

    def read_from_file(self, vlopse: str) -> VLOPSEConfiguration:
        return get_vlopse_configuration_for(vlopse)

    def read_mappings(self, vlopses: QuerySet[Vlopse]) -> QuestionMapping:
        return QuestionMapping(
            {
                vlopse.name: [
                    hydrate_mapping(*rule)
                    for rule in self.read_from_file(vlopse.name).mappings.items()
                ]
                for vlopse in vlopses
            }
        )

    def load_transformations(self, config: VLOPSEConfiguration) -> list[Transformation]:
        return [self._to_transformation(*rule) for rule in config.mappings.items()]

    def _to_transformation(self, target: str, rule: PlatformMapping) -> Transformation:
        operator = hydrate_operator(rule)
        mapping = hydrate_mapping(target, rule)
        return Transformation(mapping, operator)

    def read_conditions(
        self, vlopses: QuerySet[Vlopse]
    ) -> dict[str, list[ConditionSchema]]:
        """Conditions of all given VLOPSEs, merged by target question."""
        vlopse_names = [vlopse.name for vlopse in vlopses]
        return self.get_merged_conditions(vlopse_names)

    def get_conditions(
        self, for_vlopses: list[str]
    ) -> dict[str, dict[str, list[ConditionSchema]]]:
        return {
            vlopse: get_vlopse_configuration_for(vlopse).conditions
            for vlopse in for_vlopses
        }

    def get_merged_conditions(
        self, for_vlopses: list[str]
    ) -> dict[str, list[ConditionSchema]]:
        """Conditions of all given VLOPSEs, keyed by DSA question."""
        merged: dict[str, list[ConditionSchema]] = defaultdict(list)
        for conditions in self.get_conditions(for_vlopses).values():
            for target_id, conds in conditions.items():
                merged[target_id].extend(conds)
        return merged
