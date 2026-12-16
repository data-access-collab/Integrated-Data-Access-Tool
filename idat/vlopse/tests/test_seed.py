from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from idat.dsa40_applications.tests.factories import AccessCaseFactory
from idat.vlopse.models import Provider, Vlopse
from idat.vlopse.services.seed import load_fixture, seed_vlopses
from idat.vlopse.tests.factories import ProviderFactory, VlopseFactory


def _data(*vlopses: dict, providers: list[dict] | None = None) -> dict:
    return {
        "providers": providers
        if providers is not None
        else [{"slug": "acme", "name": "Acme"}],
        "vlopses": list(vlopses),
    }


def _vlopse(name: str, **fields: object) -> dict:
    return {
        "slug": name.lower(),
        "name": name,
        "provider": "acme",
        "eu_entity": "Acme Ireland Ltd.",
        "platform_type": "social_media",
        "account_required": False,
        "application_link": "https://example.invalid/apply",
        "modality": "form",
        **fields,
    }


def _seed(data: dict):
    return seed_vlopses(data)


@pytest.mark.django_db
def test_creates_providers_and_vlopses():
    result = _seed(_data(_vlopse("Seedbook")))

    vlopse = Vlopse.objects.get(name="Seedbook")
    assert vlopse.provider.slug == "acme"
    assert vlopse.eu_entity == "Acme Ireland Ltd."
    assert vlopse.active
    assert (result.created, result.updated) == (1, 0)


@pytest.mark.django_db
def test_updates_existing_by_slug():
    provider = ProviderFactory.create(slug="acme", name="Old name")
    vlopse = VlopseFactory.create(
        slug="seedbook", name="Old Seedbook", provider=provider, modality="email"
    )

    result = _seed(_data(_vlopse("Seedbook", modality="form")))

    vlopse.refresh_from_db()
    provider.refresh_from_db()
    assert vlopse.name == "Seedbook"
    assert vlopse.modality == "form"
    assert provider.name == "Acme"
    assert (result.created, result.updated) == (0, 1)


@pytest.mark.django_db
def test_takes_over_a_vlopse_with_the_entry_name_but_another_slug():
    vlopse = VlopseFactory.create(name="Seedbook", slug="seed-book")

    result = _seed(_data(_vlopse("Seedbook")))

    vlopse.refresh_from_db()
    assert vlopse.slug == "seedbook"
    assert (result.created, result.updated) == (0, 1)


@pytest.mark.django_db
def test_deactivates_vlopses_missing_from_fixture_and_keeps_them():
    gone = VlopseFactory.create(name="Gone")
    AccessCaseFactory.create(vlopse=gone)

    result = _seed(_data(_vlopse("Seedbook")))

    gone.refresh_from_db()
    assert not gone.active
    assert result.deactivated >= 1


@pytest.mark.django_db
def test_keeps_test_vlopses_active():
    myspace = VlopseFactory.create(name="MySpace", slug="myspace", provider=None)

    _seed(_data(_vlopse("Seedbook")))

    myspace.refresh_from_db()
    assert myspace.active


@pytest.mark.django_db
def test_reactivates_vlopse_back_in_fixture():
    vlopse = VlopseFactory.create(name="Seedbook", active=False)

    _seed(_data(_vlopse("Seedbook")))

    vlopse.refresh_from_db()
    assert vlopse.active


@pytest.mark.django_db
def test_unknown_provider_is_rejected():
    with pytest.raises(ValidationError, match="unknown provider"):
        _seed(_data(_vlopse("Seedbook", provider="nope")))


@pytest.mark.django_db
def test_unknown_field_is_rejected():
    with pytest.raises(ValidationError, match="unknown fields operator"):
        _seed(_data(_vlopse("Seedbook", operator="Acme Ltd.")))


@pytest.mark.django_db
def test_invalid_entry_is_rejected():
    with pytest.raises(ValidationError, match="seedbook"):
        _seed(_data(_vlopse("Seedbook", logo="no-such-icon")))


@pytest.mark.django_db
def test_writes_nothing_when_an_entry_is_invalid():
    data = _data(_vlopse("Seedbook"), _vlopse("Brokenbook", modality="pigeon"))

    with pytest.raises(ValidationError, match="brokenbook"):
        _seed(data)

    assert not Vlopse.objects.filter(name="Seedbook").exists()
    assert not Provider.objects.filter(slug="acme").exists()


@pytest.mark.django_db
def test_shipped_fixture_loads():
    data = load_fixture()

    result = _seed(data)

    assert result.created + result.updated == len(data["vlopses"])
    assert Vlopse.objects.filter(active=True).count() == len(data["vlopses"])
