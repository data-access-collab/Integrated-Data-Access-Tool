/*
 * Alpine state for <c-side-region> (idat/templates/cotton/side_region.html): whether a
 * side panel (the wizard steps on the left, the help on the right) is open, and what
 * open means at the current width.
 *
 * - Wide (Tailwind lg, 1024px and up): the panel sits in the flow.
 * - From `openFrom` (default: as wide as that) it starts open unless the viewer minimised
 *   it before there (remembered in localStorage under `storageKey`).
 *   Between the two widths it starts minimised and the choice isn't
 *   remembered.
 * - Narrower: the panel starts closed and, when open, overlays the main area. Opening
 *   moves focus into it; closing while focus is inside returns it to the rail.
 *
 * Use it as x-data="sideRegion('idat.someOpen')", or spread it into a component that adds
 * state of its own (helpRegion).
 */
const WIDE = "(min-width: 64rem)";

function readStored(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStored(key, open) {
  try {
    localStorage.setItem(key, String(open));
  } catch {
    // blocked storage: the choice just isn't remembered
  }
}

export default function sideRegion(storageKey, openFrom = WIDE) {
  return {
    open: false,

    isWide() {
      return window.matchMedia(WIDE).matches;
    },

    startsOpen() {
      return window.matchMedia(openFrom).matches;
    },

    init() {
      this.open = this.startsOpen() && readStored(storageKey) !== "false";
      this.$watch("open", (open) => {
        if (this.isWide()) {
          if (this.startsOpen()) writeStored(storageKey, open);
        } else if (open) {
          this.$nextTick(() => this.$refs.panel.querySelector("button, a[href], input")?.focus());
        } else if (this.$refs.panel.contains(document.activeElement)) {
          this.$refs.rail.querySelector("button")?.focus();
        }
      });
    },

    /* Esc and clicks next to the panel close it only where it overlays the page. */
    dismiss() {
      if (this.open && !this.isWide()) this.open = false;
    },
  };
}
