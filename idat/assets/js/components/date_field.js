/*
 * Alpine state for <c-date-field> (idat/templates/cotton/date_field.html).
 *
 * The visible input is a mask: up to 8 digits, shown as "DD / MM / YYYY" with the
 * separators added while typing and the rest of the mask as a ghost behind the text.
 * Day and month need no leading zero. A digit that can't lead to a
 * real date (e.g., day 32) is refused. A pasted date in another format (2027-03-14) is converted.
 * The hidden input submits ISO "YYYY-MM-DD", which Django's DateField always accepts; an
 * incomplete date is submitted as typed, so Django's "Enter a valid date." applies.
 * The visible input reports the same in the browser (custom validity with the field's
 * data-msg-invalid), so x-live-validation shows it when a touched field is left.
 */
const pad = (n) => String(n).padStart(2, "0");
const toIso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const toDisplay = (d) => `${pad(d.getDate())} / ${pad(d.getMonth() + 1)} / ${d.getFullYear()}`;
const digitsOf = (text) => text.replace(/\D/g, "");
// Most days per month; February 29 until the year is known.
const MAX_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

function makeDate(year, month, day) {
  const d = new Date(year, month - 1, day);
  // Rejects 31 / 02 and similar roll-overs (and years below 100, which Date maps to 19xx).
  return d.getFullYear() === year && d.getMonth() === month - 1 && d.getDate() === day ? d : null;
}

function parse(text) {
  const iso = /^\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*$/.exec(text);
  if (iso) return makeDate(+iso[1], +iso[2], +iso[3]);
  const dmy = /^\s*(\d{1,2})\D+(\d{1,2})\D+(\d{4})\s*$/.exec(text);
  if (dmy) return makeDate(+dmy[3], +dmy[2], +dmy[1]);
  return null;
}

// Whether the digits typed so far (DDMMYYYY) can still become a real date.
function possible(digits) {
  if (digits.length > 8) return false;
  const day = +digits.slice(0, 2);
  const month = +digits.slice(2, 4);
  //day
  if (digits.length >= 1 && +digits[0] > 3) return false;
  if (digits.length >= 2 && (day < 1 || day > 31)) return false;
  // month
  if (digits.length >= 3 && +digits[2] > 1) return false;
  if (digits.length >= 4 && (month < 1 || month > 12 || day > MAX_DAYS[month - 1])) return false;
  // year
  if (digits.length >= 5 && digits[4] === "0") return false;
  if (digits.length === 8) return Boolean(makeDate(+digits.slice(4), month, day));
  return true;
}

// The highest first digit of a day (0–3) and a month (0–1), by where the segment starts in
// DDMMYYYY.
const FIRST_DIGIT_MAX = { 0: 3, 2: 1 };

/*
 * Turns the input's value, as typed so far, into DDMMYYYY digits: drops the separators
 * and pads a day or month typed without its leading zero.
 *
 * `value` is the input's raw value right after a keystroke: the formatted text
 * ("01 / 02 / 2") with the user's last insert or delete applied, wherever the caret was.
 *
 * Returns { digits, caret }: the digits, and how many of them come before the caret (to
 * put it back after reformatting).
 *
 * Day and month need no leading zero. Each is padded to two digits by
 *   - a separator after its single digit: "1." → 01
 *   - a first digit no two-digit day or month starts with: day 4–9, month 2–9: "4" → 04
 * Our own " / " always follows a full segment, so it never pads.
 *
 *   value             caretIndex   digits      caret
 *   "1."              2            "01"        2      separator pads the day
 *   "4"               1            "04"        2      4 can't start a day
 *   "01 / 0"          6            "010"       3      our " / " is skipped
 *   "1.2.2023"        8            "01022023"  8      typed with dots
 *   "1 / 08 / 2027"   1            "01082027"  2      the 5 of "15 / 08 / 2027" deleted
 *   "31 / 04"         7            "3104"      4      not a date, but possible() decides
 */
