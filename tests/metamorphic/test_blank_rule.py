# ruff: noqa: E501
"""Relations of the blank-page rule (M454 to M457): a page is blank when its gold holds a `page_near_empty` test or declares
`"blank": true`, and on a blank page a missing `blocks` output is read as no blocks (docs/scoring/README.md, "Empty output";
docs/scoring/layout_absent.md, "Without blocks"); on a page that is not blank it still fails every layout test."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench import score
from omni_parse_bench.scorers.unit_tests import tests as gold

KINDS = ["figure", "form", "table", "equation", "code", "list"]
LABELS = ["text", "heading", "figure", "form", "table", "page_furniture"]
NEAR = {"id": "near", "test_type": "page_near_empty", "output_type": "html", "derivation": "authored", "tags": [],
        "args": {}, "settings": {"max_chars": 20}}
BOX = [[0.1, 0.1, 0.9, 0.2]]
EMPTY_HTML = ["", " \n ", "<p> </p>", "<div></div>"]


def layout_absent(i: str, kinds: list[str]) -> dict:
    return {"id": i, "test_type": "layout_absent", "output_type": "blocks", "derivation": "authored", "tags": [],
            "args": {}, "settings": {"kinds": kinds}}


def layout_kind(i: str, kind: str) -> dict:
    return {"id": i, "test_type": "layout_kind", "output_type": "blocks", "derivation": "authored", "tags": [],
            "args": {"content": {"text": "x", "max_diffs": 0, "place": BOX}}, "settings": {"kind": kind}}


def verdicts(page: dict, pred: dict) -> dict[str, tuple[str, str]]:
    return {v.id: (v.result, v.why) for v in score(pred, gold.parse("p", page))}


def layout_tests(kinds: list[str], label: str) -> list[dict]:
    return [layout_absent("a", kinds), layout_kind("k", label)]


@relation(HOLDS, domain="3 ways to mark a page blank (a page_near_empty test, `blank: true`, both) x 1 to 6 layout_absent kinds x "
                        "a layout_kind test of any label x html that is empty or not, with the blocks output missing, None or `[]`",
          pool=None)
@given(st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True), st.sampled_from(LABELS),
       st.sampled_from(["near", "flag", "both"]), st.sampled_from(EMPTY_HTML + ["<p>some text</p>"]))
def test_on_a_blank_page_a_missing_blocks_output_reads_as_no_blocks(kinds, label, how, html):
    """On a blank page, a page whose gold holds a `page_near_empty` test or declares `"blank": true`, an output
    with no `blocks` (missing or None) gets, for every layout test, the verdict of an output with an empty list of
    blocks. [M454]
    Why it matters for a score: a system that returns only text has nothing to say about the blocks of a blank page, and
    the right answer for the blocks is none."""
    tests = layout_tests(kinds, label) + ([NEAR] if how in ("near", "both") else [])
    page = {"tests": tests} | ({"blank": True} if how in ("flag", "both") else {})
    empty = verdicts(page, {"html": html, "blocks": []})
    assert verdicts(page, {"html": html}) == empty
    assert verdicts(page, {"html": html, "blocks": None}) == empty
    assert empty["a"][0] == "pass"


@relation(HOLDS, domain="1 to 6 layout_absent kinds x a layout_kind test of any label x html that is empty or not, on a page with "
                        "neither marker, the blocks output missing or None; the same page with only html none at all", pool=None)
@given(st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True), st.sampled_from(LABELS),
       st.sampled_from(EMPTY_HTML + ["<p>some text</p>"]))
def test_on_a_page_that_is_not_blank_a_missing_blocks_output_fails_every_layout_test(kinds, label, html):
    """On a page that is not blank, an output with no `blocks` (missing or None) fails every layout test with `no
    blocks output`; a failed page, with no output at all, fails every test, a blank one too. [M455]
    Why it matters for a score: a system that does not return blocks scores 0 on the layout family of a page that has
    something to find, as before."""
    page = {"tests": layout_tests(kinds, label)}
    for pred in ({"html": html}, {"html": html, "blocks": None}):
        assert verdicts(page, pred) == {"a": ("fail", "no blocks output"), "k": ("fail", "no blocks output")}
    blank = {"tests": layout_tests(kinds, label) + [NEAR], "blank": True}
    assert {r for r, _ in verdicts(blank, {}).values()} == {"fail"}
    assert {r for r, _ in verdicts(blank, {"html": None, "blocks": None}).values()} == {"fail"}


@relation(HOLDS, domain="3 ways to mark a page blank x 1 to 6 layout_absent kinds x html empty or not, the marker removed from a blank page",
          pool=None)
@given(st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True), st.sampled_from(["near", "flag"]),
       st.sampled_from(EMPTY_HTML))
def test_taking_the_blank_marker_away_turns_a_missing_blocks_output_back_into_a_failure(kinds, how, html):
    """The same page and output, with the blank marker (the `page_near_empty` test, or `"blank": true`) taken away,
    fails its layout tests on a missing `blocks` output, which the blank page passed. [M456]
    Why it matters for a score: the reading follows the marker and nothing else, so a page that stops being blank
    stops getting it."""
    tests = [layout_absent("a", kinds)]
    blank = {"tests": tests + [NEAR]} if how == "near" else {"tests": tests, "blank": True}
    plain = {"tests": tests}
    assert verdicts(blank, {"html": html})["a"][0] == "pass"
    assert verdicts(plain, {"html": html})["a"] == ("fail", "no blocks output")


@relation(HOLDS, domain="1 to 6 layout_absent kinds x a layout_kind test of any label x html empty or not x blocks missing, None, "
                        "an empty list or a list of blocks, with a page_near_empty test or `blank: true`", pool=None)
@given(st.lists(st.sampled_from(KINDS), min_size=1, max_size=6, unique=True), st.sampled_from(LABELS),
       st.sampled_from(EMPTY_HTML + ["<p>some text</p>"]),
       st.sampled_from([None, "missing", [], [{"label": "figure", "bbox": BOX[0]}], [{"label": "text", "bbox": BOX[0]}]]))
def test_a_page_near_empty_test_and_the_blank_marker_give_the_same_verdicts(kinds, label, html, blocks):
    """A page with a `page_near_empty` test and one that declares `"blank": true` get the same verdict on every
    layout test, for any output; the marker adds no test and changes no verdict of a test it does not gate. [M457]
    Why it matters for a score: the marker is the page's blank, said in the gold; there is one reading of it."""
    pred = {"html": html} if blocks == "missing" else {"html": html, "blocks": blocks}
    tests = layout_tests(kinds, label)
    by_test = verdicts({"tests": tests + [NEAR]}, pred)
    by_flag = verdicts({"tests": tests, "blank": True}, pred)
    assert {k: v for k, v in by_test.items() if k != "near"} == by_flag
