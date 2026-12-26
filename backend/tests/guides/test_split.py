"""Tests for turning a guide's wikitext into passages (app.guides.split), issue #436.

Expected failure before the module exists: `app.guides.split` cannot be imported.

A passage is quoted to travellers word for word, so the rule throughout: what Layover cannot show
as a reader of the page sees it is left out, never patched. The renderings of templates used here
were checked against en.wikivoyage.org's own parser (`action=parse`) on 25 Dec 2026: `{{EUR|65}}`
shows "€65", `{{MAD|20}}` "20 dirham", `{{EUR|80|90}}` only "€80", `{{EUR|}}` "€1", and
`{{station|Anagnina|A}}` shows the line letter as an icon.
"""

from __future__ import annotations

import sys
import time
from types import FrameType
from typing import Any

import pytest

from app.guides.split import MAX_PASSAGE, MAX_PASSAGES, PageUnusable, split


def texts(wikitext: str) -> list[str]:
    return [text for _, _, text in split(wikitext)]


def test_split_follows_headings_then_paragraphs() -> None:
    wikitext = (
        "Lisbon is the capital.\n\n==Get in==\nBy air.\n\n===By train===\nFrom Porto.\n"
        "Trains run daily.\n\nAnother paragraph.\n\n==Eat==\nFish."
    )
    assert split(wikitext) == [
        ("", "", "Lisbon is the capital."),
        ("Get in", "Get in", "By air."),
        ("Get in", "By train", "From Porto. Trains run daily."),
        ("Get in", "By train", "Another paragraph."),
        ("Eat", "Eat", "Fish."),
    ]


def test_split_reads_links_bold_and_entities_as_a_reader_does() -> None:
    wikitext = (
        "'''Lisbon''' (''Lisboa'') has [[Baixa]]s, [[Lisbon/Alfama|Alfama]] and "
        "[http://example.org its&nbsp;port].<ref>A source.</ref><!-- hidden -->"
    )
    assert texts(wikitext) == ["Lisbon (Lisboa) has Baixas, Alfama and its port."]


def test_split_removes_pictures_banners_and_tables() -> None:
    wikitext = (
        "{{pagebanner|Banner.jpg}}\n[[File:A.jpg|thumb|A [[tram]].]]\nTrams run.\n\n"
        '{| class="wikitable"\n|-\n| 5 || 6\n|}\n\n{{climate chart\n|Lisbon\n|1|2|3\n}}\n'
        "[[Category:Cities]]\n[[de:Lissabon]]"
    )
    assert texts(wikitext) == ["Trams run."]


def test_split_shows_a_price_template_as_the_page_does() -> None:
    wikitext = "A ticket is {{EUR|2.50}}, a tour {{GBP|10-15}} and a tea {{MAD|20}}."
    assert texts(wikitext) == ["A ticket is €2.50, a tour £10-15 and a tea 20 dirham."]


@pytest.mark.parametrize(
    "unreadable",
    [
        "It is {{km|15}} away.",  # the page adds miles: Layover does no arithmetic
        "Take {{station|Anagnina|A}} there.",  # the line is an icon
        "A pass is {{EUR|80|90}}.",
        "A pass is {{EUR|}}.",
        "Then came the {{unheard of}} king.",
        "An area of 10<sup>6</sup> people.",
        "It costs <s>5</s> 8.",
        "A half-open {{ template.",
        "Look for the [[File:Metro.svg|20px]] sign.",
        "Book at [http://example.org] only.",
    ],
)
def test_split_leaves_out_a_paragraph_it_cannot_show_whole(unreadable: str) -> None:
    assert texts(f"Before.\n\n{unreadable}\n\nAfter.") == ["Before.", "After."]


def test_split_drops_a_footnote_link_after_a_sentence() -> None:
    assert texts("It is open. [http://example.org]") == ["It is open."]


def test_split_shows_a_listing_as_plain_text_without_phone_or_email() -> None:
    wikitext = (
        "==Eat==\n* {{eat\n| name=[[Time Out Market]] | alt=Mercado | url=http://example.org\n"
        "| address=Av. 24 de Julho | directions=by the river | phone=+351 1 | email=a@b.c\n"
        "| lat=38.7 | long=-9.1 | hours=10:00-00:00 | price={{EUR|10}}\n"
        "| content=Many stalls.\n}}"
    )
    assert split(wikitext) == [
        (
            "Eat",
            "Eat",
            "Time Out Market (Mercado)\nAv. 24 de Julho (by the river)\n10:00-00:00\n"
            "Many stalls.\n€10",
        )
    ]