function normalizeDigits(value, caretIndex = value.length) {
  let digits = "";
  let caret = null;

  // A separator ends the day or month: "1" → "01". The 0 goes in front of the lone digit,
  // so a caret after that digit moves along.
  const padLoneDigit = () => {
    const segmentStart = digits.length - 1;
    if (!(segmentStart in FIRST_DIGIT_MAX)) return;
    digits = digits.slice(0, segmentStart) + "0" + digits.slice(segmentStart);
    if (caret !== null && caret > segmentStart) caret++;
  };

  for (let i = 0; i < value.length; i++) {
    if (i === caretIndex) caret = digits.length;
    const char = value[i];

    if (!/\d/.test(char)) {
      padLoneDigit();
      continue;
    }
    // A first digit no two-digit day or month starts with: "4" → "04".
    const max = FIRST_DIGIT_MAX[digits.length];
    if (max !== undefined && Number(char) > max) digits += "0";
    digits += char;
  }
  return { digits, caret: caret ?? digits.length };
}

// "0508" → "05 / 08"; with `next`, a complete day or month gets the separator of the
// segment that follows ("01" → "01 / "), so the caret shows where typing continues.
function format(digits, next = false) {
  const text = [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4)].filter(Boolean).join(" / ");
  return next && (digits.length === 2 || digits.length === 4) ? `${text} / ` : text;
}

// Index in `text` just after its n-th digit; after all of them, the end (past a trailing
// separator).
function caretAfter(text, n) {
  if (n <= 0) return 0;
  if (n >= digitsOf(text).length) return text.length;
  let seen = 0;
  for (let i = 0; i < text.length; i++) {
    if (/\d/.test(text[i]) && ++seen === n) return i + 1;
  }
  return text.length;
}

