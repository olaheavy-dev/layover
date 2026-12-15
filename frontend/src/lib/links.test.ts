import { explorePlaceSlug, isDeadLink, tripPath, workingTripId } from "./links";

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

describe("an Explore address", () => {
  it.each([
    "/explore/Bad_Slug",
    "/explore/Not%20A%20Slug",
    "/explore/-x",
    `/explore/${"a".repeat(101)}`,
  ])("treats %s as a link that does not work", (path) => expect(isDeadLink(path)).toBe(true));

  it.each(["/explore", "/explore/", "/explore/lisbon", "/explore/valencia-spain/"])(
    "leaves %s alone",
    (path) => expect(isDeadLink(path)).toBe(false),
  );

  it("finds a slug for the backend to be asked about, and none in a malformed address", () => {
    expect(explorePlaceSlug("/explore/parana")).toBe("parana");
    expect(explorePlaceSlug("/explore/lisbon/")).toBe("lisbon");
    expect(explorePlaceSlug("/explore/Bad_Slug")).toBeNull();
    expect(explorePlaceSlug("/explore")).toBeNull();
    expect(explorePlaceSlug("/trip/sample-lisbon")).toBeNull();
  });
});
