/*
 * Alpine state for the "Log message" dialog of the access case
 * (idat/dsa40_applications/templates/dsa40_applications/access_case/partials/_log_event_dialog.html).
 *
 * Two pages (`step`) in one form: 1 the questions (direction, then the type of the chosen
 * direction), 2 the other fields. "Next" needs both answers (`details`). Switching pages
 * moves the focus to the page's first visible field (its checked tile on page 1).
 *
 * Each open starts fresh (onOpen, called by <c-dialog> on "open-dialog"): the fields go
 * back to their initial values, then the preset, if any, answers the questions, e.g.
 *   $dispatch('open-dialog', { id: 'log-platform-reply',
 *     preset: { message_direction: 'SENT', sent_type: 'SENT_INFO_RESPONSE' } })
 *
 * `noMessage`: neither a message is pasted nor a file chosen (checkMessage, run on
 * input and change of the two); it shows the checkbox to not record the message.
 *
 * After a failed save the view renders the page again and the dialog opens on load, on
 * the page with the errors: page 1 if a question is marked invalid, else page 2. A
 * closed <dialog> isn't displayed, so nothing shows before this has run.
 *
 * Version (`application`): the message is logged for one application version. Empty
 * means the default for the type, which the server picks on save
 * (service.default_application); `version` shows which one that is. It stays empty
 * until the researcher changes it, or holds the version submitted before a failed save.
 * `unexpected`: the chosen type isn't expected in the chosen
 * version's state (states.expected_messages); the dialog warns but doesn't block.
 *
 * Arguments: the submitted answers, the date field's label per direction
 * ({ RECEIVED, SENT }) and the id of the json_script with the versions
 * (CommunicationForm.dialog_versions).
 */
const TYPE_FIELDS = { RECEIVED: "received_type", SENT: "sent_type" };

export default function logMessageDialog({
  message_direction = "",
  received_type = "",
  sent_type = "",
  application = "",
  dateLabels = {},
  versionsId = "",
} = {}) {
  const log = JSON.parse(document.getElementById(versionsId)?.textContent ?? "null") ?? {
    versions: {},
    defaults: {},
  };

  return {
    message_direction,
    received_type,
    sent_type,
    application,
    changingVersion: false,
    step: 1,
    noMessage: true,

    // Runs before the children: $refs aren't there yet, the markup is.
    init() {
      this.checkMessage();
      const page1 = this.$root.querySelector('[x-ref="step1"]');
      const page1Invalid = page1.querySelector('[aria-invalid="true"]');
      const anyInvalid = this.$root.querySelector('[aria-invalid="true"]');
      this.step = anyInvalid && !page1Invalid ? 2 : 1;
    },

    // Both questions answered: the direction and the type question of that direction.
    get details() {
      const typeField = TYPE_FIELDS[this.message_direction];
      return Boolean(typeField && this[typeField]);
    },

    get messageType() {
      return this[TYPE_FIELDS[this.message_direction]] ?? "";
    },

    // The version the message is logged for: the one picked, else the default for the
    // type. { label, state, expected }
    get version() {
      return log.versions[this.application || this.defaultApplication];
    },

    get defaultApplication() {
      return log.defaults[this.messageType] ?? log.defaults[""] ?? "";
    },

    // "Change" opens the select on the version shown instead of the empty choice.
    changeVersion() {
      this.application ||= this.defaultApplication;
      this.changingVersion = true;
    },

    get unexpected() {
      return Boolean(this.version && this.messageType && !this.version.expected.includes(this.messageType));
    },

    get dateLabel() {
      return dateLabels[this.message_direction] ?? dateLabels.RECEIVED;
    },

    checkMessage() {
      const message = this.$root.querySelector('[name="message"]');
      const upload = this.$root.querySelector('[name="upload"]');
      this.noMessage = !message.value.trim() && !upload.files.length;
    },

    goTo(step) {
      this.step = step;
      this.$nextTick(() =>
        [...this.$refs[`step${step}`].querySelectorAll("input, select, textarea")]
          .find((el) => el.offsetParent && (el.type !== "radio" || el.checked))
          ?.focus(),
      );
    },

    onOpen({ preset = {} } = {}) {
      this.$root.querySelector("form").reset();
      this.checkMessage();
      Object.assign(this, { message_direction: "", received_type: "", sent_type: "" }, preset);
      this.application = "";
      this.changingVersion = false;
      this.goTo(this.details ? 2 : 1);
    },
  };
}
