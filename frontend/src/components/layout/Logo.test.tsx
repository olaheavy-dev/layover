import { render } from "@testing-library/react";

import { Logo } from "./Logo";

// The approved S3 suitcase and hand-drawn wordmark (docs/assets/README.md, "Logo") are never
// edited: the Studio & Map redesign changes only --logo-ink and --logo-sun. This pins every path.
// Working: render the logo, join every `d` attribute in document order with a newline, and take
// its SHA-256. Source: the value was computed from Logo.tsx as it is on main before the redesign
// (this PR does not change that file; `git diff origin/main -- Logo.tsx` is empty).
const APPROVED_PATHS_SHA256 = "f2e0212e75581acf199c5a2a1090e38989cf46a3bdf38fb124efdc9bd45612a6";

async function sha256(text: string): Promise<string> {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

describe("Logo", () => {
  it("keeps the approved suitcase and wordmark paths", async () => {
    const { container } = render(<Logo />);
    const paths = [...container.querySelectorAll("path")].map((path) => path.getAttribute("d"));
    expect(paths.length).toBeGreaterThan(0);
    expect(await sha256(paths.join("\n"))).toBe(APPROVED_PATHS_SHA256);
  });
});
