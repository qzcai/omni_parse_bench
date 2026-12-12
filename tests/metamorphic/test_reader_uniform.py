# ruff: noqa: E501
"""M526: the text-reading types read a page as `present` does (the reader audit, docs/scoring/reader.md, "Who reads how")."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, escaped, every_real_test, more_evidence, of, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import headings as _headings
from omni_parse_bench.scorers.unit_tests.text_claims import _latex_found
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests

# (a fold the reader makes, a gold, a page's way of writing it) on which `present` passes
FOLDS = {
    "arabic yeh and kaf": ("كيف كتاب", "کیف کتاب"),
    "chillu": ("മൺ വൻ", "മണ്‍ വന്‍"),
    "invisible variation selector": ("Total due now", "Total️ due now"),
    "footnote mark": ("Related work here", "Related<sup>1</sup> work here"),
    "wrapped word": ("Introduction to methods", "Introduc- tion to methods"),
}
# the documented differences: `verbatim` reads a flat wrap `develop- ers` and a footnote mark as text
# (verbatim.md, "The comparison")
EXCEPT = {("wrapped word", "verbatim"), ("footnote mark", "verbatim")}


def parse(kind, args, settings=None):
    t = {"id": "a", "test_type": kind, "output_type": "html", "derivation": "authored", "tags": [],
         "args": args, "settings": settings or {}}
    return _tests.parse("p", {"tests": [t]})[0].params


def a(s):
    return {"text": s, "max_diffs": 0}


def verdicts(gold: str, out: str) -> dict[str, bool]:
    def run(kind, params, page):
        return runners.run(kind, params, views.html(page))[0]
    long_gold, long_out = (gold + " . ") * 14, (out + " . ") * 14
    return {
        "present": run("present", parse("present", {"content": a(gold)}), f"<p>{out}</p>"),
        "no_invented_text": run("no_invented_text", parse("no_invented_text", {"content": {"text": long_gold}, "extra": []}), f"<p>{long_out}</p>"),
        "heading_levels": run("heading_levels", parse("heading_levels", {"headings": [a(gold), a("Second heading")]}, {"depths": [0, 1]}),
                              f"<h1>{out}</h1><h2>Second heading</h2>"),
        "list_markers": run("list_markers", parse("list_markers", {"items": [a(gold), a("second item")]}),
                            f"<ol><li>{out}</li><li>second item</li></ol>"),
        "blank_field": run("present", parse("present", {"content": a(gold + " :")}, {"blank_after": True}),
                           f"<table><tr><td>{out} :</td><td></td></tr></table>"),
        "table_cell": run("table_cell", parse("table_cell", {"cell": a("X"), "section": a(gold)}),
                          f"<table><tr><td colspan=2>{out}</td></tr><tr><td>X</td><td>2</td></tr></table>"),
        "verbatim": run("verbatim", parse("verbatim", {"start": a("ZZSTART"), "content": a(gold), "end": a("ZZEND")}),
                        f"<p>ZZSTART {out} ZZEND</p>"),
    }


@relation(HOLDS, domain="5 folds the reader makes (Arabic yeh and kaf, chillu, a variation selector, a footnote mark, a wrapped word) on a gold and a page `present` finds alike, read by 6 other text-reading types", pool=None)
@given(st.sampled_from(sorted(FOLDS)))
def test_a_text_reading_type_reads_a_page_as_present_does(fold):
    """On a gold and a page that `present` finds alike by a fold of the reader, `no_invented_text`, `heading_levels`, `list_markers`, a `blank_field` label in a table cell, a `table_cell` section and `verbatim` pass too (but for the documented flat wrap of `verbatim`). [M526]
    Why it matters for a score: a type that reads a fold less than `present` fails a faithful page (reader.md, "Who reads how")."""
    gold, out = FOLDS[fold]
    got = verdicts(gold, out)
    assert got["present"], fold
    assert {k for k, v in got.items() if not v and (fold, k) not in EXCEPT} == set(), (fold, got)
    for kind, ok in got.items():
        if (fold, kind) in EXCEPT:
            assert not ok, (fold, kind)


@relation(HOLDS, domain="a struck entry written 3 ways (`<s>`, `<del>`, strike-overlay letters) beside a blank field's label and in a verbatim region", pool=None)
@given(st.sampled_from(["<s>done</s>", "<del>done</del>", "d̶o̶n̶e̶"]))
def test_a_short_struck_run_is_no_value_for_a_blank_field_and_no_text_for_a_verbatim_region(struck):
    """A struck run of at most two words and 20 characters, written as an element or as overlay letters, is read as no text by `present`, a `blank_field` and `verbatim`, and a longer one stays text for each. [M527]
    Why it matters for a score: a crossed-out entry is no value, whatever the page's way of crossing it out (law `struck_is_optional`, reader.md)."""
    def blank(page):
        return runners.run("present", parse("present", {"content": a("Name :")}, {"blank_after": True}), views.html(page))[0]

    def region(page):
        return runners.run("verbatim", parse("verbatim", {"start": a("ZZSTART"), "content": a("Smith"), "end": a("ZZEND")}), views.html(page))[0]

    assert blank(f"<p>Name : {struck}</p>")
    assert region(f"<p>ZZSTART Smith{struck} ZZEND</p>")      # glued to the word
    long = "<s>a crossed out entry that is long</s>"
    assert not blank(f"<p>Name : {long}</p>") and not region(f"<p>ZZSTART Smith{long} ZZEND</p>")


