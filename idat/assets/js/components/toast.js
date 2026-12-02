/*
 * Alpine state for <c-toast> (idat/templates/cotton/toast.html) and toasts shown from JS.
 *
 * - toast(timed): a timed toast removes itself after HIDE_AFTER ms; hovering or
 *   focusing it pauses the timer. dismiss() removes it at once.
 * - showToast(message, tone = "success"): adds a toast to the toast region (#toasts,
 *   partials/_toasts.html) from its <template data-toast-template="tone">; tone is
 *   success · info · warning · danger. In Alpine it is the $toast magic (main.js):
 *     <button x-on:click="$toast('Link copied.')">…</button>
 *     $toast('Could not load the list.', 'danger')
 *   Pages without the region (not on layouts/app.html) show nothing; a console
 *   warning says so.
 * - Failed htmx requests (server error or no connection): the requesting element, or
 *   its closest [data-error-message] ancestor, shows that message as a danger toast.
 *   With data-revert-on-error, a checkbox that triggered the request is switched
 *   back, so the screen keeps showing the saved state.
 */
const HIDE_AFTER = 5000;

export default function toast(timed = false) {
  return {
    timer: null,
    init() {
      this.resume();
    },
    pause() {
      clearTimeout(this.timer);
    },
    resume() {
      if (timed) this.timer = setTimeout(() => this.dismiss(), HIDE_AFTER);
    },
    dismiss() {
      clearTimeout(this.timer);
      this.$root.remove();
    },
  };
}

export function showToast(message, tone = "success") {
  if (!message) {
    console.warn("$toast() needs a message.");
    return;
  }
  const region = document.getElementById("toasts");
  const template = region?.querySelector(`template[data-toast-template="${tone}"]`);
  if (!template) {
    console.warn(region ? `Unknown toast tone "${tone}".` : "No toast region (#toasts) on this page.", message);
    return;
  }
  const toastElement = template.content.firstElementChild.cloneNode(true);
  toastElement.querySelector("[data-toast-message]").textContent = message;
  region.append(toastElement);
}

function onHtmxError(event) {
  const source = event.detail.elt?.closest("[data-error-message]");
  if (!source) return;
  showToast(source.dataset.errorMessage, "danger");
  const trigger = event.detail.requestConfig?.triggeringEvent?.target;
  if (source.hasAttribute("data-revert-on-error") && trigger?.type === "checkbox") {
    trigger.checked = !trigger.checked;
  }
}

document.addEventListener("htmx:responseError", onHtmxError);
document.addEventListener("htmx:sendError", onHtmxError);
