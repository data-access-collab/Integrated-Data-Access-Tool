/*
 * Alpine state for <c-forms.item-block> and its items (<c-forms.item>),
 * idat/templates/cotton/forms/.
 *
 * itemBlock: which item is open (one at a time), adding (a copy of the blank entry
 * in <template x-ref="blank">, "__prefix__" replaced by a new number) and removing
 * items, the limit hint, show_when within an item (shown / require, as in the
 * wizard's questions form, with the block's own `tick`), and whether the list's
 * "entries to fix" message still shows (entriesToFix).
 *
 * itemEntry: the state of one item (<c-forms.item>): its name from its name_from
 * answers, how many required answers it has ("n of m answered"), and how many of its
 * fields show an error ("n to fix": the error rows that x-live-validation shows and
 * clears). The header row shows them; the error count also colours the item's border.
 */
const BLANK = "__prefix__";
const YES_NO = { true: "Yes", false: "No" };

export default function itemBlock({ open = "", max = null, under = "", at = "" } = {}) {
  return {
    open,
    max,
    ids: [],
    tick: 0,
    entriesToFix: true,

    init() {
      this.ids = this.items().map((el) => el.dataset.entry);
      this.recountEntriesToFix();
    },

    items() {
      return [...this.$refs.items.children].filter((el) => "entry" in el.dataset);
    },

    get count() {
      return this.ids.length;
    },

    get full() {
      return this.max !== null && this.count >= this.max;
    },

    get hint() {
      return (this.full ? at : under).replace("{count}", this.count);
    },

    position(id) {
      return this.ids.indexOf(id) + 1;
    },

    toggle(id) {
      this.open = this.open === id ? "" : id;
    },

    add() {
      if (this.full) return;
      const id = String(Math.max(-1, ...this.ids.map(Number)) + 1);
      const html = this.$refs.blank.innerHTML.replaceAll(BLANK, id);
      this.$refs.items.insertAdjacentHTML("beforeend", html);
      this.ids.push(id);
      this.open = id;
      this.$nextTick(() => {
        const item = this.$refs.items.lastElementChild;
        item.querySelector("input:not([type=hidden]), select, textarea")?.focus();
        this.$dispatch("wizard-save");
      });
    },

    remove(id) {
      const item = this.items().find((el) => el.dataset.entry === id);
      if (!item) return;
      if (this.count <= 1) {
        // the block always shows one item: empty it instead
        item.querySelectorAll("input:not([type=hidden]), select, textarea").forEach((c) => {
          if (c.type === "checkbox" || c.type === "radio") c.checked = false;
          else c.value = "";
        });
        // its fields start over: no errors, untouched (x-live-validation)
        item.dispatchEvent(new CustomEvent("live-validation-reset", { bubbles: true }));
        item.dispatchEvent(new Event("change", { bubbles: true }));
        return;
      }
      item.remove();
      this.ids = this.ids.filter((other) => other !== id);
      this.recountEntriesToFix();
      if (this.open === id) this.open = "";
      this.$dispatch("wizard-save");
    },

    /* once no item's field shows an error, the "entries to fix" message goes, and it
       stays gone until the next submit (its text and count are the server's) */
    recountEntriesToFix() {
      if (!this.$refs.items.querySelector("[data-field-error]:not([hidden])")) this.entriesToFix = false;
    },

    /* the browser found an invalid answer (Next): open its item */
    reveal(control) {
      const item = control.closest("[data-entry]");
      if (item) this.open = item.dataset.entry;
    },

    shown(el) {
      const rule = JSON.parse(el.dataset.showWhen);
      const holds = ({ question, values }) => {
        const controls = [...el.closest("form, [data-item-block]").querySelectorAll("[name]")].filter(
          (c) => c.name === question,
        );
        if (!controls.length) return true;
        const outer = controls[0].closest("[data-show-when]");
        if (outer && outer !== el && !this.shown(outer)) return false;
        return controls.some(
          (c) => (!["checkbox", "radio"].includes(c.type) || c.checked) && values.includes(YES_NO[c.value] ?? c.value),
        );
      };
      return rule.match === "any" ? rule.conditions.some(holds) : rule.conditions.every(holds);
    },

    require(el, on) {
      // a hidden question drops its errors (x-live-validation)
      if (!on) el.dispatchEvent(new CustomEvent("live-validation-reset", { bubbles: true }));
      el.querySelectorAll("select, textarea, input:not([type=checkbox]):not([type=hidden]):not([type=file])").forEach(
        (c) => {
          c.required = on && el.hasAttribute("data-required");
        },
      );
    },
  };
}

export function itemEntry({ id, prefix, placeholder = "", progress = "", fix = "" }) {
  return {
    id,
    errors: 0,
    placeholder,
    name: "",
    done: 0,
    total: 0,

    init() {
      // the server renders the error rows: counted now, so the first paint has them
      this.errors = this.fieldsWithErrors();
      this.$nextTick(() => this.recount());
    },

    get progressText() {
      return progress.replace("{done}", this.done).replace("{total}", this.total);
    },

    get errorText() {
      return fix.replace("{errors}", this.errors);
    },

    controls(key) {
      return [...this.$el.querySelectorAll("[name]")].filter((c) => c.name === `${prefix}-${key}`);
    },

    answered(controls) {
      return controls.some((c) => (["checkbox", "radio"].includes(c.type) ? c.checked : c.value.trim() !== ""));
    },

    /* after the change: x-effect updates `required` of follow-ups first */
    recount() {
      setTimeout(() => {
        const names = (this.$el.dataset.nameFrom || "").split(" ").filter(Boolean);
        this.name = names
          .map((key) => this.controls(key).find((c) => c.value.trim())?.value.trim())
          .filter(Boolean)
          .join(" ");
        const groups = {};
        this.$el.querySelectorAll("[name]").forEach((c) => {
          if (c.name.startsWith(`${prefix}-`)) (groups[c.name] ??= []).push(c);
        });
        const required = Object.values(groups).filter((controls) => controls.some((c) => c.required));
        this.total = required.length;
        this.done = required.filter((controls) => this.answered(controls)).length;
        this.errors = this.fieldsWithErrors();
      });
    },

    // the item's own fields (not a nested item's) whose error row is shown
    fieldsWithErrors() {
      const fields = [...this.$el.querySelectorAll("[data-field-error]:not([hidden])")]
        .filter((row) => row.closest("[data-entry]") === this.$el)
        .map((row) => row.closest("[data-field]"));
      return new Set(fields).size;
    },
  };
}
