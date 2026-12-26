"""A guide's wikitext as passages of plain text, each quoted word for word (issue #436).

One passage is a paragraph, a list or a listing (name, address, hours, description, price; never
phone or email). A passage is at most MAX_PASSAGE characters: a longer paragraph is cut between
sentences, a longer list between items.

**A list item is never stored without the items it is nested under.** An item and all the lines
nested under it (deeper `*`, `#`, `;` and `:` lines, and `:` lines below a `*` or `#` item) are
one piece, over blank lines, maps, pictures and hidden parts alike. In the passage each line stands
two spaces further in for each level below the item it is under, as the page indents it. A heading,
a rule or a paragraph ends it. When a line cannot be shown, a hidden part stands inside it, or it
is over MAX_PASSAGE, none of it is stored. A list that starts already nested has no item to be
stored with, so it is stored only as part of what an introduction governs.

**An introduction and all it governs stay together, or none of it is stored.** Text that ends in a
colon (a paragraph, a list item or a listing) introduces what follows it:

- the run of list lines (`*`, `#`, `;`, `:`) and listings after it, over blank lines, pictures,
  maps and notes beside the text; or
- when no such run follows, the next paragraph.

A list item with lines nested under it introduces those lines, which are one piece with it; the
items after it are not under it. Whatever ends in a colon inside that introduces more in the same
way. A heading or a horizontal
rule always ends it. All of it is one passage: when any part cannot be shown, or the whole is over
MAX_PASSAGE, none of it is stored.

A table, a boxed note, or a line that is only templates Layover cannot read (a list of places
drawn by a template, say) is a hidden part: a reader sees it and Layover cannot show it. Right
after a colon, or between two items or listings of a governed list, it belongs to the block, so
none of the block is stored (a paragraph after a table that ends in a colon starts afresh, as its
own introduction). A boxed note, a table or unreadable templates right after the block's last
item or paragraph may qualify it, so they belong to it too; a box that is navigation, a drawn
list, a chart or a price key does not. No list is joined into one passage across a hidden part.
After an ordinary paragraph, or a list nothing introduces, a hidden part is only left out: the
quote makes no claim it would undo, and it links to the page.

What Layover cannot show as a reader of the page sees it is left out, never patched, so no sentence
is left saying something else:

- a paragraph, list item or listing that holds a template Layover cannot read, an unmatched `{{`
  or `[[`, a picture in the middle of a sentence, a tag that changes meaning (`<sup>`, `<s>`), a
  link with no words in the middle of a sentence, or a mail or telephone address;
- a paragraph with a sentence over MAX_PASSAGE, and a listing over it;
- tables, pictures, maps, banners and boxed notes.

A hatnote, an italic line before the opening text that points to another page, is left out
(`app.sources.hatnotes`).

A heading that cannot be shown, or is over MAX_HEADING, gives way to the section's, and a section's
to the page's title. A page that would store over MAX_PASSAGES passages or MAX_STORED characters
is refused.

Every pass over the text is linear or bounded: anyone can edit the page.
"""

from __future__ import annotations

import html
import itertools
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace

from app.sources.errors import SourceFailed
from app.sources.hatnotes import is_hatnote
from app.sources.wikivoyage_see import (
    cut,
    listing_content,
    shows_listing,
    template_params,
    without_notes,
)

MAX_PASSAGE = 1200
# Anyone can edit a guide, so what one page may store is limited. The largest of the ten measured
# guides stores 300 passages and 115,871 characters of text, so 600,000 characters (headings
# included) is about five times it.
MAX_HEADING = 200
MAX_PASSAGES = 2000
MAX_STORED = 600_000
# How deep templates inside templates are read.
_MAX_DEPTH = 4

