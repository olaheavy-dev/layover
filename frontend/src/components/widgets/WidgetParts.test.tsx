import { render, screen } from "@testing-library/react";

import { ActionLink, httpUrl } from "./WidgetParts";

describe("httpUrl", () => {
  it("keeps http and https addresses and drops everything else", () => {
    expect(httpUrl("https://example.com/a")).toBe("https://example.com/a");
    expect(httpUrl("http://example.com/")).toBe("http://example.com/");
    expect(httpUrl("javascript:alert(1)")).toBeNull();
    expect(httpUrl("/relative/path")).toBeNull();
    expect(httpUrl("")).toBeNull();
    expect(httpUrl(null)).toBeNull();
    expect(httpUrl(undefined)).toBeNull();
  });
});

describe("ActionLink", () => {
  it("links an https address", () => {
    render(<ActionLink href="https://example.com/a">Open it</ActionLink>);
    expect(screen.getByRole("link", { name: "Open it" })).toHaveAttribute(
      "href",
      "https://example.com/a",
    );
  });

  it("ActionLink drops a non-http link", () => {
    for (const href of ["javascript:alert(1)", "/relative", "data:text/html,x", "not a url"]) {
      const { container, unmount } = render(<ActionLink href={href}>Open it</ActionLink>);
      expect(screen.queryByRole("link")).toBeNull();
      expect(container.textContent).toBe("");
      unmount();
    }
  });
});
