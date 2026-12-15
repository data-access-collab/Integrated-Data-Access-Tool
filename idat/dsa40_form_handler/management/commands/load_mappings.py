from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError, CommandParser

from idat.dsa40_form_handler.forms import ConfigForm
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from collections.abc import Iterable

_VLOPSE_CONFIG_DIR = Path(__file__).parent.parent.parent / "fixtures" / "vlopses"

# Configs in the fixture directory that only exist for tests: skipped when loading
# all configs, but can still be loaded by name (load_mappings mastodon).
TEST_VLOPSES = ["mastodon", "myspace"]


class FileConfigSource:
    """The VLOPSE mapping configs as JSON files, one per VLOPSE: tiktok.json.
    Currently without caching as it's only run on startup or during testing"""

    def __init__(self, config_directory: Path | None = None) -> None:
        self.directory = config_directory or _VLOPSE_CONFIG_DIR

    def load(self, platform_name: str) -> dict[str, object]:
        path = self.directory / _config_filename(platform_name)
        with path.open() as f:
            return json.load(f)

    def ls(self) -> list[str]:
        return [p.stem for p in self._files() if p.stem not in TEST_VLOPSES]

    def _files(self) -> Iterable[Path]:
        return sorted(self.directory.glob("*.json"))


def _config_filename(platform_name: str) -> str:
    """The config file of a VLOPSE: its name in lowercase ("TikTok" -> tiktok.json),
    as the files are named, so the lookup also works on case-sensitive filesystems."""
    return f"{platform_name.lower()}.json"


class Command(BaseCommand):
    help = "Load the VLOPSE mapping files into the database"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "vlopse",
            nargs="*",
            type=str,
            help="Which vlopse to load. If non are specified, loading all in --dir",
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
        names = options["vlopse"] or config_source.ls()
        if not names:
            msg = f"No *.json configs in {directory}."
            raise CommandError(msg)

        if not Vlopse.objects.count():
            self.stdout.write(self.style.WARNING("No vlopse configured."))
        for name in names:
            raw = config_source.load(name)
            try:
                vlopse = Vlopse.objects.get(name__iexact=name)
            except Vlopse.DoesNotExist as e:
                msg = f"Vlopse {name} does not exist."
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
                f"Loaded {num_maps} mapping(s) and {num_conds} condition(s) for {name}"
            )
            self.stdout.write(msg)
            if not f.is_valid():
                msg = f"Mapping configuration for {name} failed to load."
                raise CommandError(msg, f.errors)
            result = f.save()
            self.stdout.write(f"Saved {result}")

        self.stdout.write(
            self.style.SUCCESS(f"Wrote {len(names)} vlopse configuration(s).")
        )
