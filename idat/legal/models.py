"""Legal documents (terms of use, privacy policy, imprint) with numbered versions.

A version starts as a draft and is published once. Its text stays editable
afterwards (for typos); a change in substance goes into a new version, duplicated from
the published one. A published version can still be deleted for a day (to undo a
mistake), as long as nobody has accepted it. The current version is the newest
published one whose effective date has come.
"""

from __future__ import annotations

import datetime as dt

from django.conf import settings
from django.db import models
from django.db.models import Max, Q
from django.urls import reverse
from django.utils import timezone

# How long after publishing a version can still be deleted (if nobody accepted it).
DELETE_WINDOW = dt.timedelta(days=1)


class PublishedVersionError(Exception):
    """Raised when a version would be published twice or deleted when it can't be."""


class LegalDocument(models.Model):
    """One legal page."""

    class Kind(models.TextChoices):
        # values are the URL slugs: /legal/<kind>/
        TERMS = "terms-of-use", "Terms of use"
        PRIVACY = "privacy-policy", "Privacy policy"
        IMPRINT = "imprint", "Imprint"

    kind = models.CharField("Kind", max_length=32, choices=Kind, unique=True)
    title = models.CharField("Title", max_length=255)

    class Meta:
        verbose_name = "Legal document"
        verbose_name_plural = "Legal documents"
        ordering = ["kind"]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("legal:document", kwargs={"kind": self.kind})

    def current_version(self) -> LegalDocumentVersion | None:
        """The newest published version in effect today, or None."""
        return self.versions.in_effect().first()


class LegalDocumentVersionQuerySet(models.QuerySet["LegalDocumentVersion"]):
    def published(self) -> LegalDocumentVersionQuerySet:
        return self.filter(status=LegalDocumentVersion.Status.PUBLISHED)

    def in_effect(self) -> LegalDocumentVersionQuerySet:
        """Published and effective today or earlier, newest first."""
        return (
            self.published()
            .filter(effective_date__lte=timezone.localdate())
            .order_by("-effective_date", "-number")
        )


class LegalDocumentVersion(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    document = models.ForeignKey(
        LegalDocument,
        verbose_name="Document",
        on_delete=models.PROTECT,
        related_name="versions",
    )
    number = models.PositiveIntegerField(
        "Version",
        editable=False,
        help_text="Counts up per document; set when the version is created.",
    )
    status = models.CharField(
        "Status",
        max_length=16,
        choices=Status,
        default=Status.DRAFT,
        editable=False,
    )
    effective_date = models.DateField(
        "Effective date",
        null=True,
        blank=True,
        help_text=(
            "The version replaces the previous one on this day. Left empty, publishing "
            "sets it to today."
        ),
    )
    published_at = models.DateTimeField("Published at", null=True, editable=False)
    lead = models.TextField(
        "Lead",
        help_text=(
            "One or two plain sentences under the title: what the page is for, and "
            "that readers can write to us with questions."
        ),
    )
    body = models.TextField(
        "Body",
        blank=True,
        help_text=(
            "Markdown. '## Heading' starts a numbered section (in the table of "
            "contents), '### Heading' a numbered subsection in it, followed by text "
            "or a '- ' list. '#' as a first-level heading is ignored. "
            "Links: [text](https://…); to a section: [Your account](#section-2)."
        ),
    )
    change_summary = models.TextField(
        "Change summary",
        blank=True,
        help_text="What changed since the previous version; shown in the history.",
    )
    created_at = models.DateTimeField("Created at", auto_now_add=True)
    # Published versions stay editable (typos); this shows when one was last changed.
    updated_at = models.DateTimeField("Updated at", auto_now=True)

    objects = LegalDocumentVersionQuerySet.as_manager()

    class Meta:
        verbose_name = "Legal document version"
        verbose_name_plural = "Legal document versions"
        ordering = ["document", "-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "number"], name="legal_version_number_unique"
            ),
            models.CheckConstraint(
                condition=Q(status="draft")
                | Q(effective_date__isnull=False, published_at__isnull=False),
                name="legal_published_version_has_dates",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.document} v{self.number}"

    def save(self, *args, **kwargs) -> None:
        if self.number is None:
            last = self.document.versions.aggregate(last=Max("number"))["last"]
            self.number = (last or 0) + 1
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse(
            "legal:version",
            kwargs={"kind": self.document.kind, "number": self.number},
        )

    def delete(self, *args, **kwargs):  # noqa: ANN201
        if not self.can_be_deleted:
            msg = (
                f"{self} was published more than a day ago or has been accepted; it "
                "can't be deleted."
            )
            raise PublishedVersionError(msg)
        return super().delete(*args, **kwargs)

    @property
    def is_published(self) -> bool:
        return self.status == self.Status.PUBLISHED

    @property
    def can_be_deleted(self) -> bool:
        """Drafts always; published versions within DELETE_WINDOW of publishing and
        only while nobody has accepted them."""
        if not self.is_published:
            return True
        return (
            self.published_at is not None
            and timezone.now() - self.published_at < DELETE_WINDOW
            and not self.acceptances.exists()
        )

    def publish(self) -> None:
        """Freeze the draft; it takes effect on its effective date (default today)."""
        if self.is_published:
            msg = f"{self} is already published."
            raise PublishedVersionError(msg)
        self.effective_date = self.effective_date or timezone.localdate()
        self.published_at = timezone.now()
        self.status = self.Status.PUBLISHED
        self.save()

    def duplicate(self) -> LegalDocumentVersion:
        """A new draft (next number) with this version's text."""
        return LegalDocumentVersion.objects.create(
            document=self.document, lead=self.lead, body=self.body
        )


class TermsAcceptance(models.Model):
    """A user accepted a version of the terms of use (at sign-up)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="User",
        on_delete=models.CASCADE,
        related_name="terms_acceptances",
    )
    version = models.ForeignKey(
        LegalDocumentVersion,
        verbose_name="Version",
        on_delete=models.PROTECT,
        related_name="acceptances",
    )
    accepted_at = models.DateTimeField("Accepted at", auto_now_add=True)

    class Meta:
        verbose_name = "Terms acceptance"
        verbose_name_plural = "Terms acceptances"
        ordering = ["-accepted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "version"], name="legal_acceptance_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} accepted {self.version}"