_LISTINGS = frozenset({"see", "do", "buy", "eat", "drink", "sleep", "go", "listing"})
# Templates that show no words of the page's text where they stand.
_INVISIBLE = frozenset({"anchor", "cbignore", "clear", "dead link", "flag", "toc", "tocright"})
# Templates that are a part of the page on their own (banners, maps, boxes, "see also" notes):
# left out without harm to the words around them.
_BLOCKS = frozenset(
    {
        "-", "climate", "climate chart", "citylist", "destinationlist", "eatpricerange", "geo",
        "guidecity", "infobox", "ispartof", "main", "mapframe", "mapshape", "mapshapes",
        "mapmask", "other uses", "outlinecity", "outlineregion", "pagebanner", "pricerange",
        "printdistricts", "quickbar", "quote", "regionlist", "related", "routebox",
        "see also", "seealso", "seedistricts", "sleeppricerange", "starcity", "usablecity",
        "warningbox",
    }
)  # fmt: skip
# Price templates and what each shows before or after the amount, as en.wikivoyage.org's parser
# rendered them on 25 Dec 2026.
_BEFORE = {"aud": "$", "cad": "$", "cny": "¥", "egp": "LE", "eur": "€", "gbp": "£", "inr": "₹",
           "jpy": "¥", "usd": "$"}  # fmt: skip
_AFTER = {"dkk": "kr", "huf": "Ft", "mad": "dirham", "nok": "kr", "sek": "kr", "thb": "baht",
          "try": "TL"}  # fmt: skip
_AMOUNT = re.compile(r"\d[\d,]*(\.\d+)?(-\d[\d,]*(\.\d+)?)?")

# Blocks whose words a colon before them may be introducing: the other blocks stand beside the text.
_BOXES = frozenset(
    {
        "citylist", "climate", "climate chart", "destinationlist", "eatpricerange", "infobox",
        "pricerange", "printdistricts", "quickbar", "quote", "regionlist", "routebox",
        "seedistricts", "sleeppricerange", "warningbox",
    }
)  # fmt: skip
# Stands for something that cannot be shown: whatever holds it is left out.
_BAD = "\x01"
# Stands where a table was: it ends what came before, so no introduction moves past it.
_TABLE = "\x02"
_SLOT = re.compile("\x00(\\d+)\x00")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_LIST_LINE = re.compile(r"^([*#;:]+)\s*(.*)$")
_CONTACT = re.compile(
    r"\[(?:mailto|tel):[^\s\[\]]*(?:[ \t]+([^\[\] \t][^\[\]]*)?)?\]", re.IGNORECASE
)
_ADDRESS = re.compile(r"\bmailto:|\btel:\+?\d", re.IGNORECASE)
_LINK = re.compile(r"\[\[([^\[\]]*)\]\]")
_EXTERNAL = re.compile(
    r"\[(?:https?:)?//[^\s\[\]]*(?:[ \t]+([^\[\] \t][^\[\]]*)?)?\]", re.IGNORECASE
)
_TAG = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b([^<>]*)>")
# Tags whose words read the same without them. Any other tag leaves its passage out.
_PLAIN_TAGS = frozenset({"abbr", "b", "big", "blockquote", "center", "div", "em", "font", "i",
                         "p", "small", "span", "strong", "u"})  # fmt: skip
_INTERLANGUAGE = re.compile(r"[a-z]{2,3}(-[a-z]+)?:[^|]*")
_SENTENCE_END = re.compile("(?<![.!?…])[.!?…]+[\"'\u201d\u2019)\\]]*(?= )")
# Marks a sentence may open with, before its capital.
_OPENERS = "\"'\u201c\u2018(["
# What may stand between a listing and the words around it without being words.
_PUNCTUATION = " ,.;:-\u2013\u2014"
# Short forms a dot follows in the middle of a sentence. A missed cut only makes a passage longer.
_SHORT_FORMS = frozenset(
    {"al", "approx", "av", "ave", "ca", "capt", "cf", "co", "col", "dept", "dr", "est", "etc",
     "fig", "fr", "ft", "gen", "gov", "inc", "jr", "lt", "ltd", "mr", "mrs", "ms", "mt", "no",
     "nr", "pl", "prof", "rd", "rev", "rua", "sgt", "sr", "st", "sta", "sto", "vol", "vs"}
)  # fmt: skip


class PageUnusable(SourceFailed):
    """The page would store more than a guide may: it is treated as a failed fetch."""


