import { isDeadLink, tripPath, workingTripId } from "./links";

const WORKING = "AbCdEfGhIjKlMnOpQrSt_-";

describe("isDeadLink", () => {
  it.each([
    "/trip/abc",
    "/s/abc",
    "/trip/abc/",
    "/s/Sample-Lisbon",
    "/trip/sample-lisbon-2",
    "/trip/SAMPLE-LISBON",
    "/trip/sample%2Dlisbon",
    "/trip/%2e%2e",
    `/trip/${WORKING}x`,
    `/s/${WORKING}`,
  ])("treats %s as a link that does not work", (path) => expect(isDeadLink(path)).toBe(true));

  it.each([
    "/trip/sample-lisbon",
    "/s/sample-lisbon",
    "/trip/sample-lisbon/",
    `/trip/${WORKING}`,
    "/",
    "/how-it-works",
  ])("leaves %s alone", (path) => expect(isDeadLink(path)).toBe(false));

  it.each(["/trip", "/s", "/trip/abc/extra", "/other/abc"])(
    "leaves %s to the router, which has no such page",
    (path) => expect(isDeadLink(path)).toBe(false),
  );
});

describe("workingTripId", () => {
  it("finds a working trip's ID, which the backend is then asked about", () => {
    expect(workingTripId(`/trip/${WORKING}`)).toBe(WORKING);
    expect(workingTripId(`/trip/${WORKING}/`)).toBe(WORKING);
  });

  it.each(["/trip/sample-lisbon", `/s/${WORKING}`, "/trip/abc", "/", `/trip/${WORKING}/x`])(
    "finds none in %s",
    (path) => expect(workingTripId(path)).toBeNull(),
  );
});

describe("tripPath", () => {
  it("is the trip's page", () => expect(tripPath(WORKING)).toBe(`/trip/${WORKING}`));
});
