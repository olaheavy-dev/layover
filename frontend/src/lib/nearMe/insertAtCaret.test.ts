import { insertAtCaret } from "./insertAtCaret";

describe("insertAtCaret", () => {
  it("puts the town in an empty box", () => {
    expect(insertAtCaret("", 0, 0, "Edinburgh")).toEqual({ text: "Edinburgh", caret: 9 });
  });

  it("adds a space after a word", () => {
    // "Weekend from" is 12 characters; the caret is at its end, after "m".
    expect(insertAtCaret("Weekend from", 12, 12, "Leeds")).toEqual({
      text: "Weekend from Leeds",
      caret: 18,
    });
  });

  it("adds no space after a space", () => {
    expect(insertAtCaret("Weekend from ", 13, 13, "Leeds")).toEqual({
      text: "Weekend from Leeds",
      caret: 18,
    });
  });

  it("replaces a selection in the middle", () => {
    // "A trip from XXX in May": "XXX" is the selection, characters 12 to 15.
    expect(insertAtCaret("A trip from XXX in May", 12, 15, "York")).toEqual({
      text: "A trip from York in May",
      caret: 16,
    });
  });

  it("adds a space when the next character is not a space", () => {
    // The caret is in the middle of "ab|cd": a space goes on both sides of the word.
    expect(insertAtCaret("abcd", 2, 2, "Bath")).toEqual({ text: "ab Bath cd", caret: 7 });
  });

  it("keeps an apostrophe and accents as written", () => {
    expect(insertAtCaret("", 0, 0, "Bishop's Stortford")).toEqual({
      text: "Bishop's Stortford",
      caret: 18,
    });
    expect(insertAtCaret("From ", 5, 5, "Llanfair-ym-Muallt é")).toEqual({
      text: "From Llanfair-ym-Muallt é",
      caret: 25,
    });
  });

  it("treats a new line as a space", () => {
    expect(insertAtCaret("Hello\n", 6, 6, "Hull")).toEqual({ text: "Hello\nHull", caret: 10 });
  });
});
