"""Tests for turning a guide's wikitext into passages (app.guides.split), issue #436.

Expected failure before the module exists: `app.guides.split` cannot be imported.

A passage is quoted to travellers word for word, so the rule throughout: what Layover cannot show
as a reader of the page sees it is left out, never patched. The renderings of templates used here
were checked against en.wikivoyage.org's own parser (`action=parse`) on 25 Dec 2026: `{{EUR|65}}`
shows "€65", `{{MAD|20}}` "20 dirham", `{{EUR|80|90}}` only "€80", `{{EUR|}}` "€1", and
`{{station|Anagnina|A}}` shows the line letter as an icon.
"""

from __future__ import annotations

import time

import pytest

from app.guides.split import MAX_PASSAGE, split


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
        "Do not drink from:\n• rivers\n• even clear ones\n• fountains",
        "Enjoy.",
    ]


def test_split_leaves_out_an_introduced_list_when_one_item_cannot_be_read() -> None:
    assert texts("Avoid:\n* rivers\n* {{unheard of}} taps\n\nEnjoy.") == ["Enjoy."]


def test_split_leaves_out_only_the_unreadable_item_of_a_list_with_no_introduction() -> None:
    wikitext = "* one\n* {{unheard of}} two\n** under two\n* three"
    assert texts(wikitext) == ["• one", "• three"]


def test_split_leaves_out_an_introduction_to_something_it_cannot_show() -> None:
    wikitext = "Prices are:\n{|\n|5\n|}\n\nThe best places:\n* {{see|name=A|content=B.}}"
    assert texts(wikitext) == ["A\nB."]


@pytest.mark.parametrize("table", ["{|\n|5\n|}", "<table><tr><td>5</td></tr></table>"])
def test_split_never_moves_an_introduction_past_a_table(table: str) -> None:
    assert texts(f"Prices are:\n{table}\n\n* rivers") == ["• rivers"]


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