# What may stand after a colon and hide it, when a line cannot be shown: templates, raised or
# struck notes, tags, links with no words.
_TAIL = re.compile(
    r"\x00\d+\x00|\x01|<(?:sup|sub|s)\b[^<>]*>[^<>]*</(?:sup|sub|s)>|</?[a-zA-Z][a-zA-Z0-9]*\b[^<>]*>"
    r"|\[(?:https?:|mailto:|tel:|//)[^\s\[\]]*\]|&nbsp;",
    re.IGNORECASE,
)


def _before_the_tail(line: str) -> str:
    """`line` without what may trail its last words. Removing too much can only make a line that
    cannot be shown introduce what follows, so that more is left out."""
    end = len(line)
    for part in reversed(list(_TAIL.finditer(line))):
        while end and line[end - 1] in " '.,;":
            end -= 1
        if part.end() < end:
            break
        end = min(end, part.start())
    return line[:end].rstrip(" '.,;")


def _strip_elements(text: str) -> str:
    """Comments, footnotes and whole blocks that are not the page's words."""
    text = without_notes(_CONTROL.sub("", text.replace("\r\n", "\n")))
    for name in ("gallery", "mapframe", "timeline", "table"):
        opening = re.compile(rf"<{name}\b[^<>]*>", re.IGNORECASE)
        text = cut(text, opening, f"</{name}>", f"\n{_TABLE}\n" if name == "table" else "\n\n")
    for name in ("nowiki", "pre", "math", "syntaxhighlight"):
        opening = re.compile(rf"<{name}\b[^<>]*>", re.IGNORECASE)
        text = cut(text, opening, f"</{name}>", _BAD)
    return text


def _pairs(text: str, opening: str, closing: str) -> list[tuple[int, int]]:
    """The outermost matched `opening`...`closing` spans, in order."""
    starts: list[int] = []
    found: list[tuple[int, int]] = []
    for match in re.finditer(f"{re.escape(opening)}|{re.escape(closing)}", text):
        if match.group() == opening:
            starts.append(match.start())
        elif starts:
            start = starts.pop()
            while found and found[-1][0] > start:
                found.pop()  # inside this one
            found.append((start, match.end()))
    return found


def _take_templates(text: str, taken: list[str]) -> str:
    """`text` with each outermost template moved to `taken` and a slot left where it stood."""
    out: list[str] = []
    done = 0
    for start, end in _pairs(text, "{{", "}}"):
        out += [text[done:start], f"\x00{len(taken)}\x00"]
        taken.append(text[start:end])
        done = end
    out.append(text[done:])
    return "".join(out)


def _beside(text: str, at: int, step: int) -> str | None:
    """What stands next to a picture, going `step` from `at`: "line" for words on its own line,
    "near" for a sentence running on from the line above or to the line below, else None."""
    while 0 <= at < len(text) and text[at] in " \t":
        at += step
    if not 0 <= at < len(text):
        return None
    if text[at] != "\n":
        return "line"
    at += step
    if not 0 <= at < len(text) or text[at] == "\n":
        return None
    if step < 0:
        line = text[text.rfind("\n", 0, at) + 1 : at + 1]
    else:
        end = text.find("\n", at)
        line = text[at : len(text) if end == -1 else end]
    line = line.strip()
    words = _SLOT.sub("", line)
    if not any(c.isalnum() for c in words) or line[0] in "*#:;={|[-":
        return None
    return None if step < 0 and line[-1] in ".!?:" else "near"


def _without_media(text: str) -> str:
    """Pictures and category and language links removed. A small picture inside a sentence reads
    as part of it, so its paragraph is left out; a framed one floats beside the sentence."""
    out: list[str] = []
    done = 0
    for start, end in _pairs(text, "[[", "]]"):
        inner = text[start + 2 : end - 2]
        kind = inner.split(":", 1)[0].strip().lower() if ":" in inner else ""
        if start < done:
            continue
        instead, stop = "", end
        if kind in ("file", "image"):
            framed = re.search(r"\|\s*(thumb|thumbnail|frame)\b", inner)
            before, after = _beside(text, start - 1, -1), _beside(text, end, 1)
            if before and after and not framed:
                instead = _BAD
            elif before and after and "near" in (before, after):
                # A framed picture on its own line inside a sentence: the sentence is joined up.
                out += [text[done:start].rstrip(), " "]
                while stop < len(text) and text[stop] in " \t\n":
                    stop += 1
                done = stop
                continue
        elif not (kind == "category" or _INTERLANGUAGE.fullmatch(inner)):
            continue
        out += [text[done:start], instead]
        done = stop
    out.append(text[done:])
    return "".join(out)


