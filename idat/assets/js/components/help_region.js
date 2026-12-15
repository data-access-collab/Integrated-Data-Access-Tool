/*
 * Alpine state for <c-help.region> (idat/templates/cotton/help/region.html): sideRegion
 * (open/minimised, see side_region.js) plus the active question.
 *
 * The rail and panel buttons dispatch "help-panel" { open }; a field's help icon
 * dispatches "help-tip" { tip }, which opens the panel too.
 *
 * `question`: the active question (a help-tip id, e.g. a field name), whose tips the
 * panel shows instead of the general ones; "" for the general tips. Set by "help-tip"
 * (help icon) and "help-question" { question } (e.g. a focused field; doesn't open the
 * panel), both on window.
 */
import sideRegion from "./side_region";

export default function helpRegion() {
  return {
    // in the flow from 1024px like the steps, but opens by itself only from 1280px (xl)
    ...sideRegion("idat.helpOpen", "(min-width: 80rem)"),
    question: "",
  };
}