def test_split_leaves_out_a_listing_with_a_part_it_cannot_read() -> None:
    wikitext = (
        "* {{see|name=Castle|content=A climb of {{m|110}}.}}\n* {{see|name=Tower|content=Old.}}\n"
        "* {{see|name=Name only}}\n* Try {{see|name=Late|content=Text before the listing.}}"
    )
    assert texts(wikitext) == ["Tower\nOld."]


def test_split_keeps_a_list_together_with_the_words_that_introduce_it() -> None:
    wikitext = "Do not drink from:\n\n* rivers\n** even clear ones\n* fountains\n\nEnjoy."
    assert texts(wikitext) == [
        "Do not drink from:\n• rivers\n  • even clear ones\n• fountains",
        "Enjoy.",
    ]


def test_split_leaves_out_an_introduced_list_when_one_item_cannot_be_read() -> None:
    assert texts("Avoid:\n* rivers\n* {{unheard of}} taps\n\nEnjoy.") == ["Enjoy."]


def test_split_leaves_out_only_the_unreadable_item_of_a_list_with_no_introduction() -> None:
    wikitext = "* one\n* {{unheard of}} two\n** under two\n* three"
    assert texts(wikitext) == ["• one", "• three"]


def test_split_leaves_out_an_introduction_to_something_it_cannot_show() -> None:
    wikitext = "Prices are:\n{|\n|5\n|}\n\nThe best places:\n* {{see|name=A|content=B.}}"
    assert texts(wikitext) == ["The best places:\nA\nB."]


@pytest.mark.parametrize("table", ["{|\n|5\n|}", "<table><tr><td>5</td></tr></table>"])
def test_split_never_moves_an_introduction_past_a_table(table: str) -> None:
    wikitext = f"Prices are:\n{table}\n\n* rivers\n\n==Next==\nAfter."

    assert texts(wikitext) == ["After."]


def sentence(n: int, length: int = 100) -> str:
    """A sentence of exactly `length` characters that starts with a capital and ends with a dot."""
    start = f"Number {n} "
    return start + "x" * (length - len(start) - 1) + "."


def test_split_cuts_a_long_paragraph_only_between_sentences() -> None:
    """Working: 25 sentences of 100 characters, joined by a space. Eleven are 11*100 + 10 = 1110;
    twelve would be 1211, over 1200. So 11, 11 and 3."""
    sentences = [sentence(n) for n in range(25)]
    assert texts(" ".join(sentences)) == [
        " ".join(sentences[:11]),
        " ".join(sentences[11:22]),
        " ".join(sentences[22:]),
    ]


def test_split_does_not_cut_after_a_short_form() -> None:
    """Working: 1100 characters, then one sentence of over 100 characters holding "St. ", "e.g. ",
    "Dr. " and "J. ". No cut may fall inside it, so it moves whole to the second passage."""
    first = sentence(0, 1100)
    second = f"See St. George and e.g. Belem with Dr. Silva and J. Santos {'y' * 60}."
    assert texts(f"{first} {second}") == [first, second]


def test_split_leaves_out_a_paragraph_with_a_sentence_longer_than_a_passage() -> None:
    long = sentence(1, MAX_PASSAGE + 1)
    assert texts(f"Short. {long}\n\nKept.") == ["Kept."]
    assert texts(sentence(1, MAX_PASSAGE)) == [sentence(1, MAX_PASSAGE)]


def test_split_stores_no_markup() -> None:
    wikitext = 'A <span style="x">b</span><br />c &lt;script&gt;.\n\nPlain <small>d</small><br>e.'
    assert texts(wikitext) == ["Plain d e."]


@pytest.mark.parametrize(
    "hostile",
    [
        "{{" * 100_000,
        "[[" * 100_000,
        "<!--" * 100_000,
        "<ref>" * 100_000,
        "[//a " * 100_000,
        "==" + " " * 200_000 + "x",
        "{|\n" * 50_000,
        "{{a|" * 3_000 + "}}" * 3_000,
        "<" + "a" * 100_000,
        "[//a" + " " * 100_000,
        "." * 100_000,
        "w [//a] " * 40_000,
        "w [[File:a]] " * 40_000,
    ],
)
def test_split_stays_quick_on_a_page_built_to_slow_it(hostile: str) -> None:
    """Anyone can edit a guide. The limit is wall-clock time, generous for a slow machine: a
    quadratic pass over these inputs takes minutes."""
    started = time.monotonic()
    split(hostile)
    assert time.monotonic() - started < 5


