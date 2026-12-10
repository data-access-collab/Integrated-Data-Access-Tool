/*
 * Alpine state for the "On this page" table of contents of a legal page
 * (idat/legal/templates/legal/document.html): `active` is the id of the section in view,
 * which <c-legal.toc-item spy="…"> marks as current.
 *
 * Put it on a parent of the table of contents and the sections; the sections are the
 * elements with [data-spy-section]. The section in view is the last one whose top has
 * passed the upper third of the viewport; at the end of the page, the last section.
 */
export default function legalScrollSpy() {
  return {
    active: "",
    sections: [],

    init() {
      this.sections = [...this.$el.querySelectorAll("[data-spy-section]")];
      this.update();
      const onScroll = () => this.update();
      window.addEventListener("scroll", onScroll, { passive: true });
      window.addEventListener("resize", onScroll, { passive: true });
    },

    update() {
      if (!this.sections.length) return;
      const atBottom =
        window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
      if (atBottom) {
        this.active = this.sections[this.sections.length - 1].id;
        return;
      }
      const line = window.innerHeight / 3;
      let active = this.sections[0];
      for (const section of this.sections) {
        if (section.getBoundingClientRect().top <= line) active = section;
      }
      this.active = active.id;
    },
  };
}
