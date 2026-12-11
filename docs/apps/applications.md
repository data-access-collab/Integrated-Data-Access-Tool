# Applications

`idat.dsa40_applications` holds what a researcher's draft becomes once submitted: a
**research project** with one **access case** per VLOPSE, each with its application
versions, documents and a timeline of what happened with the platform.

## Models

| Model                   | Is                                                                              |
|-------------------------|---------------------------------------------------------------------------------|
| `ResearchProject`       | The project, owned by one user                                                  |
| `AccessCase`            | The project's application to one VLOPSE (unique per project and VLOPSE)         |
| `AccessApplication`     | One version of a case's application (see Versions)                              |
| `CaseEvent`             | One timeline entry: what happened, and the state it left its application in     |
| `Communication`         | A message exchanged with the platform, attached to its `CaseEvent` (one-to-one) |
| `DSAAnswer`             | An answer to a DSA question, per project                                        |
| `VLOPSEAnswer`          | An answer to a VLOPSE question, per application version                         |
| `VersionedUploadedFile` | A stored file version, uploaded to an answer                                    |

Details: [code reference](../reference/code/applications.md).

## States

`states.py` describes the case's lifecycle as a state machine: the states (the nodes),
the message types and case actions that move between them (the edges), and how a case's
state follows from its application's.

### Application state

`ApplicationState` is the state of one application version, and is also recorded on
every `CaseEvent` (the state the event left its application in).

| State                                            | Reached by                                                                                |
|--------------------------------------------------|-------------------------------------------------------------------------------------------|
| `DRAFT`                                          | A new version                                                                             |
| `PENDING`                                        | The researcher's submission, the platform's confirmation, or an answer to an info request |
| `REQUIRES_RESPONSE`                              | The platform asks for more information                                                    |
| `ACCEPTED`                                       | Access granted, also on appeal                                                            |
| `REJECTED`                                       | Access refused, also on appeal                                                            |
| `APPEALED`                                       | The researcher appealed a rejection                                                       |
| `MODIFICATION_REQUESTED`                         | The researcher asked to change the access granted                                         |
| `MODIFICATION_ACCEPTED`, `MODIFICATION_REJECTED` | The platform's answer to that                                                             |
| `WITHDRAWN`                                      | The researcher withdrew the application (the end)                                         |

### Case state

`CaseState` is the state of an access case, `AccessCase.case_state`. It follows the
active application's state (see Versions) (`states.case_state()`), unless the case has an
**independent state** of its own:

| Case state               | From                                                 |
|--------------------------|------------------------------------------------------|
| `DRAFT`                  | `DRAFT`, or no application yet                       |
| `OPEN`                   | `PENDING`, `REQUIRES_RESPONSE`                       |
| `APPEAL_PENDING`         | `APPEALED`                                           |
| `DECIDED`                | `ACCEPTED`, `REJECTED`, `MODIFICATION_*`             |
| `ABANDONED`              | `WITHDRAWN`                                          |
| `SUBMITTED_TO_REGULATOR` | independent                                          |
| `DATA_RECEIVED`          | independent                                          |

The independent states are stored in `AccessCase.state` (empty by default) and, when
set, win over the derived state. They are set by **case actions**, which the researcher
records about the case itself rather than based on an exchange with the platform
(`CASE_ACTION_TRANSITIONS`):

| Case action         | Expected when the case is                          | Sets                     |
|---------------------|----------------------------------------------------|--------------------------|
| Data received       | `DECIDED`                                          | `DATA_RECEIVED`          |
| Complaint submitted | `DECIDED`, `APPEAL_PENDING`, `DATA_RECEIVED`       | `SUBMITTED_TO_REGULATOR` |

Nothing logs case actions yet.

### Versions

Each `AccessApplication` gets a `version` number when it is created: the case's
`last_application_version` plus one. The counter lives on the case, so numbers
are never reused, even after a version is deleted. A version is unique per case.

A new version always starts as `DRAFT`; submitting it makes it `PENDING`. Two versions
matter:

- **Latest** (`AccessCase.latest_application`): the newest, also while it is a draft.
- **Active** (`AccessCase.active_application`): the newest out of draft, else the newest.

A version is **superseded** once a newer version is out of draft
(`AccessApplication.is_superseded`, derived, not stored).

## Timeline

Everything that happens in a case is a `CaseEvent`. There are two kinds:

- **App events:** a new application version, logged as a `DRAFT` event.
- **Messages:** a `CaseEvent` with a `Communication`: its direction (received from / sent
  to the platform), its type, the text (`message`), whether the researcher chose not to
  record it (`message_withheld`), and a `note` on the event.

### Message types and state

Every message belongs to one application version. `MESSAGE_TRANSITIONS` in
`states.py` gives each type the states it is expected from and the state it leads to:

