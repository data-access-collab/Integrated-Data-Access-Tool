"""The tips of the help panel: which WizardInfos a wizard page shows, and where.

All WizardInfos are loaded at once into a HelpIndex, cached until one changes
(signals.py); find_help_tips() picks a page's tips from it without querying.

The panel has two levels:
- general: the tips of the step and of the shown section (Enter details);
- question: the tips of one question.

A tip limited to platforms (WizardInfo.vlopses) shows only while one of them is
selected. Cards come in kind order (requirement, pitfall, tip, community; cards
without a kind last), each kind in WizardInfo order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from django.core.cache import cache

from idat.dsa40_form_handler.models import DSAQuestion
from idat.dsa40_wizard.models import WizardInfo

if TYPE_CHECKING:
    from collections.abc import Iterable

    from idat.dsa40_form_handler.models import VLOPSEQuestion
    from idat.dsa40_wizard.forms import QuestionsForm
    from idat.dsa40_wizard.steps import WizardStep


HELP_INDEX_CACHE_KEY = "dsa40_wizard:help_index"
# a safety net: signals don't fire for raw loads or QuerySet.update()
HELP_INDEX_TIMEOUT = 60 * 60


# a question as an index key: ("dsa" | "vlopse", pk)
QuestionRef = tuple[str, int]


@dataclass(frozen=True)
class HelpIndex:
    """All WizardInfos by target, each list in WizardInfo order (order, pk)."""

    by_step: dict[str, list[WizardInfo]]
    by_section: dict[str, list[WizardInfo]]
    by_question: dict[QuestionRef, list[WizardInfo]]
    # the platform scope of the tips that have one: WizardInfo pk → {VLOPSE pk: logo}
    scopes: dict[int, dict[int, str]] = field(default_factory=dict)


def question_ref(question: DSAQuestion | VLOPSEQuestion) -> QuestionRef:
    kind = "dsa" if isinstance(question, DSAQuestion) else "vlopse"
    return kind, question.pk


def load_help_index() -> HelpIndex:
    """Build the index from the database (four queries). The question links come
    from the link tables, not prefetch_related, so the cached instances stay
    small."""
    infos = {info.pk: info for info in WizardInfo.objects.all()}
    dsa_links = WizardInfo.dsa_questions.through.objects.values_list(
        "wizardinfo_id", "dsaquestion_id"
    )
    vlopse_links = WizardInfo.vlopse_questions.through.objects.values_list(
        "wizardinfo_id", "vlopsequestion_id"
    )

    scope_links = WizardInfo.vlopses.through.objects.order_by("vlopse_id").values_list(
        "wizardinfo_id", "vlopse_id", "vlopse__logo"
    )

    index = HelpIndex(by_step={}, by_section={}, by_question={})
    for info_pk, vlopse_pk, logo in scope_links:
        index.scopes.setdefault(info_pk, {})[vlopse_pk] = logo
    for info in infos.values():
        for step in info.steps:
            index.by_step.setdefault(step, []).append(info)
        for section in info.sections:
            index.by_section.setdefault(section, []).append(info)
    for kind, links in [("dsa", dsa_links), ("vlopse", vlopse_links)]:
        for info_pk, question_pk in links:
            index.by_question.setdefault((kind, question_pk), []).append(infos[info_pk])
    for tips in index.by_question.values():
        tips.sort(key=info_order)
    return index


def info_order(info: WizardInfo) -> tuple[int, int]:
    """WizardInfo.Meta.ordering, for lists merged in Python."""
    return info.order, info.pk


def get_help_index() -> HelpIndex:
    """The cached index; loaded on first use and after a WizardInfo changed."""
    index = cache.get(HELP_INDEX_CACHE_KEY)
    if index is None:
        index = load_help_index()
        cache.set(HELP_INDEX_CACHE_KEY, index, HELP_INDEX_TIMEOUT)
    return index


def clear_help_index() -> None:
    cache.delete(HELP_INDEX_CACHE_KEY)


@dataclass
class HelpTip:
    """A WizardInfo as shown on one page."""

    info: WizardInfo

    # Not question specific tips only: the form sections (question categories)
    # the tip is shown with (None = relates to the whole step).
    sections: list[str] | None = None

    # A tip limited to platforms: the logo (<c-icon> name) of the first selected
    # one it applies to; "" otherwise. Check with |has_icon before rendering.
    logo: str = ""


KIND_ORDER = {kind: i for i, kind in enumerate(WizardInfo.Kind.values)}


def card_rank(tip: HelpTip) -> int:
    """Cards of the same kind keep the order they were added in (sort is stable)."""
    return KIND_ORDER.get(tip.info.kind, len(KIND_ORDER))


@dataclass
class TipList:
    """Tips by presentation: cards in kind order, accordions in WizardInfo order."""

    cards: list[HelpTip] = field(default_factory=list)
    accordions: list[HelpTip] = field(default_factory=list)

    def add(self, tip: HelpTip) -> None:
        if tip.info.presentation == WizardInfo.Presentation.ACCORDION:
            self.accordions.append(tip)
        else:
            self.cards.append(tip)
            self.cards.sort(key=card_rank)

    def __bool__(self) -> bool:
        return bool(self.cards or self.accordions)


@dataclass
class QuestionTips:
    """The tips of one question of the form."""

    key: str  # field name, or the key of a platform-specific question
    label: str  # question text
    tips: TipList


@dataclass
class HelpTips:
    """The tips of a page."""

    # section tips first, then step tips (cards: within each kind)
    general: TipList
    # in form order; only questions with tips
    questions: list[QuestionTips]

    @property
    def has_cards(self) -> bool:
        return bool(self.general.cards) or any(q.tips.cards for q in self.questions)


def find_help_tips(
    step: WizardStep,
    form: QuestionsForm | None = None,
    index: HelpIndex | None = None,
    vlopse_ids: Iterable[int] = (),
) -> HelpTips:
    """The tips of a step: general ones targeting the step or, with a questions
    form, one of its sections; and per question of the form, the ones targeting it.
    `index` defaults to the cached one. `vlopse_ids`: the selected platforms' pks; tips
    limited to other platforms are left out (all of them if none are selected).

    - An WizardInfo can be both a general tip and a question tip, and the tip of several
      questions.
    - An info targeting the step is a step tip, even if it targets sections too.
    - A question belongs to the section the form shows it in (unknown categories
      land in "General"), not to its category.
    """
    index = index or get_help_index()
    selected = set(vlopse_ids)

    def in_scope(info: WizardInfo) -> bool:
        scope = index.scopes.get(info.pk)
        return scope is None or not scope.keys().isdisjoint(selected)

    def logo(info: WizardInfo) -> str:
        scope = index.scopes.get(info.pk, {})
        return next((scope[pk] for pk in scope if pk in selected), "")

    form_sections = [section.category for section in form.sections] if form else []

    step_infos = [info for info in index.by_step.get(step, []) if in_scope(info)]
    step_pks = {info.pk for info in step_infos}
    section_infos = {
        info.pk: info
        for section in form_sections
        for info in index.by_section.get(section, [])
        if info.pk not in step_pks and in_scope(info)
    }

    general = TipList()
    for info in sorted(section_infos.values(), key=info_order):
        sections = [s for s in form_sections if s in info.sections]
        general.add(HelpTip(info, sections, logo(info)))
    for info in step_infos:
        general.add(HelpTip(info, logo=logo(info)))

    asked = dict(form.questions) if form else {}
    if form:
        # no field of their own: their tips show with the group of platform fields
        asked |= {g.question.key: g.question for g in form.platform_questions}
    questions = []
    for key, question in asked.items():
        tips = TipList()
        for info in index.by_question.get(question_ref(question), []):
            if in_scope(info):
                tips.add(HelpTip(info, logo=logo(info)))
        if tips:
            questions.append(QuestionTips(key=key, label=question.text, tips=tips))
    return HelpTips(general=general, questions=questions)
