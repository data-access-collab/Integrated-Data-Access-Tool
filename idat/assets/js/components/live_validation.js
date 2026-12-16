/*
 * x-live-validation: errors of a form's fields update without a submit
 * (a submit still validates everything and re-renders).
 *
 * A field is the element marked data-field (<c-field-layout>, or the checkbox, tile radio
 * and yes-no components' own root). Within it:
 *   [data-field-error]    the error row (always rendered, hidden while empty)
 *   [data-field-warning]  the warning row, hidden while an error shows
 *   [data-field-aria]     the controls that carry aria-invalid / aria-describedby
 *                         (forms/_field_aria.html); else the field's form controls
 *   data-msg-required / data-msg-invalid on the root: Django's own messages
 *                         (IdatBoundField.client_messages), so the text matches a submit's
 *
 * Behaviour:
 *   - Editing a field (input / change) clears its error and marks it touched.
 *   - Leaving a touched field (focus moves outside its root) checks it. A field rendered
 *     with a server error counts as touched. Untouched fields are never checked.
 *   - Checks: the browser's constraint validation of the field's controls (required,
 *     type, pattern, custom validity such as the date field's), plus
 *     data-field-check="filled" for components without a control the browser checks
 *     (country select, multi-select): required and no named input has a value.
 *   - "live-validation-reset" (bubbling) clears the errors of the fields inside its
 *     target: show_when dispatches it when a question hides.
 *   - "live-validation-change" (bubbling, from the field's root) tells that a field's
 *     error row was shown or hidden, e.g. for a list item's "n to fix" (itemEntry).
 *
 * Usage:
 *   <form x-data="…" x-live-validation novalidate>…</form>
 */
const touched = new WeakSet();

// The elements matching `selector` that belong to `root` itself, not to a nested field.
function ownElements(root, selector) {
  return [...root.querySelectorAll(selector)].filter((el) => el.closest("[data-field]") === root);
}

function errorRow(root) {
  return ownElements(root, "[data-field-error]")[0];
}

function hasError(root) {
  const row = errorRow(root);
  return Boolean(row && !row.hidden);
}

// The controls that get aria-invalid / aria-describedby.
function ariaTargets(root) {
  const markedTargets = ownElements(root, "[data-field-aria]");
  return markedTargets.length ? markedTargets : ownElements(root, "input:not([type=hidden]), select, textarea");
}

function setDescribedBy(el, add, remove) {
  const ids = new Set((el.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean));
  if (remove) ids.delete(remove);
  if (add) ids.add(add);
  if (ids.size) {
    el.setAttribute("aria-describedby", [...ids].join(" "));
  } else {
    el.removeAttribute("aria-describedby");
  }
}

function changed(root) {
  root.dispatchEvent(new CustomEvent("live-validation-change", { bubbles: true }));
}

function show(root, message) {
  const row = errorRow(root);
  if (!row) return;
  row.querySelector("p").textContent = message;
  const wasHidden = row.hidden;
  row.hidden = false;
  const warning = ownElements(root, "[data-field-warning]")[0];
  if (warning) warning.hidden = true;
  for (const el of ariaTargets(root)) {
    el.setAttribute("aria-invalid", "true");
    // like <c-field-layout>: the error, else the warning
    setDescribedBy(el, row.id, warning?.id);
  }

  if (wasHidden) changed(root);
}

function clear(root) {
  const row = errorRow(root);

  if (!row || row.hidden) return;
  row.hidden = true;

  const warning = ownElements(root, "[data-field-warning]")[0];
  if (warning) warning.hidden = false;

  for (const el of ariaTargets(root)) {
    el.removeAttribute("aria-invalid");
    setDescribedBy(el, warning?.id, row.id);
  }
  changed(root);
}

function filled(root) {
  return ownElements(root, "input[name], select[name], textarea[name]").some((c) =>
    ["checkbox", "radio"].includes(c.type) ? c.checked : c.value.trim() !== "",
  );
}

// The message for the field's first failing check, or "".
function errorMessage(root) {
  const { msgRequired, msgInvalid } = root.dataset;
  for (const control of ownElements(root, "input, select, textarea")) {
    if (!control.willValidate || control.checkValidity()) continue;
    const missing = control.validity.valueMissing;
    return (missing ? msgRequired : msgInvalid) || control.validationMessage;
  }
  if (root.dataset.fieldCheck === "filled" && "fieldRequired" in root.dataset && !filled(root)) {
    return msgRequired || "";
  }
  return "";
}

export default function liveValidation(el, _directive, { cleanup }) {
  const edited = (event) => {
    const root = event.target.closest?.("[data-field]");
    if (!root || !el.contains(root)) return;
    touched.add(root);
    clear(root);
  };

  const left = (event) => {
    const root = event.target.closest?.("[data-field]");
    if (!root || !el.contains(root)) return;
    if (event.relatedTarget && root.contains(event.relatedTarget)) return;
    if (!touched.has(root) && !hasError(root)) return;
    // a hidden question (show_when, another section) isn't asked
    if (!root.checkVisibility()) return;
    const message = errorMessage(root);
    if (message) {
      show(root, message);
    } else {
      clear(root);
    }
  };

  const reset = (event) => {
    const roots = event.target.matches("[data-field]") ? [event.target] : [];
    for (const root of [...roots, ...event.target.querySelectorAll("[data-field]")]) {
      touched.delete(root);
      clear(root);
    }
  };

  el.addEventListener("input", edited);
  el.addEventListener("change", edited);
  el.addEventListener("focusout", left);
  el.addEventListener("live-validation-reset", reset);
  cleanup(() => {
    el.removeEventListener("input", edited);
    el.removeEventListener("change", edited);
    el.removeEventListener("focusout", left);
    el.removeEventListener("live-validation-reset", reset);
  });
}