| Direction | Type                                  | Expected from                                                | Leads to                 |
|-----------|---------------------------------------|--------------------------------------------------------------|--------------------------|
| Sent      | You submitted your application        | `DRAFT`                                                      | `PENDING`                |
| Received  | Platform confirmed submission         | `PENDING`                                                    | `PENDING`                |
| Received  | Platform requested more information   | `PENDING`                                                    | `REQUIRES_RESPONSE`      |
| Sent      | You provided requested information    | `REQUIRES_RESPONSE`                                          | `PENDING`                |
| Received  | Access granted                        | `PENDING`, `REQUIRES_RESPONSE`, `APPEALED`                   | `ACCEPTED`               |
| Received  | Rejected                              | `PENDING`, `REQUIRES_RESPONSE`, `APPEALED`                   | `REJECTED`               |
| Sent      | You appealed the decision             | `REJECTED`                                                   | `APPEALED`               |
| Sent      | You requested modifications           | `ACCEPTED`, `MODIFICATION_ACCEPTED`, `MODIFICATION_REJECTED` | `MODIFICATION_REQUESTED` |
| Received  | Modification granted                  | `MODIFICATION_REQUESTED`                                     | `MODIFICATION_ACCEPTED`  |
| Received  | Modification rejected                 | `MODIFICATION_REQUESTED`                                     | `MODIFICATION_REJECTED`  |
| Sent      | Withdrawal                            | any submitted state                                          | `WITHDRAWN`              |
| Both      | Inquiry, information provided         | `DRAFT` or any submitted state                               | unchanged                |
| Both      | Other                                 | any submitted state                                          | unchanged                |

The machine is **lenient**: A message outside its expected states is logged all the
same and leads to its state (`next_state`); `is_expected` and `expected_messages` tell
whether it was expected, and the log dialog warns (without blocking) when it isn't.

### Logging a message

#### Frontend

On the case page, "Log message" opens the log dialog
(`access_case/partials/_log_event_dialog.html`), backed by `CommunicationForm`
(`forms.py`) and the Alpine component `logMessageDialog`
(`assets/js/components/log_message_dialog.js`):

1. **Page 1:** received or sent, then the type of that direction, as tiles
   (`<c-tile-radio-group>`).
2. **Page 2:** date, the version (only with several), the message (pasted) or the
   e-mail (upload, not stored yet), and a note.

#### Backend

- `service.log_communication()` is the only place that logs a message.
- The log dialog POSTs to `CaseLogMessage`, which returns to the Timeline (also
  after an error, with the dialog open).

### Display

`templatetags/case_ui.py` (`{% load case_ui %}`) maps events and states to what the
pages show:

| Filter              | Returns                                                                                                                              |
|---------------------|--------------------------------------------------------------------------------------------------------------------------------------|
| `event_title`       | "Application v2 generated", "Submitted application v1 to TikTok", else the message type or state                                     |
| `event_icon`        | A message: the icon of its **type** (e.g. a green check for a submission); an app event: its state's                                 |
| `state_icon`        | Icon, tone and label of a state (header badge)                                                                                       |
| `application_tone`  | `<c-badge>` tone of an application state                                                                                             |
| `case_tone`         | `<c-badge>` tone of a case's state; a decided case is green while access stands (also after a rejected modification), red if refused |
| `chip_status`       | `<c-platform-status-chip>` status of a case: its active application's state                                                          |

## Sharing settings

Each case has three flags, all off by default:

- `allow_in_stats`: the case counts towards anonymised community statistics.
- `allow_citation`: the collaboratory may cite the case, anonymised, in reports and
  policy papers.
- `allow_research`: the answers and the platform's correspondence may be used in
  DSA40 research.

Switching a flag off stops future use; it does not withdraw reports that are already
published.

The researcher sets the flags on the Sharing tab. "Apply these settings to all …"
copies the saved flags to the other cases in the project.

### Change history

Every change to the flags is recorded in the audit log. In the admin, the access case
list has an *Audit log* column; its *View* link lists the case's changes, newest
first, with who changed which flag and when. *Only sharing settings* narrows the list
to the entries that changed a flag, and *Download CSV* exports the entries shown, one
row per changed field. Copying the settings to the project's other cases adds an entry
to each of them. See [Audit log](core.md#audit-log).

## Routes

Every view is limited to the project's owner
(`ProjectOwnerRequiredMixin`, superusers see everything, others get 404):

| URL                       | Name                 | View               | Shows                                                                                            |
|---------------------------|----------------------|--------------------|--------------------------------------------------------------------------------------------------|
| `project/<pk>`            | `project_overview`   | `ProjectOverview`  | The project with a card per access case; shared answers, documents and reminders are scaffolding |
| `case/<pk>`               | `case_overview`      | `CaseTimeline`     | One case, Timeline tab                                                                           |
| `case/<pk>/documents`     | `case_documents`     | `CaseDocuments`    | Documents tab                                                                                    |
| `case/<pk>/sharing`       | `case_sharing`       | `CaseSharing`      | Sharing tab; POST saves the sharing settings                                                     |
| `case/<pk>/sharing/apply` | `case_sharing_apply` | `CaseSharingApply` | POST only: copies the settings to the project's other cases                                      |
| `case/<pk>/reminders`     | `case_reminders`     | `CaseReminders`    | Reminders tab                                                                                    |
| `case/<pk>/messages/log`  | `case_log_message`   | `CaseLogMessage`   | POST only: logs a message from the log dialog                                                    |
| `document/<pk>/download`  | `document_download`  | `DocumentDownload` | One file version, as an attachment                                                               |

The case page has four tabs. Each is its own URL, view and template
(`access_case/<tab>.html`, extending `access_case/base.html`) and loads only its own
data; `CaseTabMixin` adds what the header, the tab bar and the log dialog need:

| Tab                | Shows                                                                                                                                      |
|--------------------|--------------------------------------------------------------------------------------------------------------------------------------------|
| Timeline (default) | The events, oldest first, and the expected decision; the project context card                                                              |
| Documents          | The newest version of each uploaded file and of the application; with several versions, a dialog lists them all, each downloadable (files) |
| Sharing            | The sharing settings (see Sharing settings), the staff review request (scaffolding) and a tip                                              |
| Reminders          | Scaffolding                                                                                                                                |