export default function dateField(initial = "", mask = "DD / MM / YYYY") {
  return {
    open: false,
    text: "",
    selected: null,
    month: null, // first day of the month shown in the calendar

    init() {
      this.selected = parse(initial);
      this.text = this.selected ? toDisplay(this.selected) : initial;
      this.month = this.firstOfMonth(this.selected || new Date());
      // The server shows a plain-string value as given (value="2026-11-05"); $refs exist
      // only once the children are initialized.
      this.$nextTick(() => this.setText(this.text));
    },

    // The part of the mask not typed yet; none behind text that isn't the mask's (a value
    // the server sent back as typed).
    get ghost() {
      return /^[\d /]*$/.test(this.text) ? mask.slice(this.text.length) : "";
    },

    get submitted() {
      return this.selected ? toIso(this.selected) : this.text.trim();
    },

    get locale() {
      return document.documentElement.lang || undefined;
    },

    get monthLabel() {
      return new Intl.DateTimeFormat(this.locale, { month: "long", year: "numeric" }).format(this.month);
    },

    get weekdays() {
      // 2024-01-01 is a Monday; the week starts on Monday.
      const fmt = new Intl.DateTimeFormat(this.locale, { weekday: "short" });
      return Array.from({ length: 7 }, (_, i) => fmt.format(new Date(2024, 0, 1 + i)).slice(0, 2));
    },

    // Leading nulls pad the first week so day 1 falls on its weekday.
    get days() {
      const y = this.month.getFullYear();
      const m = this.month.getMonth();
      const lead = (this.month.getDay() + 6) % 7;
      const count = new Date(y, m + 1, 0).getDate();
      const fmt = new Intl.DateTimeFormat(this.locale, { dateStyle: "full" });
      const cells = Array.from({ length: lead }, () => null);
      for (let day = 1; day <= count; day++) {
        const date = new Date(y, m, day);
        cells.push({ day, date, label: fmt.format(date) });
      }
      return cells;
    },

    firstOfMonth(d) {
      return new Date(d.getFullYear(), d.getMonth(), 1);
    },

    isSelected(cell) {
      return cell && this.selected && toIso(cell.date) === toIso(this.selected);
    },

    shiftMonth(step) {
      this.month = new Date(this.month.getFullYear(), this.month.getMonth() + step, 1);
    },

    toggle() {
      if (this.open) return this.close();
      this.show(true);
    },

    // focusDay: move focus to the selected day (or day 1), so the calendar is keyboard-usable
    // straight away (button, Alt + ↓). Without it focus stays put: a click in the input opens
    // the calendar and the date can still be typed.
    show(focusDay = false) {
      if (this.open) return;
      this.month = this.firstOfMonth(this.selected || new Date());
      this.open = true;
      if (!focusDay) return;
      // The bound `hidden` updates at $nextTick; the animation frame lets it render first.
      this.$nextTick(() =>
        requestAnimationFrame(() => {
          const cal = this.$refs.calendar;
          (cal.querySelector("[aria-pressed=true]") || cal.querySelector("[data-day]"))?.focus();
        }),
      );
    },

    // input: normalize the digits (see normalizeDigits()), or put the previous text back when
    // the digits can't become a date. Deleting keeps segments in place where it can (the 5
    // of "15 / 08 / 2027" leaves 01 / 08 / 2027) and always works: when what follows no
    // longer fits, it keeps the digits before the caret and clears the rest.
    // A complete day or month shows the next separator right away ("1." → "01 / ", caret
    // after it). Deleting adds none: Backspace on "01 / " removes the separator, while
    // deleting the month of "01 / 0" keeps it.
    typed(event) {
      const el = this.$refs.input;
      const kind = event.inputType ?? "";
      const deleting = kind.startsWith("delete");
      const caretIndex = el.selectionStart ?? el.value.length;
      const pasted = kind.startsWith("insertFrom") || kind === "insertReplacementText";
      const parsed = pasted ? parse(el.value) : null;
      let { digits, caret } = parsed ? { digits: digitsOf(toDisplay(parsed)), caret: 8 } : normalizeDigits(el.value, caretIndex);
      let text = null;

      if (!possible(digits)) {
        if (deleting) {
          digits = digits.slice(0, caret);
          while (digits && !possible(digits)) digits = digits.slice(0, -1);
        } else {
          // Refused: the previous text, the caret back where the insert started.
          const start = Math.max(0, caretIndex - (el.value.length - this.text.length));
          caret = digitsOf(this.text.slice(0, start)).length;
          digits = digitsOf(this.text);
          text = this.text;
        }
      }

      this.setText(text ?? format(digits, !deleting || el.value.endsWith(" / ")), caret);
      this.selected = digits.length === 8 ? makeDate(+digits.slice(4), +digits.slice(2, 4), +digits.slice(0, 2)) : null;
      if (this.selected) this.month = this.firstOfMonth(this.selected);
    },

    // Writes the input itself (no x-model: a refused digit leaves `text` unchanged, so a
    // binding wouldn't redraw it) and keeps the caret after its n-th digit.
    setText(text, caretDigits = 8) {
      const el = this.$refs.input;
      this.text = text;
      el.value = text;
      // an incomplete or impossible date: the server's "invalid" message (x-live-validation)
      const invalid = text.trim() !== "" && !parse(text);
      el.setCustomValidity(invalid ? el.closest("[data-field]")?.dataset.msgInvalid || "Enter a valid date." : "");
      if (document.activeElement === el) {
        const at = caretAfter(text, caretDigits);
        el.setSelectionRange(at, at);
      }
    },

    choose(cell) {
      this.selected = cell.date;
      this.setText(toDisplay(cell.date));
      this.open = false;
      this.$nextTick(() => {
        this.$refs.input.focus();
        this.$refs.input.dispatchEvent(new Event("change", { bubbles: true }));
      });
    },

    close(refocus = false) {
      if (!this.open) return;
      const inCalendar = this.$refs.calendar.contains(document.activeElement);
      this.open = false;
      if (refocus && inCalendar) this.$refs.toggle.focus();
    },
  };
}