def _without_tables(lines: list[str]) -> Iterator[str]:
    """The lines outside `{| ... |}` tables, with `_TABLE` where a table stood."""
    depth = 0
    for line in lines:
        start = line.lstrip(" \t:")
        if start.startswith("{|"):
            depth += 1
            yield _TABLE
        elif depth:
            if start.startswith("|}"):
                depth -= 1
        else:
            yield line


# Templates whose words Layover shows, so their names must be ones the page has. Only a first
# letter may differ in case: `{{EAT}}` and `{{eur}}` are red "Template:" links on the page.
_FIRST_LETTER = _LISTINGS | {"lang", "marker", "nowrap"}
_CAPITALS = frozenset(_BEFORE) | frozenset(_AFTER) | {"iata"}


def _name(template: str) -> str:
    """The template's name in small letters, or with a "?" when the page has no such template."""
    inner = template[2:-2]
    written = " ".join(inner.split("|", 1)[0].replace("_", " ").split())
    name = written.lower()
    missing = (name in _FIRST_LETTER and written[1:] != name[1:]) or (
        name in _CAPITALS and written[:1].upper() + written[1:] != name.upper()
    )
    return f"?{written}" if missing else name


def _positional(template: str) -> list[str] | None:
    """The unnamed arguments of a template with no nested template, or None."""
    parts = template[2:-2].split("|")[1:]
    if any("{{" in p or "=" in p for p in parts):
        return None
    return [p.strip() for p in parts]


def _template(template: str, depth: int) -> str:
    """What the page shows for an inline template, or `_BAD` when Layover does not know."""
    name = _name(template)
    if name in _INVISIBLE:
        return ""
    if name == "marker":
        params = template_params(template)
        shown = _render(params.get("name", ""), depth + 1)
        alt = _render(params.get("alt", ""), depth + 1)
        if not shown or alt is None:
            return _BAD
        return f"{shown} ({alt})" if alt else shown
    args = _positional(template)
    if args is None:
        return _BAD
    if name in _BEFORE or name in _AFTER:
        if len(args) != 1 or not _AMOUNT.fullmatch(args[0]):
            return _BAD
        return f"{_BEFORE[name]}{args[0]}" if name in _BEFORE else f"{args[0]} {_AFTER[name]}"
    if name == "iata" and len(args) == 1 and re.fullmatch("[A-Z]{3}", args[0]):
        return f"{args[0]} IATA"
    if name == "lang" and len(args) == 2:
        return _render(args[1], depth + 1) or _BAD
    if name == "nowrap" and len(args) == 1:
        return _render(args[0], depth + 1) or _BAD
    return _BAD


def _link(match: re.Match[str]) -> str:
    target, bar, label = match.group(1).partition("|")
    if not bar:
        return target
    return label if label.strip() else _BAD


def _external(match: re.Match[str], end: int) -> str:
    """A link's words. A link with none shows as a numbered footnote: after a sentence it is
    dropped, inside one it leaves a hole."""
    if match.group(1) and match.group(1).strip():
        return match.group(1)
    text, before = match.string, match.start() - 1
    while before >= 0 and text[before].isspace():
        before -= 1
    last = match.end() >= end
    return "" if last and (before < 0 or text[before] in ".!?") else _BAD


def _contact(match: re.Match[str]) -> str:
    """A mail or telephone link's words, never the address."""
    words = (match.group(1) or "").strip()
    if not words or "@" in words or sum(c.isdigit() for c in words) >= 5:
        return _BAD
    return words


def _apostrophes(match: re.Match[str]) -> str:
    """Bold and italic marks. MediaWiki shows the extra ones of four, or of more than five."""
    length = len(match.group())
    return "'" if length == 4 else "'" * max(length - 5, 0)


def _tag(match: re.Match[str]) -> str:
    _, name, rest = match.groups()
    name = name.lower()
    if name == "br":
        return " "
    if name not in _PLAIN_TAGS or "display:none" in rest.replace(" ", "").lower():
        return _BAD
    return ""