def _heading_vs_present(text: str, page_text: str) -> tuple[bool, bool]:
    page = f"<h1>{page_text}</h1>"
    heading = runners.run("heading_levels", _headings.HeadingLevels((text,), (0,)), views.html(page))[0]
    present = runners.run("present", parse("present", {"content": a(text)}), views.html(page))[0]
    return heading, present


@relation(HOLDS, domain="5 gold headings and 5 ways a page writes one (as is, a footnote mark after the first word, after the last, a star, a trailing figure), each with and without a line break for a blank, heading_levels and present on a page of that heading alone", pool=None)
@given(st.sampled_from(["Related work here", "Introduction to methods", "Total due now", "Models of 10 kg", "Methods and results"]),
       st.sampled_from(["{}", "{0}<sup>1</sup>{1}", "{}<sup>1</sup>", "{}<sup>*</sup>", "{}\u00b2"]))
def test_a_headings_text_is_found_as_present_finds_it(gold, shape):
    """On a page that holds one heading and nothing else, `heading_levels` passes the heading's text exactly where `present` finds it (both directions). [M528]
    Why it matters for a score: a heading read otherwise than the chain reads it fails a faithful page, or passes an unfaithful one (reader.md, "Who reads how")."""
    words = gold.split(" ")
    written = {"{}": gold, "{0}<sup>1</sup>{1}": f"{words[0]}<sup>1</sup> {' '.join(words[1:])}",
               "{}<sup>1</sup>": gold + "<sup>1</sup>", "{}<sup>*</sup>": gold + "<sup>*</sup>",
               "{}\u00b2": gold + "\u00b2"}[shape]
    for page_text in (written, written.replace(" ", "<br>", 1)):
        heading, present = _heading_vs_present(gold, page_text)
        assert heading == present, (gold, page_text, heading, present)


@every_real_test("heading tests", note="each heading text on a page holding it alone, as is, with a mark, with a line break")
def test_every_real_heading_text_is_found_as_present_finds_it():
    """Every real `heading_levels` text, written on a page of that heading alone as is, with a footnote mark after its first word, and with a line break for its first blank, passes `heading_levels` exactly where `present` passes. [M528]
    Why it matters for a score: as for M528, over the dataset's own headings."""
    seen = 0
    for t in of(_headings.HeadingLevels):
        for h in t.params.headings:
            words = h.split(" ")
            for page_text in (escaped(h), escaped(h) + "<sup>1</sup>",
                              (escaped(words[0]) + "<sup>1</sup> " + escaped(" ".join(words[1:]))) if len(words) > 1 else escaped(h),
                              escaped(h).replace(" ", "<br>", 1)):
                heading, present = _heading_vs_present(h, page_text)
                assert heading == present, (t.id, h, page_text, heading, present)
                seen += 1
    assert seen, "no real heading test: the check is empty"


def _real_output_headings(root: str, limit: int = 3000) -> list[str]:
    """The html of the headings (`<h1>`..`<h6>`) of saved outputs: every `*.json` under `root` holding
    `{"pages": [{"html": ...}]}`, the first `limit` headings."""
    import json
    from pathlib import Path

    out: list[str] = []
    for path in sorted(Path(root).rglob("*.json")):
        try:
            pages = json.loads(path.read_text(encoding="utf-8")).get("pages", [])
        except (ValueError, AttributeError, OSError):
            continue
        for page in pages if isinstance(pages, list) else []:
            html = page.get("html") if isinstance(page, dict) else None
            if isinstance(html, str):
                out += [frag for _, _, frag in _headings.read_html(html)]
        if len(out) >= limit:
            break
    return out[:limit]


