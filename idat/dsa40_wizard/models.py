from typing import ClassVar

from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import (
    CharField,
    PositiveIntegerField,
    Q,
    SlugField,
    TextField,
    URLField,
)

from idat.dsa40_form_handler.models import DSAQuestion, QuestionCategory, VLOPSEQuestion
from idat.dsa40_wizard.steps import WizardStep
from idat.vlopse.models import Vlopse


class WizardInfo(models.Model):
    """A tip in the wizard's help panel, shown wherever one of its targets is shown.
    Targets can be wizard steps, sections (in enter details), and questions."""

    class Presentation(models.TextChoices):
        CARD = "card", "Card"  # <c-help.insight-card>
        ACCORDION = "accordion", "Accordion"  # <c-help.accordion>

    class Tone(models.TextChoices):
        """Card colors (Figma Help / Insight Card)."""

        INFO = "info", "Info (blue)"
        INSIGHT = "insight", "Insight (yellow)"
        DANGER = "danger", "Danger (red)"
        NEUTRAL = "neutral", "Neutral (grey)"

    class Kind(models.TextChoices):
        """What a card is (mapping editor, help.json "tone"); cards are shown in this
        order. The label is the eyebrow of a card without a title of its own."""

        REQUIREMENT = "requirement", "What's required"
        PITFALL = "pitfall", "Common pitfall"
        TIP = "tip", "Tip"
        COMMUNITY = "community", "Community insight"

    # The colour of each kind, as the mapping editor previews it (export_idat.py
    # WIZARD_INFO_TONES).
    KIND_TONES: ClassVar[dict[str, str]] = {
        Kind.REQUIREMENT: Tone.NEUTRAL,
        Kind.PITFALL: Tone.INSIGHT,
        Kind.TIP: Tone.INFO,
        Kind.COMMUNITY: Tone.INFO,
    }

    key = SlugField(
        "Key",
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        help_text=(
            "Stable id of a tip imported by load_wizard_infos; empty for tips made "
            "here. Tips with a key are replaced on the next import."
        ),
    )
    kind = CharField(
        "Kind",
        max_length=16,
        choices=Kind,
        blank=True,
        help_text="What the card is; sets the card order. Cards only.",
    )
    presentation = CharField(
        "Presentation",
        max_length=16,
        choices=Presentation,
        default=Presentation.CARD,
    )
    tone = CharField(
        "Tone",
        max_length=16,
        choices=Tone,
        blank=True,
        help_text="Card colour; cards only.",
    )
    order = PositiveIntegerField(
        "Order",
        default=0,
        help_text="Lower first, among the tips of the same target.",
    )
    title = CharField("Title", max_length=255)
    body = TextField(
        "Body",
        help_text='**bold**, *italic*, [text](https://…), "- " list items, '
        "a blank line between paragraphs.",
    )
    source = CharField(
        "Source",
        max_length=255,
        blank=True,
        help_text='Shown under the text, e.g. "Source: Art. 40(8) DSA".',
    )
    url = URLField(
        "Source URL", max_length=500, blank=True, help_text="Links the source."
    )

    # Targets
    steps = ArrayField(
        CharField(max_length=16, choices=WizardStep),
        verbose_name="Steps",
        default=list,
        blank=True,
    )
    sections = ArrayField(
        CharField(max_length=32, choices=QuestionCategory),
        verbose_name="Sections",
        default=list,
        blank=True,
    )
    dsa_questions = models.ManyToManyField(
        DSAQuestion,
        verbose_name="DSA Questions",
        blank=True,
        related_name="wizard_infos",
    )
    vlopse_questions = models.ManyToManyField(
        VLOPSEQuestion,
        verbose_name="VLOPSE Questions",
        blank=True,
        related_name="wizard_infos",
    )

    # Platform scope
    vlopses = models.ManyToManyField(
        Vlopse,
        verbose_name="Platforms",
        blank=True,
        related_name="wizard_infos",
        help_text=(
            "Shown only if one of these is selected, with its logo (cards); none: for "
            "every platform."
        ),
    )

    class Meta:
        verbose_name = "Wizard info"
        verbose_name_plural = "Wizard infos"
        ordering = ["order", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(presentation="card") & ~Q(tone=""))
                    | (Q(presentation="accordion") & Q(tone=""))
                ),
                name="wizard_info_tone_only_for_cards",
                violation_error_message="Cards need a tone; accordions have none.",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        """Field-level message for the tone constraint, so the admin marks the field."""
        super().clean()
        if self.presentation == self.Presentation.CARD and not self.tone:
            raise ValidationError({"tone": "Cards need a tone."})
        if self.presentation == self.Presentation.ACCORDION and self.tone:
            raise ValidationError({"tone": "Accordions have no tone."})
        if self.presentation == self.Presentation.ACCORDION and self.kind:
            raise ValidationError({"kind": "Accordions have no kind."})
