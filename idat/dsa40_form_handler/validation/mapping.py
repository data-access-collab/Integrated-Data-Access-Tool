import logging
from collections import defaultdict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from idat.dsa40_form_handler.schema import PlatformMapping

logger = logging.getLogger(__name__)


class Mapping:
    vlopse_id: str
    dsa_ids: list[str]

    def __init__(self, vlopse_id: str, dsa_ids: list[str]) -> None:
        self.vlopse_id = vlopse_id
        self.dsa_ids = dsa_ids

    def __repr__(self) -> str:
        return f"DSA([{', '.join(self.dsa_ids)}]) -> VLOPSE({self.vlopse_id})"


def hydrate_mapping(
    vlopse_question: str, mapping_definition: PlatformMapping
) -> Mapping:
    if isinstance(mapping_definition, str):
        return Mapping(vlopse_question, [mapping_definition])
    if isinstance(mapping_definition.src, list):
        return Mapping(vlopse_question, mapping_definition.src)
    if isinstance(mapping_definition.src, str):
        return Mapping(vlopse_question, [mapping_definition.src])
    return None


class QuestionMapping:
    _vlopse2mappings: dict[str, list[Mapping]]
    # TODO: these can be simplified, list basically contains the keys.
    # just make them vlopse independent

    def __repr__(self) -> str:
        return repr(self._vlopse2mappings)


class QuestionMapping:
    _vlopse2mappings: dict[str, list[Mapping]]
    # TODO: these can be simplified, list basically contains the keys. just make them vlopse independent

    def __repr__(self) -> str:
        return repr(self._vlopse2mappings)

    def __init__(self, vlopse2mappings: dict[str, list[Mapping]]) -> None:
        self._vlopse2mappings = vlopse2mappings

    @property
    def num_rules(self) -> int:
        return sum(map(len, self._vlopse2mappings.values()))

    @classmethod
    def from_raw(
        cls, configs: dict[str, dict[str, PlatformMapping]]
    ) -> QuestionMapping:
        mapping = {
            vlopse: [
                hydrate_mapping(vlopse_question, operator)
                for vlopse_question, operator in mapping_definitions.items()
            ]
            for vlopse, mapping_definitions in configs.items()
        }
        return cls(mapping)

    def validate(self) -> None:
        question_ids = [q.key for q in self.questions.get_all_unified()]
        invalid: set[Mapping] = set()
        # TODO: Check if a mapping refers to a question not defined by the vlopse
        for vlopse, mappings in self._vlopse2mappings.items():
            for mapping in mappings:
                for u_id in mapping.dsa_ids:
                    if u_id not in question_ids:
                        invalid.add(mapping)
                        msg = f"[WARN] {mapping} for {vlopse} refers to {u_id}, which is undefined!"  # noqa: E501
                        print(msg)  # noqa: T201

        if invalid:
            msg = f"[ERROR] {len(invalid)} invalid mappings found.: {invalid}"
            raise MappingValidationError(msg)

    @property
    def vlopse(self) -> list[str]:
        return sorted(self._vlopse2mappings.keys())

    def traces(self) -> dict[str, list[str]]:

        result: dict[str, list[str]] = defaultdict(list)
        for mappings in self._vlopse2mappings.values():
            for mapping in mappings:
                for dsa_id in mapping.dsa_ids:
                    result[dsa_id].append(mapping.vlopse_id)

        return result

    def possible_paths(self, vlopse_key: str, question_key: str) -> list[Mapping]:
        tmp =  self._vlopse2mappings[vlopse_key]
        return [m for m in tmp if m.vlopse_id == question_key]


class QuestionMapper:
    """Responsible for resolving relationships between questions"""

    # TODO: this should hold vlopse information while the above shouldnt.

    targets: dict[str, bool]
    mapping: QuestionMapping

    def __repr__(self) -> str:
        return f"Mapper for {self.mapping}"

    @property
    def vlopse(self) -> list[str]:
        return self.mapping.vlopse

    @classmethod
    def build_requirement_map(
        cls, traces: dict[str, list[str]], target_requirements: dict[str, bool]
    ) -> dict[str, bool]:
        result = {}
        for dsa_id, vlopse_ids in traces.items():
            required = False
            for vlopse_id in vlopse_ids:
                vlopse = target_requirements.get(vlopse_id)
                if vlopse is None:
                    logger.warning(
                        "%s mapped to unknown vlopse question %s", dsa_id, vlopse_id
                    )
                    continue
                if vlopse:
                    required = True
            result[dsa_id] = required
        return result

    def __init__(
        self,
        mapping: QuestionMapping,
        target_requirements: dict[str, bool],
    ) -> None:
        self.mapping = mapping
        self.targets = target_requirements
        self.required = self.build_requirement_map(
            mapping.traces(), target_requirements
        )

    def is_required(self, key: str) -> bool:
        return self.required[key]
