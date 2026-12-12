# ruff: noqa: E501
"""M526: the text-reading types read a page as `present` does (the reader audit, docs/scoring/reader.md, "Who reads how")."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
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
