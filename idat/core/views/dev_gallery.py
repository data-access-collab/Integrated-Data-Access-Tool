"""DEBUG-only component gallery (/dev/components/), wired in config/urls.py.

Form-field components are demoed with real BoundFields: `form` is unbound (initial
values), `form_errors` is bound to empty data so every required field shows its error.
dev/_section.html passes the light or dark set to each copy of a demo.
"""

import datetime
import json
from typing import Any

from django import forms
from django.views.generic import TemplateView

from idat.core.forms.fields import country_choices
from idat.core.forms.widgets import TileRadioSelect
from idat.core.icons import icons
from idat.dsa40_wizard.steps import WizardStep
from idat.dsa40_wizard.views import get_wizard_steps

DPIA_LABEL = "Data-protection impact assessment"
# File Upload demo config, in the format the DSA40 wizard's ClientFileWidget renders.
CLIENT_FILE_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
DEMO_FILE = {
    "name": "data-protection-impact-assessment.pdf",
    "size": 2_516_582,
    "type": "application/pdf",
    "sha256": "0" * 64,
}


class GalleryDemoForm(forms.Form):
    accept_terms = forms.BooleanField(
        label="Data will only be used for non-commercial research",
        help_text="Required by Art. 40(8) DSA.",
    )
    newsletter = forms.BooleanField(
        label="Send me updates about my application",
        required=False,
        initial=True,
    )
    # Yes / No / unset. NullBooleanField skips the required check; clean_ enforces it.
    has_ethics_approval = forms.NullBooleanField(
        label="Has your project received ethics approval?",
    )
    is_affiliated = forms.NullBooleanField(
        label="Are you affiliated with a research organisation?",
        required=False,
        initial=False,
    )

    institutional_email = forms.EmailField(
        label="Institutional e-mail",
        help_text="Used by platforms to verify your affiliation.",
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput,
        help_text="At least 15 characters.",
    )
    project_title = forms.CharField(
        label="Project title",
        max_length=120,
        required=False,
        initial="Recommender systems and minors",
    )

    research_question = forms.CharField(
        label="Describe your research question",
        widget=forms.Textarea,
        max_length=1500,
        help_text=(
            "Platforms use this to judge whether your request fits Art. 40(4) DSA."
        ),
    )

    organisation_type = forms.ChoiceField(
        label="Organisation type",
        choices=[
            ("", "---------"),
            ("university", "University"),
            ("research_institute", "Research institute"),
            ("ngo", "Non-profit / NGO"),
            ("other", "Other"),
        ],
        help_text="As registered with your national research authority.",
    )
    funding_source = forms.ChoiceField(
        label="Funding source",
        choices=[("public", "Public"), ("private", "Private"), ("mixed", "Mixed")],
        required=False,
        initial="public",
    )

    planned_start = forms.DateField(
        label="Planned start of data access",
        initial=datetime.date(2027, 3, 14),
    )

    risk_categories = forms.MultipleChoiceField(
        label="Further systemic-risk categories (Art. 34(1))",
        choices=[
            ("illegal_content", "Dissemination of illegal content"),
            ("fundamental_rights", "Fundamental rights"),
            ("civic_discourse", "Civic discourse & elections"),
            ("public_health", "Public health & minors' well-being"),
        ],
        initial=["fundamental_rights", "civic_discourse"],
        help_text="Pick any that apply.",
    )

    country = forms.ChoiceField(
        label="Country of your research organisation",
        choices=country_choices,
        initial="DE",
        help_text="ISO 3166-1 · platforms check EU establishment",
    )

    # Tile Radio Group
    access_route = forms.ChoiceField(
        label="How do you want to request data?",
        choices=[
            ("api", "Researcher API"),
            ("export", "Data export"),
            ("onsite", "Secure on-site access"),
        ],
        widget=TileRadioSelect(
            icons={"api": "database", "export": "download", "onsite": "building"},
            descriptions={
                "api": "Query the platform's research API yourself.",
                "export": "The platform sends a prepared dataset.",
            },
        ),
        help_text="Platforms offer different routes; you can change this later.",
    )
    message_kind = forms.ChoiceField(
        label="Which message is it?",
        choices=[
            ("received", "A message I <b>received</b>"),
            ("sent", "A message I <b>sent</b>"),
        ],
        widget=TileRadioSelect(
            html_labels=True, icons={"received": "inbox", "sent": "send"}
        ),
        required=False,
        initial="sent",
    )

    # File Upload: only the server-side error needs a field; the other states use
    # props (client_file in the view context).
    dpia = forms.FileField(label=DPIA_LABEL)

    # Platform Answer Group: one answer per platform (PlatformScopedGroup).
    data_request_tiktok = forms.CharField(
        label="TikTok: which data do you request?",
        widget=forms.Textarea,
        max_length=1500,
        required=False,
        help_text="TikTok asks for API endpoints and fields.",
    )
    data_request_instagram = forms.CharField(
        label="Instagram: which data do you request?",
        widget=forms.Textarea,
        max_length=1500,
        required=False,
        initial="Public posts and Reels from EU accounts with political-ad labels.",
        help_text="Meta asks for Content Library product names.",
    )
    data_request_youtube = forms.CharField(
        label="YouTube: which data do you request?",
        widget=forms.Textarea,
        max_length=1500,
        required=False,
        help_text="YouTube asks for Researcher Program data types.",
    )

    submitted_youtube = forms.BooleanField(
        label="I've submitted this application — start tracking it",
        required=False,
    )

    # Dialog / Withdraw application
    reason = forms.ChoiceField(
        label="Reason (optional)",
        choices=[
            ("", "Select a reason"),
            ("scope", "Project scope changed"),
            ("funding", "Funding ended"),
            ("other_source", "Got the data elsewhere"),
            ("other", "Other"),
        ],
        required=False,
        initial="scope",
    )
    share_reason = forms.BooleanField(
        label="Share the reason anonymously with the community", required=False
    )

    # Dialog / Request modification
    types = forms.MultipleChoiceField(
        label="What do you want to change?",
        choices=[
            ("access_quota", "Access quota"),
            ("collaborators", "Collaborators"),
            ("data_scope", "Data scope"),
            ("access_period", "Access period"),
            ("technical_setup", "Technical setup"),
            ("other", "Other"),
        ],
        widget=forms.CheckboxSelectMultiple,
        help_text="Pick all that apply. They go into the e-mail subject.",
        initial=["access_quota", "collaborators"],
    )
    description = forms.CharField(
        label="Describe the change",
        widget=forms.Textarea,
        max_length=2000,
        help_text=(
            "What should change and why your research needs it. "
            "It goes into the e-mail as you write it."
        ),
        initial=(
            "Please raise our daily request quota from 1,000 to 5,000 for the "
            "election period (May–June 2027) and add Dr. Max Muster (Weizenbaum "  # noqa: RUF001
            "Institute) as a collaborator. Both are needed for the second wave of "
            "data collection described in section 3 …"
        ),
    )
    recipient = forms.EmailField(
        label="Send to",
        help_text=(
            "TikTok’s research contact from your case. "  # noqa: RUF001
            "Change it if TikTok gave you another address."
        ),
        initial="DSA-Researcher-Access@tiktok.com",
    )

    @property
    def data_request_platforms(self) -> list[dict[str, Any]]:
        return [
            {"name": "TikTok", "field": self["data_request_tiktok"]},
            {"name": "Instagram", "field": self["data_request_instagram"]},
            {"name": "YouTube", "field": self["data_request_youtube"]},
        ]

    def clean_has_ethics_approval(self) -> bool:
        value = self.cleaned_data["has_ethics_approval"]
        if value is None:
            msg = "Please answer yes or no."
            raise forms.ValidationError(msg)
        return value


