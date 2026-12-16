from __future__ import annotations

import json
from io import StringIO

import pytest
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command

from idat.dsa40_form_handler.models import QuestionCategory
from idat.dsa40_form_handler.tests.factories import (
    DsaQuestionFactory,
    VlopseQuestionFactory,
)
from idat.dsa40_wizard.models import WizardInfo
from idat.dsa40_wizard.services.wizard_info_seed import record_key, seed_wizard_infos
from idat.vlopse.tests.factories import ProviderFactory, VlopseFactory

pytestmark = pytest.mark.django_db


def card(key="card", **fields) -> dict:
    """A card record as export_idat.py writes it, with a key."""
    return {
        "key": key,
        "presentation": "card",
        "kind": "requirement",
        "title": "What's required",
        "body": "**Data** for research on systemic risks only.",
        "source": "Source: Art. 40(12) DSA",
        "url": "https://eur-lex.europa.eu/eli/reg/2022/2065/oj",
        "order": 0,
        "steps": [],
        "sections": [QuestionCategory.CONTACT],
        "dsa_questions": [],
        "vlopse_questions": [],
        "platform": "",
        "suggested": False,
        **fields,
    }


def test_seed_creates_tips_with_source_kind_and_targets():
    question = DsaQuestionFactory(key="t-sysrisk")
    platform_question = VlopseQuestionFactory(key="t-A1", vlopse=VlopseFactory())

    result = seed_wizard_infos(
        [
            card(dsa_questions=["t-sysrisk"], vlopse_questions=["t-A1"]),
            {**card("tip"), "presentation": "accordion", "kind": "", "title": "How?"},
        ]
    )

    assert (result.created, result.updated, result.deleted) == (2, 0, 0)
    info = WizardInfo.objects.get(key="card")
    assert info.kind == WizardInfo.Kind.REQUIREMENT
    assert info.tone == WizardInfo.Tone.NEUTRAL  # the kind's colour
    assert info.source == "Source: Art. 40(12) DSA"
    assert info.url.startswith("https://eur-lex")
    assert info.body.startswith("**Data**")  # markup kept, rendered by |help_markup
    assert list(info.dsa_questions.all()) == [question]
    assert list(info.vlopse_questions.all()) == [platform_question]
    accordion = WizardInfo.objects.get(key="tip")
    assert (accordion.kind, accordion.tone) == ("", "")


def test_seed_keeps_an_explicit_tone_and_accepts_records_without_kind():
    seed_wizard_infos([card(tone="danger"), card("old", kind="", tone="info")])

    assert WizardInfo.objects.get(key="card").tone == "danger"
    # today's export: a tone and no kind
    assert WizardInfo.objects.get(key="old").tone == "info"


def test_seed_updates_by_key_and_deletes_imported_tips_it_no_longer_lists():
    seed_wizard_infos([card("a"), card("b")])
    handmade = WizardInfo.objects.create(
        presentation="card", tone="info", title="Admin", body="…"
    )

    result = seed_wizard_infos([card("a", title="Renamed")])

    assert (result.created, result.updated, result.deleted) == (0, 1, 1)
    assert WizardInfo.objects.get(key="a").title == "Renamed"
    assert set(WizardInfo.objects.values_list("pk", flat=True)) == {
        WizardInfo.objects.get(key="a").pk,
        handmade.pk,  # made in the admin: kept
    }


def test_seed_skips_drafts_unless_asked():
    records = [card("accepted"), card("draft", suggested=True)]

    result = seed_wizard_infos(records)

    assert result.skipped_suggested == 1
    assert list(WizardInfo.objects.values_list("key", flat=True)) == ["accepted"]

    seed_wizard_infos(records, include_suggested=True)
    assert WizardInfo.objects.count() == 2


def test_seed_gives_records_without_key_a_stable_one():
    record = card()
    del record["key"]

    seed_wizard_infos([record])
    seed_wizard_infos([record])

    assert WizardInfo.objects.count() == 1
    assert WizardInfo.objects.get().key == record_key(record)
    assert record_key(record).startswith("whats-required-")


def test_seed_scopes_tips_to_a_vlopse_or_all_of_a_provider():
    google = ProviderFactory(slug="t-google")
    youtube = VlopseFactory(slug="t-youtube", provider=google)
    maps = VlopseFactory(slug="t-maps", provider=google)
    VlopseFactory(slug="t-tiktok")

    result = seed_wizard_infos(
        [
            card("yt", platform="t-youtube"),
            card("google", platform="t-google"),
            card("all"),
            card("unknown", platform="myspace-2"),
        ]
    )

    assert set(WizardInfo.objects.get(key="yt").vlopses.all()) == {youtube}
    assert set(WizardInfo.objects.get(key="google").vlopses.all()) == {youtube, maps}
    assert not WizardInfo.objects.get(key="all").vlopses.exists()
    # an unknown platform: skipped, not shown everywhere
    assert not WizardInfo.objects.filter(key="unknown").exists()
    assert any("myspace-2" in warning for warning in result.warnings)


def test_seed_drops_unknown_question_keys_with_a_warning():
    result = seed_wizard_infos([card(sections=[], dsa_questions=["gone"])])

    assert not WizardInfo.objects.get(key="card").dsa_questions.exists()
    assert any("gone" in warning for warning in result.warnings)
    assert any("shown nowhere" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    "records",
    [
        [card(presentation="card", kind="", tone="")],  # a card needs a tone
        [card(sections=["no-such-section"])],
        [card(url="not a url")],
        [card(colour="red")],  # unknown field
        [card("same"), card("same")],
    ],
)
def test_seed_rejects_invalid_records_and_saves_nothing(records):
    with pytest.raises(ValidationError):
        seed_wizard_infos([card("valid"), *records])

    assert not WizardInfo.objects.exists()


def test_load_wizard_infos_command(tmp_path):
    path = tmp_path / "wizard_infos.json"
    path.write_text(json.dumps([card(), card("draft", suggested=True)]))
    out = StringIO()

    call_command("load_wizard_infos", path, stdout=out)

    assert "1 created" in out.getvalue()
    assert "1 drafts skipped" in out.getvalue()
    call_command("load_wizard_infos", path, "--include-suggested", stdout=out)
    assert WizardInfo.objects.count() == 2


def test_load_wizard_infos_command_reports_errors(tmp_path):
    path = tmp_path / "wizard_infos.json"
    path.write_text(json.dumps([card(url="not a url")]))

    with pytest.raises(CommandError, match="url"):
        call_command("load_wizard_infos", path, stdout=StringIO())
    with pytest.raises(CommandError, match="No such file"):
        call_command("load_wizard_infos", tmp_path / "missing.json")
