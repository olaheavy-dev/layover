"""Every small page built from an introduction, a list, what stands between and what follows.

The checker below is written from the rules alone and knows nothing of the splitter:

1. A list line is never stored without the lines above it that it is nested under.
2. No passage starts with a nested item.
3. A line an introduction governs is never stored without the introduction, nor the
   introduction without every line it governs.
4. No passage crosses a box, a table, unreadable templates, a heading or a rule.
5. No passage with an introduction has a note, a table or unreadable templates right after it.
6. What a reader loses nothing by (blank lines, maps, pictures, comments) costs no line.
7. A passage's indents, two spaces a level, give each line the parent the page gives it.
"""

import itertools
from dataclasses import dataclass

from app.guides.split import split


@dataclass(frozen=True)
class Element:
    """One thing on the page. `kind`: "line" (of a list), "words" (a paragraph), "hidden",
    "end" (a heading or a rule) or "passed" (nothing a reader loses)."""

    kind: str
    wikitext: str
    word: str = ""  # found in a passage when the element is stored
    marks: str = ""  # of a list line
    introduces: bool = False


def line(marks: str, word: str, introduces: bool = False) -> Element:
    colon = ":" if introduces else "."
    return Element("line", f"{marks} {word} words{colon}", word, marks, introduces)


def listing(marks: str, word: str, introduces: bool = False) -> Element:
    colon = ":" if introduces else "."
    text = f"{marks} {{{{see|name={word}|content=Some words{colon}}}}}"
    return Element("line", text, word, marks, introduces)


def words(word: str, introduces: bool = False) -> Element:
    return Element("words", f"{word} words{':' if introduces else '.'}", word, "", introduces)


INTRODUCTIONS = {
    "none": [],
    "paragraph": [words("Intro", True)],
    "item": [line("*", "Intro", True)],
    "nested item": [line("*", "Top"), line("**", "Intro", True)],
    "listing": [listing("*", "Intro", True)],
}
SHAPES = {
    "siblings": [line("*", "Alpha"), line("*", "Beta")],
    "child": [line("*", "Alpha"), line("**", "Beta")],
    "two children": [line("**", "Alpha"), line("**", "Beta")],
    "grandchild": [line("**", "Alpha"), line("***", "Beta")],
    "indented child": [line("*", "Alpha"), line("*:", "Beta")],
    "indented line": [line("*", "Alpha"), line(":", "Beta")],
    "numbered": [line("#", "Alpha"), line("#:", "Beta")],
    "a level skipped": [line("*", "Alpha"), line("***", "Beta")],
    "listing child": [line("*", "Alpha"), listing("**", "Beta")],
    "listing parent": [listing("*", "Alpha"), line("**", "Beta")],
}
BETWEEN = {
    "nothing": [],
    "blank line": [Element("passed", "")],
    "map": [Element("passed", "{{mapframe}}")],
    "picture": [Element("passed", "[[File:A.jpg|thumb]]")],
    "comment": [Element("passed", "<!-- note -->")],
    "warning box": [Element("hidden", "{{warningbox|Closed.}}")],
    "table": [Element("hidden", "{|\n|5\n|}")],
    "unknown template": [Element("hidden", "{{drawn list|x}}")],
    "heading": [Element("end", "==Head==")],
    "rule": [Element("end", "----")],
}
FOLLOWS = {
    "nothing": [],
    "paragraph": [words("After")],
    "note": [Element("hidden", "{{warningbox|Closed.}}")],
    "heading": [Element("end", "==More=="), words("After")],
    "sibling": [line("*", "Gamma")],
    "deeper": [line("***", "Gamma")],
    "indented": [line(":", "Gamma")],
    "indented twice": [line("::", "Gamma")],
    "note then item": [Element("hidden", "{{warningbox|Closed.}}"), line("**", "Gamma")],
    "map then item": [Element("passed", "{{mapframe}}"), line("**", "Gamma")],
}


def parent(elements: list[Element], at: int) -> list[int]:
    """The lines the line at `at` is nested under: each nearer one at a lesser depth, back to a
    paragraph, a heading or a rule. An indented line is also under the item above it."""
    found: list[int] = []
    marks = elements[at].marks
    depth = len(marks)
    indented = not marks.strip(":")
    for i in range(at - 1, -1, -1):
        above = elements[i]
        if above.kind in ("words", "end"):
            break
        if above.kind != "line":
            continue
        if len(above.marks) < depth or (indented and not found and above.marks.strip(":")):
            found.append(i)
            depth = len(above.marks)
            indented = False
    return found


