from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models, transaction
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from idat.users.validators import validate_orcid


class IdatUserManager(UserManager):
    """Custom user model manager where email is the unique identifier for
    authentication."""

    def _create_user(
        self, email: str | None = None, password: str | None = None, **extra_fields
    ) -> User:
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(
        self, email: str | None = None, password: str | None = None, **extra_fields
    ) -> User:
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(
        self, email: str | None = None, password: str | None = None, **extra_fields
    ) -> User:
        return self._create_user(
            email, password, is_staff=True, is_superuser=True, **extra_fields
        )


class User(AbstractUser):
    """
    Custom user model for Integrated Data Access Tool. Users log in with their
    e-mail.
    If adding fields that need to be filled at user signup, check forms.UserSignupForm.
    """

    username = None  # e-mail address is used as ID
    email = models.EmailField(_("institutional e-mail"), unique=True)
    orcid = models.CharField(
        _("ORCID iD"),
        max_length=19,
        unique=True,
        null=True,  # many users may not have one
        blank=True,
        validators=[validate_orcid],
        help_text=_("Format: 0000-0000-0000-0000"),
    )
    personal_email = models.EmailField(
        _("personal e-mail"),
        blank=True,
    )
    location = models.CharField(_("location"), max_length=255, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []  # AbstractUser puts "email" here

    objects = IdatUserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="user_email_unique"),
        ]

    def get_absolute_url(self) -> str:
        return reverse("users:detail")

    @property
    def display_name(self) -> str:
        """Short name for the app sidebar: "Jana D.", else the e-mail."""
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name[:1]}."
        return self.first_name or self.email

    @property
    def initials(self) -> str:
        """For the avatar: first letters of first and last name, else of the e-mail."""
        initials = (self.first_name[:1] + self.last_name[:1]).upper()
        return initials or self.email[:1].upper()

    @property
    def primary_affiliation(self) -> Affiliation | None:
        return self.affiliations.filter(is_primary=True).first()


class Affiliation(models.Model):
    """
    A researcher's membership of a research organisation. Each user enters their own;
    the first one becomes the primary one.
    """

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="affiliations"
    )
    organisation = models.CharField(_("organisation"), max_length=255)
    role = models.CharField(_("role"), max_length=255, blank=True)
    location = models.CharField(_("location"), max_length=255, blank=True)
    is_primary = models.BooleanField(_("primary"), default=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "created_at", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(is_primary=True),
                name="affiliation_one_primary_per_user",
            ),
        ]

    def __str__(self) -> str:
        return self.organisation

    def save(self, *args, **kwargs) -> None:
        """A user's first affiliation becomes the primary one."""
        if self._state.adding and not self.user.affiliations.exists():
            self.is_primary = True
        super().save(*args, **kwargs)

    def make_primary(self) -> None:
        """Make this the user's primary affiliation instead of the current one."""
        with transaction.atomic():
            User.objects.select_for_update().get(pk=self.user_id)
            for other in self.user.affiliations.filter(is_primary=True).exclude(
                pk=self.pk
            ):
                other.is_primary = False
                other.save(update_fields=["is_primary"])
            self.is_primary = True
            self.save(update_fields=["is_primary"])

    @property
    def can_be_removed(self) -> bool:
        return (
            not self.is_primary
            or not self.user.affiliations.exclude(pk=self.pk).exists()
        )
