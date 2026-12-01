"""A submitted DSA40 Research Project: what the wizard's draft becomes once a
logged-in user submits it."""

from __future__ import annotations

from pathlib import PurePath
from typing import TYPE_CHECKING, ClassVar

from django.conf import settings
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from idat.dsa40_form_handler.models import DSAQuestion, InputType, VLOPSEQuestion
from idat.users.models import User
from idat.vlopse.models import Vlopse

if TYPE_CHECKING:
    from django.db.models import QuerySet


class ResearchProject(models.Model):
    """A research project applying for data access in multiple cases."""

    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        RUNNING = "running", "Running"
        DATA_RECEIVED = "data_received", "Data Received"
        INSIGHTS_PUBLISHED = "insights_published", "Insights Published"

    title = models.TextField(blank=True)

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
    )

    created_on = models.DateTimeField(auto_now_add=True)

    files: QuerySet[VersionedUploadedFile]
    answers: QuerySet[DSAAnswer]
    access_cases: QuerySet[AccessCase]

    class Meta:
        verbose_name = "DSA40 Research Project"

    def __str__(self) -> str:
        return f"{self.title}"


# The state of an application, also recorded on each CaseEvent (the state the event left
# its application in).
class ApplicationState(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    PENDING = "PENDING", _("Pending")
    REQUIRES_RESPONSE = "REQUIRES_RESPONSE", _("Requires response")
    APPEALED = "APPEALED", _("Appealed")
    ACCEPTED = "ACCEPTED", _("Accepted")
    REJECTED = "REJECTED", _("Rejected")
    MODIFICATION_ACCEPTED = "MODIFICATION_ACCEPTED", _("Modification accepted")
    MODIFICATION_REJECTED = "MODIFICATION_REJECTED", _("Modification rejected")
    WITHDRAWN = "WITHDRAWN", _("Withdrawn")


class CaseEvent(models.Model):
    """One entry in an access case's timeline: something that happened on a given day,
    with the state it left its application in. Either an event of the app (e.g.
    a new application version) or a message exchanged with the platform
    (``communication``)."""

    access_case = models.ForeignKey(
        "AccessCase",
        on_delete=models.CASCADE,
        related_name="events",
    )
    access_application = models.ForeignKey(
        "AccessApplication", on_delete=models.CASCADE, null=True, blank=True
    )

    # The state the event left its application in; the latest event's is the case's
    state = models.CharField(
        max_length=32, choices=ApplicationState, default=ApplicationState.DRAFT
    )

    # The researcher's own note on the event
    note = models.TextField(blank=True)

    # The day the event happened (entered by the researcher)
    event_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    communication: Communication

    class Meta:
        ordering: ClassVar = ["event_date", "created_at"]
        get_latest_by: ClassVar = ["event_date", "created_at"]

    def __str__(self) -> str:
        return f"{self.get_state_display()} ({self.event_date})"

    @property
    def is_message(self) -> bool:
        """Whether the event is a message exchanged with the platform."""
        return hasattr(self, "communication")


# Choices of Communication, at module level so its Meta can use them
class MessageDirection(models.TextChoices):
    RECEIVED = "RECEIVED", _("Received from the platform")
    SENT = "SENT", _("Sent to the platform")


class ReceivedMessageType(models.TextChoices):
    INQUIRY_RESPONSE = "RECEIVED_INQUIRY_RESPONSE", _("Platform provided information")
    SUBMISSION_CONFIRMATION = (
        "RECEIVED_SUBMISSION_CONFIRMATION",
        _("Platform confirmed submission"),
    )
    INFO_REQUEST = "RECEIVED_INFO_REQUEST", _("Platform requested more information")
    REJECTION = "RECEIVED_REJECTION", _("Rejected")
    GRANT = "RECEIVED_GRANT", _("Access granted")
    OTHER = "RECEIVED_OTHER", _("Other message")


class SentMessageType(models.TextChoices):
    SUBMISSION = "SENT_SUBMISSION", _("You submitted your application")
    INFO_RESPONSE = "SENT_INFO_RESPONSE", _("You provided requested information")
    INQUIRY = "SENT_INQUIRY", _("You sent an inquiry")
    WITHDRAWAL = "SENT_WITHDRAWAL", _("Withdrawal")
    OTHER = "SENT_OTHER", _("Other message")


class Communication(models.Model):
    """A message exchanged with the platform, logged by the researcher.
    Its CaseEvent places it in the timeline and holds the application state after it."""

    MessageDirection = MessageDirection
    ReceivedType = ReceivedMessageType
    SentType = SentMessageType

    # The state a message of this type puts the application in; the other types keep it
    STATE_AFTER: ClassVar = {
        ReceivedType.SUBMISSION_CONFIRMATION: ApplicationState.PENDING,
        ReceivedType.INFO_REQUEST: ApplicationState.REQUIRES_RESPONSE,
        ReceivedType.REJECTION: ApplicationState.REJECTED,
        ReceivedType.GRANT: ApplicationState.ACCEPTED,
        SentType.SUBMISSION: ApplicationState.PENDING,
        SentType.INFO_RESPONSE: ApplicationState.PENDING,
        SentType.WITHDRAWAL: ApplicationState.WITHDRAWN,
    }

    event = models.OneToOneField(
        CaseEvent, on_delete=models.CASCADE, related_name="communication"
    )
    message_direction = models.CharField(max_length=8, choices=MessageDirection)
    message_type = models.CharField(
        max_length=32, choices=[*ReceivedType.choices, *SentType.choices]
    )

    # The message as pasted by the researcher
    message = models.TextField(blank=True)
    # The researcher chose not to record the message (no text, no upload)
    message_withheld = models.BooleanField(default=False)
    # TODO: Add nullable file link so researchers can also upload messages

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=Q(
                    message_direction=MessageDirection.RECEIVED,
                    message_type__in=ReceivedMessageType.values,
                )
                | Q(
                    message_direction=MessageDirection.SENT,
                    message_type__in=SentMessageType.values,
                ),
                name="communication_type_matches_direction",
            ),
        ]

    def __str__(self) -> str:
        return self.get_message_type_display()

    @property
    def changes_state(self) -> bool:
        """Whether a message of this type sets the application state (STATE_AFTER)."""
        return self.message_type in self.STATE_AFTER


