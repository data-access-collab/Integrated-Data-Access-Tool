/*
 * Alpine state for a copy button (e.g. <c-wizard.generated-field copyable>): copies a
 * text to the clipboard and reports the result for a short while.
 *
 * `status`: "" (idle), "copied" or "failed". The clipboard can refuse (no permission,
 * page not served over https), so failure is shown instead of doing nothing.
 *
 * Usage:
 *   <div x-data="copyText">
 *     <button x-on:click="copy($refs.value.innerText)">Copy</button>
 *     <span aria-live="polite"><span x-show="status === 'copied'">Copied</span></span>
 *     <p x-ref="value">…</p>
 *   </div>
 */
const RESET_AFTER_MS = 2000;

export default function copyText() {
  return {
    status: "",
    timer: null,

    async copy(text) {
      try {
        await navigator.clipboard.writeText(text.trim());
        this.show("copied");
      } catch {
        this.show("failed");
      }
    },

    show(status) {
      this.status = status;
      clearTimeout(this.timer);
      this.timer = setTimeout(() => (this.status = ""), RESET_AFTER_MS);
    },
  };
}
