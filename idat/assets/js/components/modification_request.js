/*
 * Alpine state for <c-dialog.request-modification>
 * (idat/templates/cotton/dialog/request_modification.html).
 *
 * IDAT sends nothing itself. Step "compose": the researcher picks the types, describes the
 * change and checks the recipient; openMail() opens the system mail handler (mailto:) and
 * moves to step "sent", where "Mark as sent" submits the form. Closing the dialog goes back
 * to "compose".
 * Config: step (first step), subject ("Modification request · <case ID>"), signature
 * ("Case ID: …", appended to the body) and the field names types, description, recipient.
 * The description goes into the e-mail unchanged.
 */
export default function modificationRequest(config) {
  return {
    step: config.step || "compose",
    ready: false,
    mail: { to: "", subject: "", request: "", body: "" },

    init() {
      this.check();
      if (this.step === "sent") this.buildMail();
      this.$root.addEventListener("close", () => {
        this.step = "compose";
      });
    },

    field(name) {
      return this.$root.querySelector(`[name="${name}"]`);
    },

    // labels of the checked types, in option order
    types() {
      return [...this.$root.querySelectorAll(`input[name="${config.types}"]:checked`)].map((input) =>
        input.closest("label").lastElementChild.textContent.trim(),
      );
    },

    check() {
      const description = this.field(config.description);
      const recipient = this.field(config.recipient);
      this.ready =
        this.types().length > 0 &&
        Boolean(description && description.value.trim()) &&
        Boolean(recipient && recipient.value.trim() && recipient.checkValidity());
    },

    buildMail() {
      const request = this.field(config.description)?.value.trim() || "";
      this.mail = {
        to: this.field(config.recipient)?.value.trim() || "",
        subject: [config.subject, this.types().join(", ")].filter(Boolean).join(" · "),
        request,
        body: [request, config.signature].filter(Boolean).join("\n\n"),
      };
    },

    openMail() {
      this.check();
      if (!this.ready) return;
      this.buildMail();
      const { to, subject, body } = this.mail;
      window.location.href = `mailto:${to}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
      this.step = "sent";
    },
  };
}