class AccessCase(models.Model):
    """An access case related to a specific VLOPSE. Contains one or more
    applications; the most recently created one is the current application."""

    class State(models.TextChoices):
        # TODO: Likely deprecated and replaced by/derived from CaseEvent
        DRAFT = "draft", _("Draft")
        OPEN = "open", _("Open")
        SUBMITTED = "submitted", _("Submitted")

    state = models.CharField(
        max_length=16,
        choices=State,
        default=State.DRAFT,
    )
    project = models.ForeignKey(
        ResearchProject,
        on_delete=models.PROTECT,
        related_name="access_cases",
    )
    vlopse = models.ForeignKey(Vlopse, on_delete=models.PROTECT)

    # The last version number given to an application of the case; kept when
    # applications are deleted, so a number is never reused
    last_application_version = models.PositiveIntegerField(default=0, editable=False)

    applications: QuerySet[AccessApplication]
    events: QuerySet[CaseEvent]

    class Meta:
        ordering: ClassVar = ["vlopse__name"]
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=["project", "vlopse"],
                name="unique_vlopse_per_project",
            )
        ]

    def __str__(self) -> str:
        return f"Case for {self.vlopse.name}"

    @property
    def current_application(self) -> AccessApplication | None:
        try:
            return self.applications.latest("created_at")
        except AccessApplication.DoesNotExist:
            return None

    @property
    def current_state(self) -> CaseEvent | None:
        """The latest event: its state is the case's current state."""
        try:
            return self.events.latest()
        except CaseEvent.DoesNotExist:
            return None


class AccessApplication(models.Model):
    """The application to one VLOPSE within a research project."""

    State = ApplicationState

    state = models.CharField(
        max_length=32,
        choices=State,
        default=State.DRAFT,
    )

    access_case = models.ForeignKey(
        AccessCase,
        on_delete=models.CASCADE,
        related_name="applications",
    )
    # The version number within the case: 1 for the first, set on create from
    # AccessCase.last_application_version
    version = models.PositiveIntegerField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    # TODO: May not be needed: could be derived from the case's CaseEvents
    #   (the SENT_SUBMISSION Communication of this application)
    submitted_at = models.DateTimeField(null=True, blank=True)

    answers: QuerySet[VLOPSEAnswer]

    class Meta:
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=["access_case", "version"],
                name="unique_application_version_per_case",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.access_case.vlopse.name} v{self.version}"

    def save(self, *args, **kwargs) -> None:
        """A new application (version) gets the case's next version number and logs
        a draft CaseEvent linked to it."""
        is_new = not self.pk
        with transaction.atomic():
            if is_new:
                # The lock makes applications created at the same time wait their turn
                case = AccessCase.objects.select_for_update().get(
                    pk=self.access_case_id
                )
                case.last_application_version += 1
                case.save(update_fields=["last_application_version"])
                self.access_case.last_application_version = (
                    case.last_application_version
                )
                self.version = case.last_application_version
            super().save(*args, **kwargs)
            if is_new:
                CaseEvent.objects.create(
                    access_case=self.access_case,
                    access_application=self,
                    state=ApplicationState.DRAFT,
                )

    @property
    def project(self) -> ResearchProject:
        return self.access_case.project

    @property
    def vlopse(self) -> Vlopse:
        return self.access_case.vlopse


