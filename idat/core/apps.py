from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CoreConfig(AppConfig):
    name = "idat.core"
    verbose_name = _("IDAT Core App")

    def ready(self) -> None:
        from idat.core import checks  # noqa: F401, PLC0415 registers the system checks