def _render(text: str, depth: int = 0, taken: list[str] | None = None) -> str | None:
    """`text` as the plain words a reader sees, "" for nothing, or None when it cannot be shown.
    `taken` holds the templates already moved out of `text`."""
    if depth > _MAX_DEPTH:
        return None
    if taken is None:
        taken = []
        text = _take_templates(text, taken)
    text = _SLOT.sub(lambda m: _template(taken[int(m.group(1))], depth), text)
    if "{{" in text or "}}" in text:
        return None
    for _ in range(_MAX_DEPTH):
        text, count = _LINK.subn(_link, text)
        if not count:
            break
    text = _CONTACT.sub(_contact, text)
    end = len(text.rstrip())  # once: a line can hold thousands of links
    text = _EXTERNAL.sub(lambda m: _external(m, end), text)
    text = _TAG.sub(_tag, text)
    text = re.sub(r"__[A-Z]+__", "", text)
    text = re.sub("'{2,}", _apostrophes, text)
    if "[[" in text or "]]" in text or _BAD in text or _ADDRESS.search(text):
        return None
    text = html.unescape(text)
    if re.search(r"<[a-zA-Z/!]", text) or _CONTROL.search(text):
        return None  # escaped markup: Layover stores none
    return " ".join(text.split())


def _listing(template: str) -> str | None:
    """A listing's name, address, hours, description and price, a line each, or None."""
    params = template_params(template)
    if not shows_listing(params):
        return None
    params["content"] = listing_content(params)
    shown: dict[str, str] = {}
    for key in ("name", "alt", "address", "directions", "hours", "content", "price"):
        value = _render(_without_media(params.get(key, "")))
        if value is None:
            return None
        shown[key] = value
    if not shown["name"]:
        return None
    name = f"{shown['name']} ({shown['alt']})" if shown["alt"] else shown["name"]
    address, directions = shown["address"], shown["directions"]
    if directions:
        address = f"{address} ({directions})" if address else directions
    lines = [name, address, shown["hours"], shown["content"], shown["price"]]
    return "\n".join(line for line in lines if line)


def _sentences(text: str) -> list[str]:
    found: list[str] = []
    start = 0
    brackets = 0
    counted = 0
    for match in _SENTENCE_END.finditer(text):
        end = match.end()
        brackets += text.count("(", counted, end) - text.count(")", counted, end)
        counted = end
        following = text[end + 1 : end + 3].lstrip(_OPENERS)
        if brackets > 0 or not following[:1].isupper():
            continue
        if match.group().startswith("."):
            word = text[text.rfind(" ", start, match.start()) + 1 : match.start()].strip(_OPENERS)
            if len(word) == 1 or "." in word or word.lower() in _SHORT_FORMS:
                continue
        found.append(text[start:end])
        start = end + 1
    found.append(text[start:])
    return found


def _packed(parts: list[str], joint: str) -> list[str]:
    """Neighbouring `parts`, each no longer than a passage, packed into passages."""
    found: list[str] = []
    for part in parts:
        if found and len(found[-1]) + len(joint) + len(part) <= MAX_PASSAGE:
            found[-1] += joint + part
        else:
            found.append(part)
    return found


def _paragraph(text: str) -> list[str]:
    if len(text) <= MAX_PASSAGE:
        return [text]
    sentences = _sentences(text)
    if any(len(s) > MAX_PASSAGE for s in sentences):
        return []
    return _packed(sentences, " ")


@dataclass(frozen=True)
class _Unit:
    """One piece of the page. `kind` is "paragraph", "indented" (a `:` line), "item" (a list item
    with those under it), "listing", "note" (a boxed note), "box" (any other box), "table",
    "unread" (templates Layover cannot read), "break" (a blank line, or something beside the text
    such as a map) or "end" (a heading or a rule). `text` is None when it cannot be shown. A list
    line starts as a unit of its own, and `_trees` joins it to those nested under it."""

    kind: str
    section: str = ""
    heading: str = ""
    text: str | None = None
    introduces: bool = False  # it ends in a colon
    marks: str = ""  # of a list line
    led: bool = False  # a line in it ends in a colon