class DefaultRenderingForm(forms.Form):
    """A plain Django form with no component wiring: {{ form }} renders it with the
    UI components (IdatFormRenderer), one per stock widget."""

    full_name = forms.CharField(help_text="As in your passport.")
    email = forms.EmailField(required=False)
    team_size = forms.IntegerField(min_value=1)
    summary = forms.CharField(widget=forms.Textarea, required=False)
    role = forms.ChoiceField(
        choices=[("pi", "Principal investigator"), ("co", "Co-PI")]
    )
    topics = forms.MultipleChoiceField(
        choices=[("health", "Public health"), ("elections", "Elections")],
        required=False,
    )
    start = forms.DateField(required=False)
    consent = forms.BooleanField(label="I agree to the terms")
    has_ethics_approval = forms.NullBooleanField(label="Ethics approval?")
    attachment = forms.FileField(required=False)
    # no component yet: native widget inside <c-field-layout>
    meeting_time = forms.TimeField(required=False)


def _list_question(key: str, text: str, input_type: str = "text", **extra) -> Any:  # noqa: ANN401
    """An unsaved DSAQuestion for the list demos (no database)."""
    from idat.dsa40_form_handler.models import DSAQuestion  # noqa: PLC0415

    options = extra.pop("options", None)
    config = (
        {"type": "selection", "options": options, "multiple": False}
        if options
        else None
    )
    return DSAQuestion(
        key=key, text=text, input_type=input_type, config=config, **extra
    )


