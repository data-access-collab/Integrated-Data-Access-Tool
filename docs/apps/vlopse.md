# VLOPSE

`idat.vlopse` stores the **Very Large Online Platforms and Search Engines** researchers
can apply to, and how an application to each is made.

## Model

`Vlopse` has a unique `name` and `slug`, its `provider` and `eu_entity` (the legal
entity running it in the EU, shown in the platform picker), a `platform_type` (the
group in the platform picker), a `logo`, `platform_information`, whether an account is
required, an `application_link` (a URL, or an email address for `modality` "email"),
the application `modality` and whether it is `active`. Only active VLOPSEs can be
chosen in the wizard and are listed by the API.

The slug is the VLOPSE's key: the seed matches by it, and its mapping and question
files are named after it. Keep it when the VLOPSE is renamed.

`Provider` is the company behind one or more VLOPSEs (Meta: Facebook, Instagram,
WhatsApp), with a unique `slug` and `name`. Details: [code reference](../reference/code/vlopse.md).

## Seed data

`fixtures/vlopses.json` lists the providers and VLOPSEs:

```json
{
  "providers": [{"slug": "meta", "name": "Meta"}],
  "vlopses": [{"slug": "facebook", "name": "Facebook", "provider": "meta", "eu_entity": "Meta Platforms Ireland Limited", "...": "..."}]
}
```

Load it with `manage.py load_vlopses` (`services/seed.py`); migrations don't seed.
Providers and VLOPSEs are matched by `slug`, else by exact name: existing ones are
updated (renamed, too), new ones created. Nothing is deleted. A VLOPSE that is no
longer in the fixture is deactivated, and reactivated when it comes back. The fake
test VLOPSEs (`mastodon`, `myspace`; `TEST_VLOPSES` in `services/seed.py`) are never
deactivated. Every entry is validated (choices, URLs, logo allowlist); one invalid
entry aborts the whole load.

Changing a slug deactivates the old VLOPSE and creates a new one: its questions,
mapping and applications stay with the old one.

Migration `0004_providers_and_slugs` gave every existing VLOPSE a slug: Apple and Snap
the slugs of their services (`app-store`, `snapchat`), so `load_vlopses` renames them
in place; any other its slugified name.

Each platform also needs a mapping file in the form handler
(`idat/dsa40_form_handler/fixtures/vlopses/<slug>.json`) and its questions
(`fixtures/vlopse_questions/<slug>.json`); see
[Form handler](form-handler.md#vlopse-mappings). Without a mapping it can't be chosen.