def _steps(wikitext: str) -> int:
    """The work `split` does in its own module: lines run and calls made, generators' too. A count,
    so it is the same on a busy or a slow machine."""
    path = split.__code__.co_filename
    count = 0

    def tracer(frame: FrameType, event: str, arg: object) -> Any:
        nonlocal count
        if frame.f_code.co_filename != path:
            return None
        count += 1
        return tracer

    before = sys.gettrace()
    sys.settrace(tracer)
    try:
        split(wikitext)
    finally:
        sys.settrace(before)
    return count


@pytest.mark.parametrize(
    "lines",
    [
        "{{x}}\n",
        "\n",
        "[[File:A.jpg|thumb|A tram.]]\n",
        "{{x}}\n''Not to be confused with Porto.''\n",
    ],
    ids=["templates", "blank lines", "pictures", "italic lines between templates"],
)
def test_split_does_work_in_step_with_the_length_of_a_page(lines: str) -> None:
    """Working: four times the lines is about four times the work when each line is read once, and
    about sixteen when each line rereads those before it. 8 is between the two."""
    assert _steps(lines * 2000) < 8 * _steps(lines * 500)


# An introduction and all it governs stay together, or none of it is stored.


@pytest.mark.parametrize(
    ("wikitext", "expected"),
    [
        ("Do not drink from:\n:* rivers", ["Do not drink from:\n• rivers"]),
        ("Do not drink from:\n:# rivers\n:# wells", ["Do not drink from:\n• rivers\n• wells"]),
        ("Avoid these at night:\n: The docks.", ["Avoid these at night:\nThe docks."]),
        (
            "These places have closed:\n\nThe old zoo and the pier.",
            ["These places have closed:\nThe old zoo and the pier."],
        ),
        (
            "The following hotels have closed:\n* {{sleep|name=A|content=Old.}}\n"
            "{{sleep|name=B|content=Older.}}",
            ["The following hotels have closed:\nA\nOld.\n\nB\nOlder."],
        ),
        (
            "Never do these:\n* swim\n\n* dive\n[[File:A.jpg|thumb|A]]\n\n* jump",
            ["Never do these:\n• swim\n• dive\n• jump"],
        ),
        ("Never do these:\n{{mapframe}}\n\n* swim", ["Never do these:\n• swim"]),
        ("First:\n\nThen these:\n* swim", ["First:\nThen these:\n• swim"]),
        ("* Old rules:\n* swim\n* dive", ["• Old rules:\n• swim\n• dive"]),
    ],
)
def test_split_keeps_an_introduction_with_all_it_governs(
    wikitext: str, expected: list[str]
) -> None:
    assert texts(wikitext) == expected
    assert texts(f"{wikitext}\n\n==Next==\nAfter.") == [*expected, "After."]


@pytest.mark.parametrize(
    "wikitext",
    [
        "Do not drink from:\n:* rivers\n:* {{unheard of}}",
        "Avoid these at night:\n: The {{unheard of}} docks.",
        "These places have closed:\n\nThe {{unheard of}} zoo.",
        "These {{unheard of}} places have closed:\n\nThe zoo.",
        "The following hotels have closed:\n* {{sleep|name=A|content={{km|1}}}}\n"
        "* {{sleep|name=B|content=Older.}}",
        "Never do these:\n* swim\n\n* {{unheard of}}",
        "Never do these:\n{{warningbox|Sharks}}\n* swim",
        "Never do these:\n{|\n|5\n|}",
        "Never do these:\n* " + "x" * 700 + "\n\n* " + "y" * 700,
    ],
)
def test_split_stores_none_of_an_introduction_it_cannot_keep_whole(wikitext: str) -> None:
    assert texts(f"{wikitext}\n\n==Next==\nAfter.") == ["After."]


def test_split_ends_what_an_introduction_governs_after_one_paragraph_or_one_run() -> None:
    assert texts("Note:\n\nOne.\n\nTwo.") == ["Note:\nOne.", "Two."]
    assert texts("Note:\n* a\n\nTwo.\n\n* b") == ["Note:\n• a", "Two.", "• b"]


@pytest.mark.parametrize("ending", ["==Next==", "===Sub===", "----"])
def test_split_ends_an_introduction_at_a_heading_or_a_rule(ending: str) -> None:
    assert texts(f"Never:\n{ending}\n* swim") == ["• swim"]


# Limits.


