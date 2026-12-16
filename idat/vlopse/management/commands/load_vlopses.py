from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from idat.vlopse.services.seed import load_fixture, seed_vlopses


class Command(BaseCommand):
    help = (
        "Create or update the providers and VLOPSEs from vlopse/fixtures/vlopses.json "
        "(matched by slug). VLOPSEs missing from the fixture are deactivated, "
        "never deleted."
    )

    def handle(self, *args, **options) -> None:
        try:
            result = seed_vlopses(load_fixture())
        except ValidationError as e:
            raise CommandError("\n".join(e.messages)) from e
        self.stdout.write(self.style.SUCCESS(str(result)))
