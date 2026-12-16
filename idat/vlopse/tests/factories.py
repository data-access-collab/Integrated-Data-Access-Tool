from __future__ import annotations

from django.utils.text import slugify
from factory import Faker, LazyAttribute, Sequence, SubFactory, fuzzy
from factory.django import DjangoModelFactory

from idat.vlopse.models import Provider, Vlopse


class ProviderFactory(DjangoModelFactory[Provider]):
    slug = Sequence(lambda n: f"provider-{n}")
    name = Sequence(lambda n: f"Provider {n}")

    class Meta:
        model = Provider
        skip_postgeneration_save = True


class VlopseFactory(DjangoModelFactory[Vlopse]):
    name = Faker("name")
    slug = LazyAttribute(lambda o: slugify(o.name))
    provider = SubFactory(ProviderFactory)
    eu_entity = Faker("company")
    platform_type = fuzzy.FuzzyChoice(Vlopse.PlatformType.values)
    platform_information = Faker("paragraph")
    account_required = Faker("pybool")
    application_link = Faker("url")
    modality = fuzzy.FuzzyChoice(Vlopse.ApplicationModality.values)

    class Meta:
        model = Vlopse
        skip_postgeneration_save = True
