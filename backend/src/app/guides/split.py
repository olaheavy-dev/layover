"""A guide's wikitext as passages of plain text, each quoted word for word (issue #436).

One passage is a paragraph, a list (with the paragraph that introduces it, when that ends with a
colon) or a listing (name, address, hours, description, price; never phone or email). A passage is
at most MAX_PASSAGE characters: a longer paragraph is cut between sentences, a longer list between
items, and passages are never joined to each other.

What Layover cannot show as a reader of the page sees it is left out, never patched, so no sentence
is left saying something else:

- a paragraph, list item or listing that holds a template Layover cannot read, an unmatched `{{`
  or `[[`, a picture in the middle of its words, a tag that changes meaning (`<sup>`, `<s>`) or a
  link with no words in the middle of a sentence;
- the whole of an introduced list when one of its items cannot be read;
- a paragraph with a sentence over MAX_PASSAGE, and a listing over it;
- tables, pictures, maps, banners and boxed notes, and an introduction (a last colon) to one.

Every pass over the text is linear or bounded: anyone can edit the page.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from app.sources.wikivoyage_see import template_params

MAX_PASSAGE = 1200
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

# Stands for something that cannot be shown: whatever holds it is left out.
_BAD = "\x01"
# Stands where a table was: it ends what came before, so no introduction moves past it.
_TABLE = "\x02"
_SLOT = re.compile("\x00(\\d+)\x00")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_LIST_LINE = re.compile(r"^([*#;]+)\s*(.*)$")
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


def _cut(text: str, opening: re.Pattern[str], close: str, instead: str) -> str:
    """`text` with each element from `opening` to the next `close` replaced by `instead`."""
    out: list[str] = []
    done = 0
    lowered = text.lower()
    for match in opening.finditer(text):
        if match.start() < done:
            continue
        end = lowered.find(close, match.end())
        if end == -1:
            break  # no later element can close either
        out += [text[done : match.start()], instead]
        done = end + len(close)
    out.append(text[done:])
    return "".join(out)


def _without_comments(text: str) -> str:
    out: list[str] = []
    done = 0
    while (start := text.find("<!--", done)) != -1:
        out.append(text[done:start])
        end = text.find("-->", start + 4)
        if end == -1:
            return "".join(out)  # an unclosed comment hides the rest of the page
        done = end + 3
    out.append(text[done:])
    return "".join(out)


def _strip_elements(text: str) -> str:
    """Comments, footnotes and whole blocks that are not the page's words."""
    text = _without_comments(_CONTROL.sub("", text.replace("\r\n", "\n")))
    text = re.sub(r"<ref\b[^<>]*/>", "", text, flags=re.IGNORECASE)
    text = _cut(text, re.compile(r"<ref\b[^<>]*>", re.IGNORECASE), "</ref>", "")
    for name in ("gallery", "mapframe", "timeline", "table"):
        opening = re.compile(rf"<{name}\b[^<>]*>", re.IGNORECASE)
        text = _cut(text, opening, f"</{name}>", f"\n{_TABLE}\n" if name == "table" else "\n\n")
    for name in ("nowiki", "pre", "math", "syntaxhighlight"):
        opening = re.compile(rf"<{name}\b[^<>]*>", re.IGNORECASE)
        text = _cut(text, opening, f"</{name}>", _BAD)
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


def _words_beside(text: str, at: int, step: int) -> bool:
    """Whether anything but spaces stands from `at` to the line's end in that direction."""
    while 0 <= at < len(text) and text[at] in " \t":
        at += step
    return 0 <= at < len(text) and text[at] != "\n"


def _without_media(text: str) -> str:
    """Pictures and category and language links removed. A small picture between words reads as
    part of the sentence, so its passage is left out."""
    out: list[str] = []
    done = 0
    for start, end in _pairs(text, "[[", "]]"):
        inner = text[start + 2 : end - 2]
        kind = inner.split(":", 1)[0].strip().lower() if ":" in inner else ""
        if kind in ("file", "image"):
            framed = re.search(r"\|\s*(thumb|thumbnail|frame)\b", inner)
            between = _words_beside(text, start - 1, -1) and _words_beside(text, end, 1)
            instead = _BAD if between and not framed else ""
        elif kind == "category" or _INTERLANGUAGE.fullmatch(inner):
            instead = ""
        else:
            continue
        out += [text[done:start], instead]
        done = end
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


def _name(template: str) -> str:
    inner = template[2:-2]
    return " ".join(inner.split("|", 1)[0].replace("_", " ").split()).lower()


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
        shown = template_params(template).get("name", "")
        return (_render(shown, depth + 1) if shown else None) or _BAD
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
    end = len(text.rstrip())  # once: a line can hold thousands of links
    text = _EXTERNAL.sub(lambda m: _external(m, end), text)
    text = _TAG.sub(_tag, text)
    text = re.sub(r"__[A-Z]+__", "", text)
    text = re.sub("'{2,}", "", text)
    if "[[" in text or "]]" in text or _BAD in text:
        return None
    text = html.unescape(text)
    if re.search(r"<[a-zA-Z/!]", text) or _CONTROL.search(text):
        return None  # escaped markup: Layover stores none
    return " ".join(text.split())


def _listing(template: str) -> str | None:
    """A listing's name, address, hours, description and price, a line each, or None."""
    params = template_params(template)
    shown: dict[str, str] = {}
    for key in ("name", "alt", "address", "directions", "hours", "content", "price"):
        value = _render(params.get(key, ""))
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