class Answer(models.Model):
    """Relates a question to it's reply. May have a file or _normal_ reply
    in case of file, value returns `VersionedUploadedFile`."""

    _value = models.TextField()
    files: QuerySet[VersionedUploadedFile]

    question: DSAQuestion | VLOPSEQuestion

    def __str__(self) -> str:
        return f"{self.question.text[:15]}={self.value}"

    def should_have_file_answer(self) -> bool:
        return self.question.input_type == InputType.FILE_UPLOAD

    @property
    def value(self) -> str | VersionedUploadedFile | None:
        if self.should_have_file_answer():
            return self.files.first()
        return self._value


class DSAAnswer(Answer):
    """Answers given to DSAQuestions during Wizard phase.
    _reply related_ functionality is defined in superclass `Answer`"""

    question = models.ForeignKey(
        DSAQuestion,
        on_delete=models.PROTECT,
        db_index=True,
    )

    project = models.ForeignKey(
        ResearchProject,
        on_delete=models.CASCADE,
        related_name="dsa_answers",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "question"],
                name="unique_answer_per_project_question",
            )
        ]


class VLOPSEAnswer(Answer):
    """Answers specific to a VLOPSE application. May stem from Wizardphase
    or be created in VLOPSE specific questionaires later on.
    _reply related_ functionality is defined in superclass `Answer`"""

    question = models.ForeignKey(
        VLOPSEQuestion,
        max_length=16,
        on_delete=models.PROTECT,
        db_index=True,
    )

    application = models.ForeignKey(
        AccessApplication, on_delete=models.CASCADE, related_name="answers"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["application", "question"],
                name="unique_answer_per_application_question",
            )
        ]


class VersionedUploadedFile(models.Model):
    """Provides both access to uploaded files and their version history.
    Currently linked to a specific answer to either `DSAQuestion` or `VLOPSEQuestion`
    """

    # TODO: Autoincrement on save
    # TODO: remove link to answer and use project / case
    # TODO: Create super class UploadedFile.
    dsa_answer = models.ForeignKey(
        DSAAnswer, null=True, blank=True, on_delete=models.CASCADE, related_name="files"
    )
    vlopse_answer = models.ForeignKey(
        VLOPSEAnswer,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="files",
    )
    name = models.CharField(max_length=255, blank=True)
    creator = models.ForeignKey(
        User, on_delete=models.DO_NOTHING, related_name="documents"
    )
    version = models.PositiveIntegerField(editable=False)

    project = models.ForeignKey(
        ResearchProject,
        on_delete=models.CASCADE,
        related_name="files",
    )
    data = models.BinaryField()
    uploaded_at = models.DateTimeField(auto_now_add=True)

    question: DSAQuestion | VLOPSEQuestion

    class Meta:
        ordering: ClassVar = ["-version"]
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=(
                    Q(dsa_answer__isnull=False, vlopse_answer__isnull=True)
                    | Q(dsa_answer__isnull=True, vlopse_answer__isnull=False)
                ),
                name="file_belongs_to_exactly_one_answer",
            ),
            models.UniqueConstraint(
                fields=["dsa_answer", "version"],
                name="unique_file_version_per_dsa_answer",
            ),
            models.UniqueConstraint(
                fields=["vlopse_answer", "version"],
                name="unique_file_version_per_vlopse_answer",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} (v{self.version})"

    @property
    def answer(self) -> DSAAnswer | VLOPSEAnswer:
        if self.dsa_answer is not None:
            return self.dsa_answer
        return self.vlopse_answer

    @property
    def file_type(self) -> str:
        """The file extension in capitals, e.g. "PDF"; "" without an extension."""
        return PurePath(self.name).suffix.lstrip(".").upper()

    def _answer_lookup(self) -> dict[str, int]:
        if self.dsa_answer_id is not None:
            return {"dsa_answer_id": self.dsa_answer_id}
        return {"vlopse_answer_id": self.vlopse_answer_id}

    @property
    def versions(self) -> models.QuerySet[VersionedUploadedFile]:
        return VersionedUploadedFile.objects.filter(**self._answer_lookup())

    @property
    def most_recent(self) -> VersionedUploadedFile:
        return self.versions.first()

    @property
    def previous(self) -> VersionedUploadedFile | None:
        return self.versions.filter(version__lt=self.version).first()

    @property
    def next(self) -> VersionedUploadedFile | None:
        return self.versions.filter(version__gt=self.version).last()
