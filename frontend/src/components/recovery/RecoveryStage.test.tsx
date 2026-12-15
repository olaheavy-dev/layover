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

  it("uses a plain img when asked, so a broken layout cannot break it", () => {
    render(
      <RecoveryStage art="paused-journey" title="T" titleAs="h1" plain actions={null}>
        <p>Body</p>
      </RecoveryStage>,
    );
    const img = screen.getByRole("img");
    expect(img).toHaveAttribute("src", "/illustrations/paused-journey.webp");
    // next/image marks its own <img> with data-nimg; the plain one must not come from it.
    expect(img).not.toHaveAttribute("data-nimg");
  });

  it("uses next/image by default", () => {
    render(
      <RecoveryStage art="paused-journey" title="T" titleAs="h1" actions={null}>
        <p>Body</p>
      </RecoveryStage>,
    );
    expect(screen.getByRole("img")).toHaveAttribute("data-nimg");
  });
});