@more_evidence()
def test_every_heading_of_a_real_output_is_found_as_present_finds_it():
    """Set `OPB_OUTPUTS` to a folder of saved outputs (`*.json` with `{"pages": [{"html": ...}]}`): each of their headings, its own visible text as the gold, passes `heading_levels` exactly where `present` passes on a page of that heading alone. [M528]
    Why it matters for a score: the same promise as M528, over what systems write (footnote marks, wrapped words, math, struck text inside real headings), not only pages built from the gold."""
    import os

    import pytest
    from bs4 import BeautifulSoup

    root = os.environ.get("OPB_OUTPUTS")
    if not root:
        pytest.skip("needs saved outputs: set OPB_OUTPUTS to a folder of them")
    seen = 0
    for frag in _real_output_headings(root):
        element = BeautifulSoup(frag, "html.parser").find()
        # a heading read from its first characters of text (`headings.MAX_FRAGMENT`) comes as escaped text
        inner = element.decode_contents() if element is not None and _headings._H.fullmatch(element.name) else frag
        gold = " ".join(BeautifulSoup(inner, "html.parser").get_text("").split())
        if not gold:
            continue
        try:
            heading, present = _heading_vs_present(gold, inner)
        except ValueError:      # a gold that folds to nothing (`---`): `present` refuses to load it
            continue
        assert heading == present, (gold, frag, heading, present)
        seen += 1
    assert seen, "no heading in OPB_OUTPUTS: the check is empty"


@relation(HOLDS, domain="3 words, 3 figures, a gold with the figure raised, as a digit, or left out; present and verbatim on a page with the figure raised and glued", pool=None)
@given(st.sampled_from(["R", "Leng", "m"]), st.sampled_from(["1", "2", "12"]))
def test_verbatim_reads_a_glued_raised_figure_as_present_does(word, figure):
    """On a page `A word<sup>figure</sup> B`, `verbatim` passes a content that writes the figure raised or as a digit exactly as `present` does, and fails a content that leaves it out (the figure is content in a region, a free mark in `present`). [M529]
    Why it matters for a score: the same word is one reading in both types, except where the law says a region holds every character (verbatim.md, "The comparison")."""
    raised = word + figure.translate(str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"))
    page = f"<p>A {word}<sup>{figure}</sup> B</p>"

    def region(content):
        return runners.run("verbatim", parse("verbatim", {"start": a("A"), "end": a("B"), "content": a(content)}),
                           views.html(page))[0]

    def present(content):
        return runners.run("present", parse("present", {"content": a(content)}), views.html(page))[0]

    for content in (raised, word + figure):
        assert region(content) and present(content), (page, content)
    assert not region(word), (page, word)


@relation(HOLDS, domain="3 equations, 7 arithmetic operators, 2 operands: the equation alone, with a term added after it and before it, and with the equation closing a longer text", pool=None)
@given(st.sampled_from(["a=b", "x=1", "f=g"]), st.sampled_from(["+", "-", "/", "*", "\\cdot", "\\times", "\\div"]),
       st.sampled_from(["c", "2"]))
def test_an_equation_with_a_term_added_after_it_is_not_the_equation(gold, op, operand):
    """On a page that holds `gold` as `$gold$`, `present` finds it; on `$gold op operand$` (a term added) or `$operand op gold$` (a term before it) it does not; and the equation followed by a comma, a full stop or a second span, or after another statement, is still found. [M530]
    Why it matters for a score: equations.appears says an added term fails (docs/scoring/present-latex.md); a match that ends mid-expression passes a different equation."""
    def found(tex):
        return _latex_found(gold, views.html(f"<p>{tex}</p>"))[0]

    assert found(f"${gold}$")
    tight = " " if op.startswith("\\") else ""      # `\cdot c`, not the unknown command `\cdotc`
    assert not found(f"${gold}{op}{tight}{operand}$"), (gold, op, operand)
    assert not found(f"${gold} {op} {operand}$"), (gold, op, operand)
    assert found(f"${gold}.$") and found(f"${gold}$, ${operand}$")
    # and before it: an operand and an operator continue its first term
    assert not found(f"${operand}{op}{tight}{gold}$"), (gold, op, operand)
    assert found(f"$x=1, {gold}$") and found(f"${operand}$ and ${gold}$")
    # the border of a span is the border of an expression: neighbouring spans never continue each other
    assert found(f"${operand}$ ${gold}$")
    assert found(f"${gold}$ ${op}{tight}{operand}$"), (gold, op, operand)
    assert _latex_found("-" + gold, views.html(f"<p>${operand}$ $-{gold}$</p>"))[0]
