import { render, screen } from "@testing-library/react";

import { expectNoEmDash } from "@/test/copy";

import { RecoveryStage } from "./RecoveryStage";

describe("RecoveryStage", () => {
  it("shows the lost-link art with its alt text and a fixed size", () => {
    render(
      <RecoveryStage art="lost-link" title="A title" titleAs="h1" actions={<a href="/go">Go</a>}>
        <p>Body</p>
      </RecoveryStage>,
    );
    const art = screen.getByRole("img", {
      name: "A brass compass, a luggage tag on a cord and a folded paper map.",
    });
    expect(art).toHaveAttribute("src", "/illustrations/lost-link.webp");
    // Source: the file is 494 x 434 px (docs/assets/README.md); a fixed size avoids layout shift.
    expect(art).toHaveAttribute("width");
    expect(art).toHaveAttribute("height");
  });

  it("shows the paused-journey art with its alt text", () => {
    render(
      <RecoveryStage art="paused-journey" title="A title" titleAs="h1" actions={null}>
        <p>Body</p>
      </RecoveryStage>,
    );
    expect(
      screen.getByRole("img", {
        name: "A vintage amber suitcase resting beside a steaming cup of coffee.",
      }),
    ).toHaveAttribute("src", "/illustrations/paused-journey.webp");
  });

  it("renders the title at the level asked, with the kicker, body and actions", () => {
    const { container } = render(
      <RecoveryStage
        art="lost-link"
        kicker="Link not found"
        title="This link does not work"
        titleAs="h1"
        actions={<a href="/go">Go</a>}
      >
        <p>Body words</p>
      </RecoveryStage>,
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("This link does not work");
    expect(screen.getByText("Link not found")).toBeInTheDocument();
    expect(screen.getByText("Body words")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go" })).toBeInTheDocument();
    expectNoEmDash(container);
  });

  it("can be a compact h3 with an id the caller can point at", () => {
    render(
      <RecoveryStage art="paused-journey" title="Small" titleAs="h3" titleId="t" actions={null}>
        <p>Body</p>
      </RecoveryStage>,
    );
    expect(screen.getByRole("heading", { level: 3 })).toHaveAttribute("id", "t");
  });

  it("always uses a plain img, so a broken layout cannot break it", () => {
    render(
      <RecoveryStage art="paused-journey" title="T" titleAs="h1" actions={null}>
        <p>Body</p>
      </RecoveryStage>,
    );
    // next/image marks its own <img> with data-nimg; this one must not come from it.
    expect(screen.getByRole("img")).not.toHaveAttribute("data-nimg");
  });

  it("gives the full stage its exact size, and loads it first", () => {
    render(
      <RecoveryStage art="lost-link" title="T" titleAs="h1" actions={null}>
        <p>Body</p>
      </RecoveryStage>,
    );
    const img = screen.getByRole("img");
    // Working: the file is 494 x 434 px (docs/assets/README.md); shown 260 wide, the height is
    // 260 x 434 / 494 = 228.4, which rounds to 228.
    expect(img).toHaveAttribute("width", "260");
    expect(img).toHaveAttribute("height", "228");
    expect(img).toHaveAttribute("loading", "eager");
    expect(img).toHaveAttribute("fetchpriority", "high");
  });

  it("gives the compact art its exact size, and loads it lazily", () => {
    render(
      <RecoveryStage art="paused-journey" title="T" titleAs="h3" actions={null}>
        <p>Body</p>
      </RecoveryStage>,
    );
    const img = screen.getByRole("img");
    // Working: the file is 578 x 378 px; shown 120 wide, the height is 120 x 378 / 578 = 78.5,
    // which rounds to 78 (Math.round(78.47) = 78).
    expect(img).toHaveAttribute("width", "120");
    expect(img).toHaveAttribute("height", "78");
    expect(img).toHaveAttribute("loading", "lazy");
  });

  it("limits the body's line length and balances its lines", () => {
    render(
      <RecoveryStage art="lost-link" title="T" titleAs="h1" actions={null}>
        <p>Body words</p>
      </RecoveryStage>,
    );
    const body = screen.getByText("Body words").parentElement!;
    expect(body).toHaveClass("max-w-md", "text-balance");
  });
});
