"""What the submit step shows per platform: how to send it the application (its
web form or an e-mail) and the answers to paste or send."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from django.utils.translation import gettext as _

from idat.dsa40_form_handler.models import DSAQuestion, InputType
from idat.dsa40_wizard.services.preview import (
    VlopseApplicationPreview,
    build_application_preview,
    build_mapping_input,
)
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from idat.dsa40_applications.models import PlatformApplication, ResearchProject

logger = logging.getLogger(__name__)
MAILTO = "mailto:"


@dataclass
class PlatformSubmission:
    """One <c-submission-card>: kind "form", "account" or "email" (see the
    component)."""

    platform: PlatformApplication
    preview: VlopseApplicationPreview
    kind: str
    form_url: str = ""
    email_to: str = ""
    email_subject: str = ""
    email_body: str = ""
    attachments: list[str] = field(default_factory=list)


def submission_kind(vlopse: Vlopse) -> str:
    if vlopse.modality == Vlopse.ApplicationModality.EMAIL:
        return "email"
    return "account" if vlopse.account_required else "form"


def email_body(preview: VlopseApplicationPreview) -> str:
    """The platform's questions and answers as plain text, for the mailto body."""
    form = preview.form
    form.is_valid()
    return "\n\n".join(
        f"{bound_field.label}\n{bound_field.display_value or '—'}"
        for bound_field in form
    )


def build_platform_submissions(
    project: ResearchProject,
) -> list[PlatformSubmission]:
    """One submission per platform of the application, with its answers (overrides
    applied) mapped to the platform's questions."""
    input_types = dict(DSAQuestion.objects.values_list("key", "input_type"))
    submissions = []
    # "application_previews": build_application_previews(
    #     self.state["vlopses"],
    #     self.state["answers"],
    #     input_types,
    #     self.state["overrides"],
    # ),
    logger.info("Deduct mappings from for project %s", project.title)
    for case in project.access_cases.select_related("vlopse"):
        vlopse = case.vlopse
        logger.info("Building %s..", vlopse.name)
        # the mapping needs an input per DSA question it reads, answered or not
        answers = dict.fromkeys(input_types) | project.answers
        logger.info("%s has %s answers..", vlopse.name, len(answers))
        preview = build_application_preview(
            vlopse, build_mapping_input(answers, input_types)
        )
        kind = submission_kind(vlopse)
        submission = PlatformSubmission(platform=case, preview=preview, kind=kind)
        logger.info("Resulted in submission %s", submission)
        if kind == "email":
            # TODO: Vlopse has no recipient address yet; a mailto: application
            #  link is used if there is one
            link = vlopse.application_link
            submission.email_to = (
                link.removeprefix(MAILTO) if link.startswith(MAILTO) else ""
            )
            submission.email_subject = _("Data access application (DSA Art. 40(12))")
            submission.email_body = email_body(preview)
            submission.attachments = [
                value["name"]
                for key, value in answers.items()
                if input_types.get(key) == InputType.FILE_UPLOAD
                and isinstance(value, dict)
            ]
        else:
            submission.form_url = vlopse.application_link
        submissions.append(submission)
    return submissions
