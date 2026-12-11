from __future__ import annotations

from pathlib import Path

from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand, CommandError, CommandParser

from idat.dsa40_form_handler.forms import AdminConfigForm
from idat.dsa40_form_handler.validation.config import FileConfigSource
from idat.vlopse.models import Vlopse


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
            f = AdminConfigForm(raw)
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