def _collaborators_field(*, max_entries: int, required: bool = True) -> forms.Field:
    """Form / Item Block demo: collab-list as Google Search asks it (with the Google
    account follow-up inside each researcher)."""
    from idat.dsa40_form_handler.form_field_types import ListConfig  # noqa: PLC0415
    from idat.dsa40_wizard.forms import FormQuestion  # noqa: PLC0415
    from idat.dsa40_wizard.lists import ListField, ListOptions  # noqa: PLC0415

    entries = [
        FormQuestion(_list_question("collab-email", "E-mail (institutional)"), True),
        FormQuestion(
            _list_question(
                "collab-google",
                "Is this e-mail address linked to a Google account?",
                "selection",
                options=["Yes", "No"],
                help_text="Only Google Search asks this, for each researcher.",
            ),
            False,
        ),
        FormQuestion(
            _list_question(
                "collab-gmail",
                "E-mail address of the Google account",
                help_text="Google gives this account access to the data.",
                show_when={"question": "collab-google", "values": ["No"]},
            ),
            True,
        ),
        FormQuestion(_list_question("collab-first-name", "First name"), True),
        FormQuestion(_list_question("collab-last-name", "Last name"), True),
        FormQuestion(_list_question("collab-organisation", "Organisation"), True),
        FormQuestion(
            _list_question(
                "collab-role",
                "Role in the project",
                "selection",
                options=["Co-investigator", "Data analyst", "Research assistant"],
            ),
            False,
        ),
    ]
    config = ListConfig(
        type="list",
        entries=[
            {"key": "collab-email"},
            {"key": "collab-google"},
            {"key": "collab-gmail"},
            {"key": "collab-first-name", "width": "half"},
            {"key": "collab-last-name", "width": "half"},
            {"key": "collab-organisation"},
            {"key": "collab-role"},
        ],
        noun="researcher",
        add_label="Add researcher",
        name_from=["collab-first-name", "collab-last-name"],
        link_by="collab-email",
    )
    return ListField(
        config=config,
        entry_questions=entries,
        options=ListOptions(max_entries=max_entries, max_platform="Google Search"),
        label="Other researchers involved",
        help_text=(
            "One entry per researcher. Open one to edit it; every entry asks the "
            "same questions. Some questions appear only after a certain answer."
        ),
        required=required,
    )


