from typing import TYPE_CHECKING, ClassVar

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.db import models
from django.utils.translation import gettext_lazy as _

from idat.core.icons import icons

if TYPE_CHECKING:
    from idat.dsa40_form_handler.models import VLOPSEMappingConfiguration


def validate_icon_name(name: str) -> None:
    """Reject names that are not in idat/assets/icons/allowlist.json: <c-icon> raises
    on unknown names, which would break every page showing the VLOPSE."""
    if name not in icons():
        raise ValidationError(
            _("No icon named %(name)s in idat/assets/icons/allowlist.json."),
            code="unknown_icon",
            params={"name": name},
        )


def validate_application_link(value: str) -> None:
    """A web form's URL, or the address to write to for modality "email"."""
    try:
        URLValidator()(value)
    except ValidationError:
        try:
            validate_email(value)
        except ValidationError:
            msg = "Enter a URL or an email address."
            raise ValidationError(msg, code="invalid_link") from None


class Provider(models.Model):
    """The company behind one or more VLOPSEs (e.g., Google: YouTube, Google Search)."""

    slug = models.SlugField(unique=True)
    name = models.CharField(
        "Name", max_length=255, unique=True, help_text='e.g. "TikTok (ByteDance)"'
    )

    class Meta:
        ordering: ClassVar = ["name"]

    def __str__(self) -> str:
        return self.name


class Vlopse(models.Model):
    """
    Top Level Configuration object for a
    Very Large Online Platforms and Search Engines (VLOPSE)
    """

    # 1:1 relationship defined on VLOPSEMappingConfiguration model
    configuration: VLOPSEMappingConfiguration

    class ApplicationModality(models.TextChoices):
        UNKNOWN = "unknown", _("Unknown")
        FORM = "form", _("Web form")
        EMAIL = "email", _("E-mail")
        ICPSR = "icpsr", _("ICPSR portal")

    class PlatformType(models.TextChoices):
        """Groups of the platform picker, in display order."""

        SOCIAL_MEDIA = "social_media", _("Social media & video")
        SEARCH_ENGINE = "search_engine", _("Search engines")
        MARKETPLACE = "marketplace", _("Marketplaces")
        APP_STORE = "app_store", _("App stores")
        MAPS_TRAVEL = "maps_travel", _("Maps & travel")
        KNOWLEDGE = "knowledge", _("Knowledge")
        ADULT = "adult", _("Adult content")
        OTHER = "other", _("Other")

    name = models.CharField(
        _("Name of the VLOPSE"),
        blank=False,
        max_length=255,
        unique=True,
        db_index=True,
    )
    # The VLOPSE's key: load_vlopses matches by it, and its mapping and question
    # files are named after it (fixtures/vlopses/<slug>.json). Keep it when renaming.
    slug = models.SlugField(unique=True)

    # Kept nullable for VLOPSEs outside the seed (the mastodon/myspace test fixtures).
    provider = models.ForeignKey(
        Provider,
        verbose_name="Provider",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="vlopses",
    )
    eu_entity = models.CharField(
        "EU entity",
        max_length=255,
        blank=True,
        help_text=(
            'Legal entity running the service in the EU, e.g. "Google Ireland Ltd.". '
            "Shown in the platform picker."
        ),
    )

    platform_type = models.CharField(
        _("Type"),
        max_length=20,
        choices=PlatformType,
        default=PlatformType.OTHER,
        help_text=_("Group in the platform picker."),
    )
    logo = models.CharField(
        _("Logo"),
        max_length=50,
        blank=True,
        validators=[validate_icon_name],
        help_text=_(
            "Icon shown as the logo, rendered with <c-icon>: a name from "
            'idat/assets/icons/allowlist.json, e.g. "logo-tiktok". '
            "Empty shows the first letter."
        ),
    )
    platform_information = models.TextField(blank=True)
    account_required = models.BooleanField(default=False)
    application_link = models.CharField(
        max_length=500,
        blank=True,
        validators=[validate_application_link],
        help_text="The application form's URL, or the email address to apply to.",
    )
    modality = models.CharField(
        max_length=10,
        choices=ApplicationModality,
        default=ApplicationModality.UNKNOWN,
    )

    active = models.BooleanField(
        "Active",
        default=True,
        help_text=(
            "Only active VLOPSEs can be chosen in the wizard. load_vlopses "
            "deactivates those no longer in its fixture."
        ),
    )

    class Meta:
        verbose_name = "VLOPSE"
        verbose_name_plural = "VLOPSEs"

    def __str__(self) -> str:
        return self.name

    @property
    def application_url(self) -> str:
        """application_link as a link target: email addresses as mailto:."""
        link = self.application_link
        # validate_application_link: a URL always has "://", else it's an address
        if link and "://" not in link:
            return f"mailto:{link}"
        return link
