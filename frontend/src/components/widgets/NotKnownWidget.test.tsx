import { render, screen } from "@testing-library/react";

import { NotKnownWidget } from "./NotKnownWidget";
import { sampleOf, sampleStates } from "./testing";

// Source: schemas/samples/widgets/not_known, and the "Not known" section of
// docs/design/boards/screens/widgets-journey.html.
describe("NotKnownWidget", () => {
  it("is tested against every sample state", async () => {
    expect(await sampleStates("not_known")).toEqual(["not_known"]);
  });

  it("not_known: the label, what is missing, why, and what Layover can do", async () => {
    const { container } = render(
      <NotKnownWidget widget={await sampleOf("not_known", "not_known")} />,
    );
    expect(screen.getByRole("heading", { name: "Local bus fares in Lisbon" })).toBeInTheDocument();
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText("Why")).toBeInTheDocument();
    expect(screen.getByText("What Layover can do")).toBeInTheDocument();
    expect(screen.getByText("None of the sources Layover uses has them")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Show the cost estimate without them, with local transport marked Not known",
      ),
    ).toBeInTheDocument();
    expect(container.querySelector("footer")).toBeNull();
  });

  it("leaves out a row the contract does not give, and invents no reason", async () => {
    const widget = {
      ...(await sampleOf("not_known", "not_known")),
      reason: null,
      instead: null,
    };
    render(<NotKnownWidget widget={widget} />);
    expect(screen.queryByText("Why")).toBeNull();
    expect(screen.queryByText("What Layover can do")).toBeNull();
    expect(screen.getByText("Not known")).toBeInTheDocument();
    // The missing text still shows once, as the title.
    expect(screen.getByRole("heading", { name: widget.missing as string })).toBeInTheDocument();
  });

  it("renders no empty list when there are no rows", async () => {
    const widget = {
      ...(await sampleOf("not_known", "not_known")),
      reason: null,
      instead: null,
    };
    const { container } = render(<NotKnownWidget widget={widget} />);
    expect(container.querySelector("dl")).toBeNull();
  });

  it("does not repeat the title", async () => {
    const widget = await sampleOf("not_known", "not_known");
    render(<NotKnownWidget widget={widget} />);
    expect(screen.queryByText("What is missing")).toBeNull();
    // The missing text shows once: as the title.
    expect(screen.getAllByText(widget.missing as string)).toHaveLength(1);
  });

  it("with no missing text, the title is just Not known", async () => {
    const widget = { ...(await sampleOf("not_known", "not_known")), missing: null };
    render(<NotKnownWidget widget={widget} />);
    expect(screen.getByRole("heading", { name: "Not known" })).toBeInTheDocument();
  });
});

describe("NotKnownWidget look (3b)", () => {
  it("Not known is a pill and the rows keep their names", async () => {
    render(<NotKnownWidget widget={await sampleOf("not_known", "not_known")} />);
    expect(screen.getByText("Not known").closest("p")).toHaveClass("rounded-full");
    expect(screen.getByText("Why").tagName).toBe("DT");
  });

  it("the pill is plain words, and the rows are two columns from 640 px, in sentence case", async () => {
    const { container } = render(
      <NotKnownWidget widget={await sampleOf("not_known", "not_known")} />,
    );
    const pill = screen.getByText("Not known").closest("p") as HTMLElement;
    expect(pill.querySelector("svg")).toBeNull();
    expect(pill.className).not.toContain("italic");
    expect(container.querySelector("dl")).toHaveClass("sm:grid", "sm:grid-cols-[auto_1fr]");
    expect(screen.getByText("What Layover can do")).not.toHaveClass("uppercase");
  });
});

describe("NotKnownWidget with a travel advice link", () => {
  it("links to the official travel advice", async () => {
    render(
      <NotKnownWidget
        widget={{
          ...(await sampleOf("not_known", "not_known")),
          link: "https://www.gov.uk/foreign-travel-advice",
        }}
      />,
    );
    expect(screen.getByRole("link", { name: "Read the official travel advice" })).toHaveAttribute(
      "href",
      "https://www.gov.uk/foreign-travel-advice",
    );
  });

  it("draws no link without one", async () => {
    render(<NotKnownWidget widget={await sampleOf("not_known", "not_known")} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