# What a run of list lines is made of.
_RUN = frozenset({"indented", "item", "listing"})
# What a reader sees and Layover cannot show.
_HIDDEN = frozenset({"note", "box", "table", "unread"})
# Those that, right after an introduced block, may qualify it.
_QUALIFYING = frozenset({"note", "table", "unread"})
# The boxes that are notes in words; the other _BOXES draw lists, routes, charts and price keys.
_NOTES = frozenset({"infobox", "quote", "warningbox"})


# A line that is one italic run, and what may stand before the first words of a page.
_ITALIC_LINE = re.compile(r"''(?!')((?:(?!'').)+)''\.?")
_BEFORE_TEXT = frozenset({"break", "box", "note", "unread"})


class _Reader:
    """The page's lines as units."""

    def __init__(self, taken: list[str]) -> None:
        self.taken = taken
        self.units: list[_Unit] = []
        self.section = ""
        self.heading = ""
        self.words: list[str] = []  # the lines of the paragraph being read
        self.begun = False  # words, a heading or other opening text has been seen

    def _templates(self, line: str) -> list[str]:
        return [self.taken[int(n)] for n in _SLOT.findall(line)]

    def _put(
        self, kind: str, text: str | None = None, introduces: bool = False, marks: str = ""
    ) -> None:
        self.begun = self.begun or kind not in _BEFORE_TEXT
        unit = _Unit(kind, self.section, self.heading, text, introduces, marks, introduces)
        self.units.append(unit)

    def _colon(self, line: str, text: str | None) -> bool:
        """Whether the line ends in a colon, asked of its source too when it cannot be shown."""
        if text is not None:
            return text.endswith(":")
        return _before_the_tail(line).endswith(":")

    def _prose(self, kind: str, line: str, marks: str = "") -> None:
        text = _render(line, taken=self.taken)
        if text != "":
            self._put(kind, text, self._colon(line, text), marks)

    def _listed(self, line: str) -> str | None:
        """The listing a list line is, with any words after it, or None."""
        slots = [t for t in self._templates(line) if _name(t) in _LISTINGS]
        match = next(m for m in _SLOT.finditer(line) if _name(self.taken[int(m[1])]) in _LISTINGS)
        before = _render(line[: match.start()], taken=self.taken)
        after = _render(line[match.end() :], taken=self.taken)
        if len(slots) != 1 or before is None or before.strip(_PUNCTUATION) or after is None:
            return None
        shown = _listing(slots[0])
        if shown is None:
            return None
        return f"{shown}\n{after}" if after.strip(_PUNCTUATION) else shown

    def _list_line(self, marks: str, line: str) -> None:
        listings = [t for t in self._templates(line) if _name(t) in _LISTINGS]
        if listings:
            text = self._listed(line)
            content = listing_content(template_params(listings[0]))
            raw = _take_templates(content, [])
            colon = text.endswith(":") if text else _before_the_tail(raw).endswith(":")
            self._put("listing", text, colon, marks)
        elif not marks.strip(":"):
            self._prose("indented", line, marks)
        else:
            self._prose("item", line, marks)

    def end_paragraph(self) -> None:
        if not self.words:
            return
        line = " ".join(self.words)
        self.words = []
        # Only templates and marks, and unreadable: a box drawn by a template, not a sentence.
        only = _SLOT.search(line) and not _TAIL.sub(" ", line).strip(" ,.;'")
        if not only or _render(line, taken=self.taken) is not None:
            self._prose("paragraph", line)
            return
        self._put(self._kind(self._templates(line)))

    def _kind(self, templates: list[str]) -> str:
        """What a line that is only block templates is."""
        names = {_name(t) for t in templates}
        if names & _NOTES:
            return "note"
        if names & _BOXES:
            return "box"
        return "break" if names <= _BLOCKS | _INVISIBLE else "unread"

    def end(self, kind: str) -> None:
        self.end_paragraph()
        self._put(kind)

    def _heading(self, line: str) -> None:
        self.end("end")
        level = len(line) - len(line.lstrip("="))
        heading = _render(line.strip("= \t"), taken=self.taken) or ""
        if len(heading) > MAX_HEADING:
            heading = ""
        if level <= 2:
            self.section = self.heading = heading
        else:
            self.heading = heading or self.section

    def _leading_hatnote(self, line: str) -> bool:
        """An italic line pointing to another page, before anything of the opening text."""
        italic = _ITALIC_LINE.fullmatch(line.lstrip(": "))
        if italic is None or self.begun:
            return False
        text = _render(italic[1], taken=self.taken)
        return text is not None and is_hatnote(text)

    def line(self, line: str) -> None:
        line = line.strip()
        if self._leading_hatnote(line):
            return
        templates = self._templates(line)
        alone = bool(templates) and not _SLOT.sub("", line).strip()
        if line == _TABLE:
            self.end("table")
        elif line.startswith("----"):
            self.end("end")
        elif not line:
            self.end("break")
        elif line.startswith("==") and line.endswith("=="):
            self._heading(line)
        elif alone and all(_name(t) in _BLOCKS for t in templates):
            self.end(self._kind(templates))
        elif not (alone and all(_name(t) in _INVISIBLE for t in templates)):
            self._words(line, alone and any(_name(t) in _LISTINGS for t in templates))

    def _words(self, line: str, bare_listing: bool) -> None:
        item = _LIST_LINE.match(line)
        if item is None and bare_listing:
            item = _LIST_LINE.match(f"* {line}")
        self.begun = self.begun or bool(_SLOT.sub("", line).strip())
        if item is None:
            self.words.append(line)
            return
        self.end_paragraph()
        self._list_line(item[1], item[2])


