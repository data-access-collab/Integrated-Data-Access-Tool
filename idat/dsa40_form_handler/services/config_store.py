from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from idat.dsa40_form_handler.models import (
    Condition,
    MappingRule,
    VLOPSEMappingConfiguration,
)
from idat.dsa40_form_handler.schema import Condition as ConditionSchema
from idat.dsa40_form_handler.validation.mapping import Mapping, QuestionMapping
from idat.dsa40_form_handler.validation.operator import get_operator_by_identifier
from idat.dsa40_form_handler.validation.transform import Transformation

if TYPE_CHECKING:
    from django.db.models import QuerySet

    from idat.vlopse.models import Vlopse


class ConfigService:
    """The VLOPSE mapping configurations stored in the database (see the
    load_mappings command): their mapping rules and conditions."""

    def load(self, vlopses: QuerySet[Vlopse]) -> QuerySet[VLOPSEMappingConfiguration]:
        return VLOPSEMappingConfiguration.objects.filter(
            vlopse__in=vlopses
        ).select_related("vlopse")

    def load_mapping(self, vlopses: QuerySet[Vlopse]) -> QuestionMapping:
        return QuestionMapping(
            {
                config.vlopse.name: [
                    Mapping(rule.target, rule.args) for rule in config.mappings.all()
                ]
                for config in self.load(vlopses)
            }
        )

    def load_transformations(
        self, config: VLOPSEMappingConfiguration
    ) -> list[Transformation]:
        return [self._to_transformation(rule) for rule in config.mappings.all()]

    def _to_transformation(self, rule: MappingRule) -> Transformation:
        operator = get_operator_by_identifier(rule.operation)
        return Transformation(Mapping(rule.target, rule.args), operator)

    def load_conditions(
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
        for condition in Condition.objects.filter(configuration__vlopse__in=vlopses):
            merged[condition.target].extend(
                ConditionSchema.model_validate(check) for check in condition.applies_if
            )
        return dict(merged)