ANA = {
    "collab-email": "ana.ruiz@univie.ac.at",
    "collab-google": "Yes",
    "collab-first-name": "Ana",
    "collab-last-name": "Ruiz",
    "collab-organisation": "University of Vienna",
    "collab-role": "Co-investigator",
}
JONAS = {
    "collab-email": "j.berg@weizenbaum-institut.de",
    "collab-google": "No",
    "collab-gmail": "jonas.berg.research@gmail.com",
    "collab-first-name": "Jonas",
    "collab-last-name": "Berg",
    "collab-organisation": "Weizenbaum Institute",
    "collab-role": "Data analyst",
}
MEI = {
    "collab-email": "m.lin@hertie-school.org",
    "collab-first-name": "Mei",
    "collab-last-name": "Lin",
    "collab-role": "Research assistant",
}


class ListDemoForm(forms.Form):
    """Form / Item Block and Review / Item List demos."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["several"] = _collaborators_field(max_entries=9)
        self.fields["one"] = _collaborators_field(max_entries=9)
        self.fields["maximum"] = _collaborators_field(max_entries=3)
        self.fields["errors"] = _collaborators_field(max_entries=9)


class ComponentGalleryView(TemplateView):
    template_name = "dev/components.html"

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        # One set per theme copy, so ids are unique on the page.
        context["forms"] = {theme: self._forms(theme) for theme in ("light", "dark")}
        context["submission"] = self._submission_demo()
        context["client_file"] = {
            "label": DPIA_LABEL,
            "types": json.dumps(CLIENT_FILE_TYPES),
            "accept": ",".join(CLIENT_FILE_TYPES),
            "max_size": 10 * 1024 * 1024,
            "hint": "PDF or DOCX · max. 10 MB",
            "stored": json.dumps(DEMO_FILE),
        }
        # Every <c-icon> name: the icon allowlist.
        context["icon_names"] = sorted(icons())
        # Wizard / Sidebar demos: links stay on the gallery page.
        context["wizard_steps_demo"] = {
            step.replace("-", "_"): [
                s._replace(href="#wizard-sidebar" if s.href else "")
                for s in get_wizard_steps(step)
            ]
            for step in WizardStep
        }
        return context

    @staticmethod
    def _submission_demo() -> dict[str, Any]:
        return {
            "email_body": "Research question:\nHow do recommender systems …",
            "attachments": [
                "application-snapchat.pdf",
                "data-protection-impact-assessment.pdf",
            ],
        }

    @staticmethod
    def _forms(theme: str) -> dict[str, forms.Form]:
        form_errors = GalleryDemoForm(data={}, prefix=f"{theme}-err")
        form_errors.is_valid()
        return {
            "form": GalleryDemoForm(prefix=theme),
            "form_errors": form_errors,
            # Dialogs: second copy opened as a real modal next to the in-place preview.
            "modal_form": GalleryDemoForm(prefix=f"{theme}-modal"),
            # Two-step dialogs: in-place preview of the second step.
            "second_form": GalleryDemoForm(prefix=f"{theme}-second"),
            "default_form": DefaultRenderingForm(prefix=f"{theme}-default"),
            "lists_form": ListDemoForm(
                prefix=f"{theme}-lists",
                initial={
                    "several": [ANA, JONAS, MEI],
                    "one": [ANA],
                    "maximum": [ANA, MEI, JONAS],
                },
            ),
            "lists_errors_form": ComponentGalleryView._list_errors_form(theme),
        }

    @staticmethod
    def _list_errors_form(theme: str) -> forms.Form:
        """Item with error: a submitted list whose second researcher has answers to
        fix (Google account e-mail missing, organisation empty)."""
        prefix = f"{theme}-lists-err"
        data = {}
        for n, entry in enumerate(
            [ANA, {**JONAS, "collab-gmail": "", "collab-organisation": ""}, MEI]
        ):
            data[f"{prefix}-errors-{n}"] = ""
            for key, value in entry.items():
                data[f"{prefix}-errors-{n}-{key}"] = value
        form = ListDemoForm(data=data, prefix=prefix)
        form.fields = {"errors": form.fields["errors"]}
        form.is_valid()
        return form