def _under(line: _Unit, root: _Unit) -> bool:
    """Whether a list line is nested under `root`: deeper, or indented below a `*` or `#` item."""
    if line.kind not in _RUN:
        return False
    indented = not line.marks.strip(":")
    return len(line.marks) > len(root.marks) or (indented and bool(root.marks.strip(":")))


def _indented(lines: list[_Unit]) -> str:
    """The lines of one tree, two spaces further in for each level below the first. A line is one
    level below the line it is nested under, however many marks it adds."""
    shown: list[str] = []
    # The lines above that a later one can be under, as (marks, level), each less deep than the
    # next: any line may hold an indented one, only a `*` or `#` line may hold an item.
    lines_above: list[tuple[int, int]] = []
    items_above: list[tuple[int, int]] = []
    for line in lines:
        if not line.text:
            continue
        marks = line.marks
        indented = not marks.strip(":")
        for stack in (lines_above,) if indented else (lines_above, items_above):
            while stack and stack[-1][0] >= len(marks):
                stack.pop()
        above = lines_above if indented else items_above
        # An indented line with nothing less deep above it is still under an item no deeper.
        under_first = indented and bool(items_above) and items_above[0][0] <= len(marks)
        level = above[-1][1] + 1 if above else int(under_first)
        lines_above.append((len(marks), level))
        if not indented:
            items_above.append((len(marks), level))
        bare = marks.endswith(":") or (line is lines[0] and line.kind == "listing")
        text = line.text if bare else f"• {line.text}"
        pad = "  " * level
        shown.append(pad + text.replace("\n", "\n" + pad))
    return "\n".join(shown)


def _tree(lines: list[_Unit], hidden: bool) -> _Unit:
    """A list line and all nested under it, as one unit."""
    root = lines[0]
    if len(lines) == 1 and root.kind != "item":
        return root
    unreadable = hidden or any(line.text is None for line in lines)
    return replace(
        root,
        kind="listing" if root.kind == "listing" else "item",
        text=None if unreadable else _indented(lines),
        introduces=lines[-1].introduces,
        led=any(line.introduces for line in lines),
    )


def _trees(units: list[_Unit]) -> list[_Unit]:
    """The units with each list item and all nested under it as one."""
    found: list[_Unit] = []
    at = 0
    while at < len(units):
        root = units[at]
        at += 1
        if root.kind not in _RUN:
            found.append(root)
            continue
        lines, hidden = [root], False
        while True:
            ahead = at
            while ahead < len(units) and units[ahead].kind in _HIDDEN | {"break"}:
                ahead += 1
            if ahead == len(units) or not _under(units[ahead], root):
                break
            hidden = hidden or any(u.kind in _HIDDEN for u in units[at:ahead])
            lines.append(units[ahead])
            at = ahead + 1
        found.append(_tree(lines, hidden))
    return found