def test_split_reads_a_heading_over_200_characters_as_unreadable() -> None:
    at_limit, over = "H" * 200, "H" * 201
    assert split(f"=={at_limit}==\nText.") == [(at_limit, at_limit, "Text.")]
    assert split(f"=={over}==\nText.") == [("", "", "Text.")]
    assert split(f"==Eat==\n==={over}===\nText.") == [("Eat", "Eat", "Text.")]


@pytest.mark.parametrize(
    "heading", ["<script>alert(1)</script>", "It is {{km|5}} away", "A [[ bracket"]
)
def test_split_never_keeps_raw_markup_in_a_heading(heading: str) -> None:
    assert split(f"=={heading}==\nText.") == [("", "", "Text.")]
    assert split(f"==Eat==\n==={heading}===\nText.") == [("Eat", "Eat", "Text.")]


def test_split_refuses_a_page_with_over_2000_passages() -> None:
    assert len(split("\n\n".join("One." for _ in range(MAX_PASSAGES)))) == MAX_PASSAGES
    with pytest.raises(PageUnusable):
        split("\n\n".join("One." for _ in range(MAX_PASSAGES + 1)))


def test_split_refuses_a_page_with_too_much_text_to_store() -> None:
    # Working: a paragraph of 1,200 characters under a heading of 200 stores 200 (section) +
    # 200 (heading) + 1,200 = 1,600 characters. 375 of them are 600,000, the limit.
    heading = "H" * 200
    paragraph = "x" * 1200
    assert len(split(f"=={heading}==\n" + f"{paragraph}\n\n" * 375)) == 375
    with pytest.raises(PageUnusable):
        split(f"=={heading}==\n" + f"{paragraph}\n\n" * 376)


# Words.


@pytest.mark.parametrize(
    ("wikitext", "expected"),
    [
        ("Write to [mailto:info@example.org the office].", "Write to the office."),
        ("Ring [tel:+39-06-1234 the desk] today.", "Ring the desk today."),
        ("See {{marker|type=see|name=Castle|alt=Castelo}}.", "See Castle (Castelo)."),
        ("Try '''Juvenia''''s stadium.", "Try Juvenia's stadium."),
        ("The ''''Ox'''' inn.", "The 'Ox' inn."),
    ],
)
def test_split_keeps_the_words_a_reader_sees(wikitext: str, expected: str) -> None:
    assert texts(wikitext) == [expected]


@pytest.mark.parametrize(
    "unreadable",
    [
        "Write to [mailto:info@example.org].",
        "Write to [mailto:info@example.org info@example.org].",
        "Write to mailto:info@example.org today.",
        "Ring [tel:+39061234] today.",
        "Ring [tel:+39061234 +39 06 1234] today.",
        "Look for the\n[[File:Metro.svg|20px]]\nsign.",
        "Look for the\n[[File:Metro.svg|20px]] sign.",
        'Seen <span style="display:none">not this</span> here.',
    ],
)
def test_split_leaves_out_an_address_or_a_broken_sentence(unreadable: str) -> None:
    assert texts(f"Before.\n\n{unreadable}\n\nAfter.") == ["Before.", "After."]


def test_split_keeps_a_sentence_whole_around_a_framed_picture() -> None:
    assert texts("Trams climb the\n[[File:A.jpg|thumb|A tram]]\nsteep hills.") == [
        "Trams climb the steep hills."
    ]
    assert texts("One.\n[[File:A.jpg]]\nTwo.") == ["One.", "Two."]


@pytest.mark.parametrize(
    "introduction",
    [
        "These have closed:<sup>1</sup>",
        "These have closed:{{unknown}}",
        "The following have closed: [http://x.org]",
        "<b>These have closed {{unknown}}:</b>",
        "These have closed:[[File:A.svg|20px]] ''{{unknown}}''.",
        "* {{see|name=Ritz|content=These have closed:{{unknown}}}}",
    ],
)
def test_split_keeps_an_introduction_that_has_something_unreadable_after_its_colon(
    introduction: str,
) -> None:
    assert texts(f"{introduction}\n* Ritz\n\n==Next==\nAfter.") == ["After."]


def test_split_looks_for_a_colon_quickly_behind_a_long_tail() -> None:
    started = time.monotonic()
    split("Closed:" + "<b>{{x}} " * 40_000 + "\n* Ritz")
    assert time.monotonic() - started < 5


