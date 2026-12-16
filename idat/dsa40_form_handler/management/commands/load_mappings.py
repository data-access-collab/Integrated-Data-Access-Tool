from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError, CommandParser

from idat.dsa40_form_handler.forms import ConfigForm
from idat.vlopse.models import Vlopse
from idat.vlopse.services.seed import TEST_VLOPSES

if TYPE_CHECKING:
    from collections.abc import Iterable

_VLOPSE_CONFIG_DIR = Path(__file__).parent.parent.parent / "fixtures" / "vlopses"

# Configs of TEST_VLOPSES are skipped when loading all configs, but can still be
# loaded by name (load_mappings mastodon).


class FileConfigSource:
    """The VLOPSE mapping configs as JSON files, one per VLOPSE, named after its
    slug: tiktok.json.
    Currently without caching as it's only run on startup or during testing"""

    def __init__(self, config_directory: Path | None = None) -> None:
        self.directory = config_directory or _VLOPSE_CONFIG_DIR

    def load(self, vlopse_slug: str) -> dict[str, object]:
        path = self.directory / f"{vlopse_slug}.json"
        with path.open() as f:
            return json.load(f)

    def ls(self) -> list[str]:
        return [p.stem for p in self._files() if p.stem not in TEST_VLOPSES]

    def _files(self) -> Iterable[Path]:
        return sorted(self.directory.glob("*.json"))


class Command(BaseCommand):
    help = "Load the VLOPSE mapping files into the database"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "vlopse",
            nargs="*",
            type=str,
            help="Slugs of the VLOPSEs to load. If none are given, all in --dir",
        )
        parser.add_argument(
            "--dir",
            type=Path,
            default=None,
            help="Defaults to DSA40_CONFIG_DIR.",
        )

    def handle(self, *args, **options) -> None:
        directory: Path = options["dir"]
        config_source = FileConfigSource(directory)
        vlopse_slugs = options["vlopse"] or config_source.ls()
        if not vlopse_slugs:
            msg = f"No *.json configs in {directory}."
            raise CommandError(msg)

        if not Vlopse.objects.count():
            self.stdout.write(self.style.WARNING("No vlopse configured."))
        for slug in vlopse_slugs:
            raw = config_source.load(slug)
            try:
                vlopse = Vlopse.objects.get(slug=slug)
            except Vlopse.DoesNotExist as e:
                msg = f"Vlopse with slug '{slug}' does not exist."
                raise CommandError(msg) from e
            # Clear current config state, if any exists
            try:
                config = vlopse.configuration
                msg = f"Clearing {config}"
                self.stdout.write(msg)
                config.delete()
            except ObjectDoesNotExist:
                pass

            raw["vlopse"] = vlopse
            f = ConfigForm(raw)
            num_maps = len(raw["mappings"])
            num_conds = len(raw["conditions"])
            msg = (
                f"Loaded {num_maps} mapping(s) and {num_conds} condition(s) for {slug}"
            )
            self.stdout.write(msg)
            if not f.is_valid():
                msg = f"Mapping configuration for {slug} failed to load."
                raise CommandError(msg, f.errors)
            result = f.save()
            self.stdout.write(f"Saved {result}")

        self.stdout.write(
            self.style.SUCCESS(f"Wrote {len(vlopse_slugs)} vlopse configuration(s).")
        )