@dataclass
class _Item:
    """A top-level list item with the items under it."""

    lines: list[tuple[int, str]] = field(default_factory=list)  # (depth, text with slots)


class _Splitter:
    def __init__(self, taken: list[str]) -> None:
        self.taken = taken
        self.found: list[tuple[str, str, str]] = []
        self.section = ""
        self.heading = ""
        self.words: list[str] = []  # the lines of the paragraph being read
        self.items: list[_Item] = []
        self.lead: str | None = None  # a paragraph ending in a colon, waiting for its list

    def _add(self, text: str) -> None:
        if any(c.isalnum() for c in text):
            self.found.append((self.section, self.heading, text))

    def _templates(self, line: str) -> list[str]:
        return [self.taken[int(n)] for n in _SLOT.findall(line)]

    def end_paragraph(self) -> None:
        if not self.words:
            return
        text = _render(" ".join(self.words), taken=self.taken)
        self.words = []
        self.lead = None
        if not text:
            return
        if text.endswith(":"):
            self.lead = text  # shown only with the list it introduces
            return
        for part in _paragraph(text):
            self._add(part)

    def _listed(self, item: _Item) -> str | None:
        """The listing an item is, with any words after it, or None."""
        line = item.lines[0][1]
        slots = [t for t in self._templates(line) if _name(t) in _LISTINGS]
        match = next(m for m in _SLOT.finditer(line) if _name(self.taken[int(m[1])]) in _LISTINGS)
        before = _render(line[: match.start()], taken=self.taken)
        after = _render(line[match.end() :], taken=self.taken)
        if len(slots) != 1 or before is None or before.strip(_PUNCTUATION) or after is None:
            return None
        shown = _listing(slots[0])
        if shown is None:
            return None
        lines = [shown, after if after.strip(_PUNCTUATION) else ""]
        for _, under in item.lines[1:]:
            text = _render(under, taken=self.taken)
            if text is None:
                return None
            lines.append(f"• {text}" if text else "")
        text = "\n".join(part for part in lines if part)
        return text if "\n" in text and len(text) <= MAX_PASSAGE else None

    def _is_listing(self, item: _Item) -> bool:
        return any(_name(t) in _LISTINGS for t in self._templates(item.lines[0][1]))

    def _plain_item(self, item: _Item) -> str | None:
        lines = []
        for _, line in item.lines:
            text = _render(line, taken=self.taken)
            if text is None:
                return None
            if text:
                lines.append(f"• {text}")
        return "\n".join(lines)

    def end_list(self) -> None:
        if not self.items:
            return
        items, self.items = self.items, []
        lead, self.lead = self.lead, None
        if any(self._is_listing(item) for item in items):
            lead = None  # each listing stands on its own
        run: list[str] = []

        def flush() -> None:
            for part in _packed([t for t in run if len(t) <= MAX_PASSAGE], "\n"):
                self._add(part)
            run.clear()

        if lead is not None:
            shown = [self._plain_item(item) for item in items]
            if all(t is not None for t in shown):
                whole = "\n".join([lead, *(t for t in shown if t)])
                if "\n" in whole and len(whole) <= MAX_PASSAGE:
                    self._add(whole)
            return
        for item in items:
            if self._is_listing(item):
                flush()
                listing = self._listed(item)
                if listing is not None:
                    self._add(listing)
                continue
            text = self._plain_item(item)
            if text is None or len(text) > MAX_PASSAGE:
                flush()  # never pack across a gap
            elif text:
                run.append(text)
        flush()

    def end(self) -> None:
        self.end_paragraph()
        self.end_list()

    def line(self, line: str) -> None:
        line = line.strip()
        templates = self._templates(line)
        alone = bool(templates) and not _SLOT.sub("", line).strip()
        if line == _TABLE:
            self.end()
            self.lead = None
            return
        if not line or line.startswith("----"):
            # A blank line ends a paragraph or a list. A lead-in waits for the list after it.
            self.end()
            return
        if line.startswith("==") and line.endswith("=="):
            self.end()
            self.lead = None
            level = len(line) - len(line.lstrip("="))
            title = _SLOT.sub(
                lambda m: "" if _name(self.taken[int(m[1])]) in _INVISIBLE else m[0],
                line.strip("= \t"),
            )
            heading = _render(title, taken=self.taken) or _SLOT.sub("", title).strip() or ""
            if level <= 2:
                self.section = self.heading = heading
            else:
                self.heading = heading or self.section
            return
        if alone and all(_name(t) in _BLOCKS for t in templates):
            self.end()
            self.lead = None
            return
        if alone and all(_name(t) in _INVISIBLE for t in templates):
            return
        item = _LIST_LINE.match(line)
        if item is None and alone and any(_name(t) in _LISTINGS for t in templates):
            item = _LIST_LINE.match(f"* {line}")
        if item is not None:
            self.end_paragraph()
            depth = len(item[1])
            if depth == 1 or not self.items:
                self.items.append(_Item())
            self.items[-1].lines.append((depth, item[2]))
            return
        self.end_list()
        if line.startswith(":"):
            self.end_paragraph()
            line = line.lstrip(":").strip()
        self.words.append(line)


def split(wikitext: str) -> list[tuple[str, str, str]]:
    """The guide's passages in page order, as (section, heading, text). The opening text before
    the first heading has an empty section and heading."""
    taken: list[str] = []
    text = _without_media(_take_templates(_strip_elements(wikitext), taken))
    splitter = _Splitter(taken)
    for line in _without_tables(text.split("\n")):
        splitter.line(line)
    splitter.end()
    return splitter.found