# What a reader sees and Layover cannot show: none of what an introduction governs may skip it.
HIDDEN = {
    "box": "{{warningbox|North beach is closed.}}",
    "box and a break tag": "{{warningbox|North beach is closed.}}<br>",
    "table": "{|\n| North beach is closed.\n|}",
    "HTML table": "<table><tr><td>North beach is closed.</td></tr></table>",
    "unknown block template": "{{closure notice|North beach is closed.}}",
    "unknown template in a div": "<div>\n{{closure notice|North beach}}\n</div>",
}
SUITABLE = "These beaches are suitable for swimming:"
NORTH, SOUTH = "* North beach", "* South beach"
AFTER = "\n\n==Next==\nAfter."
EATERIES = (
    "* {{eat|name=Ana|content=Good fish.}}",
    "* {{eat|name=Bela|content=Good soup.}}",
)


@pytest.mark.parametrize("hidden", HIDDEN.values(), ids=HIDDEN.keys())
@pytest.mark.parametrize(
    "lines",
    [
        [SUITABLE, NORTH, "@", SOUTH],
        [SUITABLE, NORTH, "", "@", "", SOUTH],
        [SUITABLE, "@", "North beach is lovely."],
        [SUITABLE, "", "@", "", "North beach is lovely."],
        ["* Swimming:", "@", "North beach is lovely."],
        [SUITABLE, "* Sandy ones:", "@", "North beach is lovely."],
        [SUITABLE, EATERIES[0], "@", EATERIES[1]],
    ],
    ids=[
        "between items",
        "between items, blank lines",
        "before a paragraph",
        "before a paragraph, blank lines",
        "after an item that introduces",
        "after a later item that introduces",
        "between listings",
    ],
)
def test_split_stores_nothing_of_a_block_with_something_hidden_in_it(
    lines: list[str], hidden: str
) -> None:
    wikitext = "\n".join(hidden if line == "@" else line for line in lines)

    assert texts(wikitext + AFTER) == ["After."]


@pytest.mark.parametrize("hidden", HIDDEN.values(), ids=HIDDEN.keys())
def test_split_does_not_join_list_items_across_something_hidden(hidden: str) -> None:
    assert texts(f"{NORTH}\n{hidden}\n{SOUTH}") == ["• North beach", "• South beach"]


@pytest.mark.parametrize(
    "passed_over",
    [
        "[[File:A.jpg|thumb|A beach.]]",
        "<gallery>\nFile:A.jpg|A beach.\n</gallery>",
        "{{mapframe|1|2}}",
        "{{pagebanner|A.jpg}}",
        "{{see also|Beaches}}",
        "<!-- a note to editors -->",
        "{{clear}}",
    ],
)
def test_split_passes_over_what_a_reader_loses_nothing_by(passed_over: str) -> None:
    wikitext = f"{SUITABLE}\n{NORTH}\n{passed_over}\n{SOUTH}"

    assert texts(wikitext) == [f"{SUITABLE}\n• North beach\n• South beach"]


BOX = HIDDEN["box"]
LIST = f"{SUITABLE}\n{NORTH}\n{SOUTH}"
WHOLE = f"{SUITABLE}\n• North beach\n• South beach"


@pytest.mark.parametrize(
    "wikitext",
    [
        f"{LIST}\n{BOX}",
        f"{LIST}\n\n\n{BOX}",
        f"{LIST}\n<!-- note -->\n{BOX}",
        f"{LIST}\n{{{{mapframe}}}}\n[[File:A.jpg|thumb]]\n{BOX}",
        f"{LIST}\n{HIDDEN['box and a break tag']}",
        f"{SUITABLE}\n{EATERIES[0]}\n{BOX}",
        f"{SUITABLE}\n\nNorth beach and South beach.\n{BOX}",
        f"* {SUITABLE}\n** North beach\n{BOX}",
        f"{LIST}\n{{{{infobox|Closed|North beach is closed.}}}}",
        f"{LIST}\n{{{{routebox|a|b}}}}\n{BOX}",
        f"{LIST}\n{HIDDEN['table']}",
        f"{LIST}\n{HIDDEN['HTML table']}",
        f"{LIST}\n{HIDDEN['unknown block template']}",
    ],
    ids=[
        "next line",
        "after blank lines",
        "after a comment",
        "after a map and a picture",
        "with a break tag",
        "after listings",
        "after an introduced paragraph",
        "introduction inside one item",
        "an information box",
        "after a route box",
        "a table",
        "an HTML table",
        "an unreadable template",
    ],
)
def test_split_stores_nothing_of_an_introduced_block_with_a_box_right_after_it(
    wikitext: str,
) -> None:
    assert texts(wikitext + AFTER) == ["After."]


