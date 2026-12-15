// Put a word into the message box where the caret is: the selected text is replaced, and one space
// goes before the word when the character before it is not a space (or a new line, or the start),
// and one after it when the next character is not (or the end). The caret ends just after the word.
export function insertAtCaret(
  text: string,
  start: number,
  end: number,
  word: string,
): { text: string; caret: number } {
  const before = text.slice(0, start);
  const after = text.slice(end);
  const spaceBefore = before !== "" && !/\s$/.test(before) ? " " : "";
  const spaceAfter = after !== "" && !/^\s/.test(after) ? " " : "";
  const head = `${before}${spaceBefore}${word}`;
  return { text: `${head}${spaceAfter}${after}`, caret: head.length };
}
