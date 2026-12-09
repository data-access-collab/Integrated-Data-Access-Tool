"""A submitted DSA40 Research Project: what the wizard's draft becomes once a
logged-in user submits it."""

from __future__ import annotations

import hashlib
from pathlib import PurePath
from typing import TYPE_CHECKING, ClassVar

from django.conf import settings
from django.db import models, transaction
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from idat.dsa40_applications.states import (
    INDEPENDENT_CASE_STATES,
    ApplicationState,
    CaseState,
    MessageDirection,
    ReceivedMessageType,
    SentMessageType,
    case_state,
    changes_state,
)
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

    @property
    def answers(self) -> QuerySet[DSAAnswer]:
        return DSAAnswer.objects.filter(project=self)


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


class Communication(models.Model):
    """A message exchanged with the platform, logged by the researcher.
    Its CaseEvent places it in the timeline and holds the application state after it."""

    MessageDirection = MessageDirection
    ReceivedType = ReceivedMessageType
    SentType = SentMessageType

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
        """Whether a message of this type sets the application state
        (states.MESSAGE_TRANSITIONS)."""
        return changes_state(self.message_type)

    def answers_for(self, platform: AccessApplication) -> dict[str, object]:
        answers = {}
        overrides = {}
        for answer in self.answers:
            answers[answer.question.key] = answer
        return answers | overrides


class AccessCase(models.Model):
    """An access case related to a specific VLOPSE and ResearchProject.
    Ties AccessApplications, CaseEvents, and case-specific settings together.
    """

    State = CaseState

    # One of the INDEPENDENT_CASE_STATES set on the case (e.g. abandoned); empty means
    # the state follows the active application (see case_state)
    state = models.CharField(
        max_length=32,
        choices=[(state.value, state.label) for state in INDEPENDENT_CASE_STATES],
        blank=True,
        default="",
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
    def latest_application(self) -> AccessApplication | None:
        """The newest version, also while it is a draft."""
        return self.applications.order_by("-version").first()

    @property
    def active_application(self) -> AccessApplication | None:
        """The newest one out of draft. The case state follows it."""
        versions = self.applications.order_by("-version")
        return (
            versions.exclude(state=ApplicationState.DRAFT).first() or versions.first()
        )

    @property
    def current_state(self) -> CaseEvent | None:
        """The latest event (the timeline's last entry)."""
        try:
            return self.events.latest()
        except CaseEvent.DoesNotExist:
            return None

    @property
    def case_state(self) -> CaseState:
        """The case's state: the independent one set on it, else the state of
        its active application."""
        application = self.active_application
        return case_state(application.state if application else None, self.state)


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
    def is_superseded(self) -> bool:
        """True if a newer version is out of draft state."""
        return (
            self.access_case.applications.filter(version__gt=self.version)
            .exclude(state=ApplicationState.DRAFT)
            .exists()
        )

    @property
    def project(self) -> ResearchProject:
        return self.access_case.project

    @property
    def vlopse(self) -> Vlopse:
        return self.access_case.vlopse

    @property
    def owner(self) -> User:
        return self.access_case.owner


class Answer(models.Model):
    """Relates a question to it's reply. May have a file or _normal_ reply
    in case of file, value returns `VersionedUploadedFile`."""

    _value = models.TextField()
    file = models.ForeignKey(
        "VersionedUploadedFile", on_delete=models.PROTECT, blank=True, null=True
    )

    question: DSAQuestion | VLOPSEQuestion

    def __str__(self) -> str:
        return f"{self.question.text[:15]}={self.value}"

    def should_have_file_answer(self) -> bool:
        return self.question.input_type == InputType.FILE_UPLOAD

    @property
    def value(self) -> str | VersionedUploadedFile | None:
        if self.should_have_file_answer():
            return self.file
        return self._value

    @property
    def is_outdated(self) -> bool:
        """True if a newer version of the pinned file exists."""
        return self.file is not None and not self.file.is_latest

    def pin_latest_file(self) -> None:
        """Opt in to the newest version of the file this answer points at."""
        if self.file is not None:
            self.file = self.file.latest
            self.save(update_fields=["file"])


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
    They are scoped by project and versioned by (project, name). Answers may
    refer to a specific version in their file attribute.
    """

    name = models.CharField(max_length=255, blank=True)
    data = models.BinaryField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    creator = models.ForeignKey(
        User, on_delete=models.DO_NOTHING, related_name="documents"
    )

    project = models.ForeignKey(
        ResearchProject,
        on_delete=models.CASCADE,
        related_name="files",
    )
    # Humans would start counting from 1 I assume
    version = models.PositiveIntegerField(default=1, editable=False)

    class Meta:
        verbose_name = _("Versioned uploaded file")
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

    def save(self, *args, **kwargs) -> None:
        """A new file with the same name in the project gets appended"""
        is_new = not self.pk
        if self._state.adding and self.project_id is not None:
            with transaction.atomic():
                if is_new:
                    ResearchProject.objects.select_for_update().get(pk=self.project_id)
                    self.version = (
                        self.versions.aggregate(Max("version"))["version__max"] or 0
                    ) + 1
        super().save(*args, **kwargs)

    @property
    def metadata(self) -> dict:
        return {
            "name": self.name,
            "size": self.size,
            "type": self.file_type,
            "sha256": self.sha256,
        }

    # TODO: Create super class UploadedFile.
    question: DSAQuestion | VLOPSEQuestion

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def file_type(self) -> str:
        """The file extension in capitals, e.g. "PDF"; "" without an extension."""
        return PurePath(self.name).suffix.lstrip(".").upper()

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    @property
    def versions(self) -> models.QuerySet[VersionedUploadedFile]:
        return VersionedUploadedFile.objects.filter(
            project_id=self.project_id, name=self.name
        )

    @property
    def is_latest(self) -> bool:
        return self.pk == self.latest.pk

    @property
    def latest(self) -> VersionedUploadedFile:
        return self.versions.first()

    @property
    def previous(self) -> VersionedUploadedFile | None:
        return self.versions.filter(version__lt=self.version).first()

    @property
    def next(self) -> VersionedUploadedFile | None:
        return self.versions.filter(version__gt=self.version).last()