@pytest.mark.parametrize("between", ["==Warnings==", "Lifeguards work in summer."])
def test_split_ends_an_introduced_block_at_a_heading_or_a_paragraph(between: str) -> None:
    assert texts(f"{LIST}\n\n{between}\n\n{BOX}")[0] == WHOLE


@pytest.mark.parametrize(
    ("wikitext", "kept"),
    [
        (f"North beach is lovely.\n{BOX}", ["North beach is lovely."]),
        (f"{NORTH}\n{SOUTH}\n{BOX}", ["• North beach\n• South beach"]),
        (f"{LIST}\n{{{{mapframe}}}}<br>", [WHOLE]),
        (f"{LIST}\n{{{{routebox|image1=A.png|directionl1=W}}}}", [WHOLE]),
        (f"{LIST}\n{{{{regionlist|region1name=East}}}}", [WHOLE]),
    ],
    ids=[
        "a box after a paragraph",
        "a box after a plain list",
        "a map with a break tag",
        "a route box, which is navigation",
        "a list of regions",
    ],
)
def test_split_keeps_what_a_box_cannot_undo(wikitext: str, kept: list[str]) -> None:
    assert texts(wikitext) == kept


def test_split_keeps_the_colon_of_a_line_that_is_only_an_unreadable_template() -> None:
    assert texts(f"{{{{closed beaches}}}}:\n{NORTH}{AFTER}") == ["After."]


@pytest.mark.parametrize(
    ("params", "kept"),
    [
        ("content=Open daily.|content=Closed permanently.", ["Cafe\nClosed permanently."]),
        ("content=Open daily.|content=|price=€5", ["Cafe\n€5"]),
        ("Closed for works.", ["Cafe\nClosed for works."]),
        ("content=Open.|Content=Closed.", ["Cafe\nOpen."]),
        ("content=Open.|lastedit=31/01/2024", []),
        ("content=Open.|url=[[x|content=Closed.", []),
    ],
)
def test_split_reads_a_listing_as_the_page_shows_it(params: str, kept: list[str]) -> None:
    assert texts("* {{eat|name=Cafe|" + params + "}}") == kept


@pytest.mark.parametrize(
    "template",
    ["{{eur|5}}", "{{Usd|5}}", "{{iata|LIS}}", "{{NOWRAP|a}}", "{{MARKER|name=Tower}}"],
)
def test_split_leaves_out_a_template_the_page_does_not_have(template: str) -> None:
    """Each renders on en.wikivoyage.org as a red "Template:..." link."""
    assert texts(f"It is {template} now.") == []


@pytest.mark.parametrize("name", ["EAT", "eAt", "SEE"])
def test_split_does_not_read_a_listing_the_page_does_not_have(name: str) -> None:
    assert texts("* {{" + name + "|name=Cafe|content=Open.}}") == []


def test_split_reads_a_template_whose_first_letter_is_capital_or_small() -> None:
    wikitext = "{{eUR|5}} at {{Lang|pt|Sé}}.\n\n* {{Eat|name=Cafe|content=Good.}}"

    assert texts(wikitext) == ["€5 at Sé.", "Cafe\nGood."]


def test_split_does_not_quote_a_picture_inside_a_listing() -> None:
    picture = "[[File:A.jpg|thumb|300px|A [[train]].]]"
    wikitext = "* {{see|name=Park|content=Rides." + picture + " Fun.}}"

    assert texts(wikitext) == ["Park\nRides. Fun."]


@pytest.mark.parametrize(
    ("wikitext", "passage"),
    [
        ("* Avoid:\n** North\n* Good beach", "• Avoid:\n  • North\n• Good beach"),
        ("* A\n** B\n*** C\n** D", "• A\n  • B\n    • C\n  • D"),
        ("* A\n*** C", "• A\n  • C"),
        ("* A\n: under\n*: also under", "• A\n  under\n  also under"),
        (
            "* Old town\n** {{see|name=Fort|content=Open.}}",
            "• Old town\n  • Fort\n  Open.",
        ),
        ("Beaches:\n** North\n** South", "Beaches:\n• North\n• South"),
        ("* A\n** B\n: C\n*** D", "• A\n  • B\n  C\n    • D"),
    ],
)
def test_split_keeps_each_lines_level(wikitext: str, passage: str) -> None:
    assert texts(wikitext) == [passage]
