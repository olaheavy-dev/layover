// A shared check for traveller copy: no em-dash (owner, 13 Dec 2026). Use full stops, commas or colons.
export function expectNoEmDash(container: HTMLElement) {
  expect(container.textContent ?? "").not.toContain("—");
  for (const element of container.querySelectorAll("[alt], [aria-label], [title]")) {
    for (const name of ["alt", "aria-label", "title"]) {
      expect(element.getAttribute(name) ?? "").not.toContain("—");
    }
  }
}