def _orphan(unit: _Unit) -> bool:
    """Whether a tree starts nested, with no item on the page to be stored with."""
    return unit.kind in _RUN and len(unit.marks.lstrip(":")) > 1


class _Passages:
    """Units put together into passages, within the limits of one page."""

    def __init__(self) -> None:
        self.found: list[tuple[str, str, str]] = []
        self.stored = 0
        self.run: list[_Unit] = []  # list items waiting to be packed

    def add(self, unit: _Unit, text: str) -> None:
        if not any(c.isalnum() for c in text):
            return
        self.found.append((unit.section, unit.heading, text))
        self.stored += len(unit.section) + len(unit.heading) + len(text)
        if len(self.found) > MAX_PASSAGES or self.stored > MAX_STORED:
            raise PageUnusable("too much to store")

    def flush(self) -> None:
        if self.run:
            for part in _packed([u.text for u in self.run if u.text], "\n"):
                self.add(self.run[0], part)
            self.run = []

    def alone(self, unit: _Unit) -> None:
        """A unit that no introduction governs."""
        if _orphan(unit):
            self.flush()
            return
        if unit.kind == "item" and unit.text and len(unit.text) <= MAX_PASSAGE:
            self.run.append(unit)
            return
        self.flush()  # never pack across a gap
        if unit.text is None:
            return
        if unit.kind in ("paragraph", "indented"):
            for part in _paragraph(unit.text):
                self.add(unit, part)
        elif unit.kind == "listing" and "\n" in unit.text and len(unit.text) <= MAX_PASSAGE:
            self.add(unit, unit.text)  # a name alone says nothing

    def together(self, block: list[_Unit]) -> None:
        """An introduction and what it governs: all of it, or nothing."""
        self.flush()
        if len(block) < 2 or _orphan(block[0]) or any(u.text is None for u in block):
            return
        whole = block[0].text or ""
        for before, unit in itertools.pairwise(block):
            apart = before.kind == unit.kind == "listing"  # two places
            whole += ("\n\n" if apart else "\n") + (unit.text or "")
        if len(whole) <= MAX_PASSAGE:
            self.add(block[0], whole)


def _governed(units: list[_Unit], at: int) -> tuple[list[_Unit], int]:
    """The unit at `at` with all that belongs with it, and where to read on."""
    block = [units[at]]
    at += 1
    hidden: list[_Unit] = []  # met, and not yet followed by more of the block
    running = False  # the block has reached a run of list lines
    while at < len(units) and units[at].kind != "end":
        unit = units[at]
        if unit.kind in _HIDDEN:
            hidden.append(unit)
        elif unit.kind != "break":
            if block[-1].introduces:
                # A table may be what was introduced: a paragraph introducing its own is apart.
                table = bool(hidden) and hidden[-1].kind == "table"
                if table and unit.kind == "paragraph" and unit.introduces:
                    break
            elif not (running and unit.kind in _RUN):
                break
            block += [*hidden, unit]
            hidden = []
            running = unit.kind in _RUN
        at += 1
    # Right after a colon, or a note right after the block: it belongs to it.
    if block[-1].introduces or any(u.kind in _QUALIFYING for u in hidden):
        block += hidden
    return block, at


def split(wikitext: str) -> list[tuple[str, str, str]]:
    """The guide's passages in page order, as (section, heading, text). The opening text before
    the first heading has an empty section and heading. Raises `PageUnusable` when the page would
    store more than a guide may."""
    taken: list[str] = []
    text = _without_media(_take_templates(_strip_elements(wikitext), taken))
    reader = _Reader(taken)
    for line in _without_tables(text.split("\n")):
        reader.line(line)
    reader.end("end")
    units = _trees(reader.units)
    passages = _Passages()
    at = 0
    while at < len(units):
        unit = units[at]
        if unit.led:
            block, at = _governed(units, at)
            if len(block) > 1 or unit.introduces:
                passages.together(block)
            else:
                passages.alone(unit)  # its introduction is inside it
            continue
        passages.alone(unit)
        at += 1
    passages.flush()
    return passages.found