def page_parent(elements: list[Element], at: int) -> int | None:
    """The one line the page shows the line at `at` under: the nearest above it with fewer marks
    (for a `*` or `#` line, an indented line is no parent). An indented line with no such line is
    under the item above it that is no deeper."""
    marks = elements[at].marks
    indented = not marks.strip(":")
    above = []
    for i in range(at - 1, -1, -1):
        if elements[i].kind in ("words", "end"):
            break
        if elements[i].kind == "line":
            above.append((i, elements[i].marks))
    for i, other in above:
        if len(other) < len(marks) and (indented or other.strip(":")):
            return i
    if indented:
        for i, other in above:
            if other.strip(":") and len(other) <= len(marks):
                return i
    return None


def shown_under(elements: list[Element], passage: str) -> list[tuple[int, int | None]]:
    """Each list line of a passage with the line its indent puts it under."""
    found: list[tuple[int, int | None]] = []
    open_lines: list[tuple[int, int]] = []  # (indent, element), outermost first
    for text in passage.split("\n"):
        for i, element in enumerate(elements):
            if element.kind == "line" and element.word in text:
                indent = len(text) - len(text.lstrip(" "))
                while open_lines and open_lines[-1][0] >= indent:
                    open_lines.pop()
                found.append((i, open_lines[-1][1] if open_lines else None))
                open_lines.append((indent, i))
    return found


def governed(elements: list[Element], at: int) -> list[int]:
    """The lines the introduction at `at` governs, over hidden and passed-over things, to a
    paragraph, a heading or a rule. With lines nested under it, those lines at every depth; a
    paragraph, or a line with none, governs the run that follows it, down to a line less deep."""
    depth = len(elements[at].marks)
    found: list[int] = []
    nested: bool | None = None
    for i in range(at + 1, len(elements)):
        element = elements[i]
        if element.kind in ("words", "end"):
            break
        if element.kind != "line":
            continue
        if nested is None:
            nested = depth > 0 and len(element.marks) > depth
        if len(element.marks) < depth + nested:
            break
        found.append(i)
    return found


def broken(elements: list[Element], passages: list[str]) -> list[str]:
    """The rules that the passages of this page break."""
    faults: list[str] = []
    for passage in passages:
        held = [i for i, e in enumerate(elements) if e.word and e.word in passage]
        if not held:
            continue
        first, last = held[0], held[-1]
        if len(elements[first].marks.lstrip(":")) > 1:
            faults.append(f"starts nested: {passage!r}")
        if any(e.kind in ("hidden", "end") for e in elements[first:last]):
            faults.append(f"crosses: {passage!r}")
        for i in held:
            if elements[i].kind == "line" and not set(parent(elements, i)) <= set(held):
                faults.append(f"without its parent: {passage!r}")
        for i, element in enumerate(elements):
            if not element.introduces:
                continue
            lines = governed(elements, i)
            if i in held and not set(lines) <= set(held):
                faults.append(f"introduction without all it governs: {passage!r}")
            if i not in held and set(lines) & set(held):
                faults.append(f"without its introduction: {passage!r}")
        for i, under in shown_under(elements, passage):
            page = page_parent(elements, i)
            expected = page if page in held else None
            if under != expected:
                faults.append(f"indented under the wrong line: {passage!r}")
        if any(elements[i].introduces for i in held):
            after = next((e for e in elements[last + 1 :] if e.kind != "passed"), None)
            if after is not None and after.kind == "hidden":
                faults.append(f"note right after: {passage!r}")
    return faults


def pages() -> list[tuple[str, list[Element]]]:
    found = []
    choices = itertools.product(INTRODUCTIONS, SHAPES, BETWEEN, FOLLOWS, ("before", "within"))
    for intro, shape, between, follows, where in choices:
        first, second = SHAPES[shape]
        gap = BETWEEN[between]
        middle = [*gap, first, second] if where == "before" else [first, *gap, second]
        elements = [*INTRODUCTIONS[intro], *middle, *FOLLOWS[follows]]
        found.append((f"{intro} / {shape} / {between} {where} / {follows}", elements))
    return found


def lost(elements: list[Element], passages: list[str]) -> list[str]:
    """On a page with nothing hidden and no boundary, the lines that were not stored. A list
    that starts already nested has no item to be stored with, and may be left out whole."""
    if any(e.kind in ("hidden", "end") for e in elements):
        return []
    whole = "\n".join(passages)
    faults = []
    for i, element in enumerate(elements):
        if element.kind != "line" or element.word in whole or element.introduces:
            continue
        outermost = elements[min([i, *parent(elements, i)])]
        if len(outermost.marks.lstrip(":")) == 1:
            faults.append(f"lost {element.word}")
    return faults


def test_no_combination_stores_a_line_without_what_it_belongs_to() -> None:
    failed = []
    for name, elements in pages():
        wikitext = "\n".join(e.wikitext for e in elements)
        passages = [text for _, _, text in split(wikitext)]
        faults = broken(elements, passages) + lost(elements, passages)
        if faults:
            failed.append(f"{name}: {faults[0]}")

    assert not failed, f"{len(failed)} of {len(pages())} fail:\n" + "\n".join(failed[:20])
