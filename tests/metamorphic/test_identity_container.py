# ruff: noqa: E501
"""M603 and M604: two laws the neon sweep (wave 1, 12-12) found broken, as generated relations.

    M603  IDENTITY: a page that prints exactly the gold passes, in every test type that reads text (31 harnesses of the sweep), for each of the
          261 strings of the sweep corpus (cases, Turkish, sigma, joiners, leaders, combs, marks, carets, fractions, ...).
    M604  CONTAINER: a claim's verdict does not depend on the element that holds the text (`<p>`, `<td>`, `<li>`, `<h2>`, `<figcaption>`),
          for present, present with exact_case, order, repeat and verbatim, over the sweep's pairs.

The current failures are listed in KNOWN with their reason; each is a strict xfail (it fails the moment it is fixed, so the entry is removed).
A string or type that is new fails until it passes."""
from __future__ import annotations

import pytest

from metamorphic.common import HOLDS, more_evidence, relation
from metamorphic.sweep_strings import STRINGS
from metamorphic.sweep_types import _arg, _run, evaluate_all_types

# (string, type) -> why the identity fails today (neon sweep wave 1: self-consistency fails)
_START = "verbatim: the start anchor swallows its own text and part of the region (an anchor that carries a fraction, comb, mark or leader); neon sweep wave 1"
KNOWN: dict[tuple[str, str], str] = {
    ("Line Regulation ....", "verbatim_content"): "verbatim: a trailing leader of the content is read as text where the page prints it (neon sweep wave 1)",
    ("Line Regulation ....", "verbatim_start"): _START,
    ("code |A|B|C|D| end", "verbatim_start"): _START,
    ("Smith and Jones [1]", "verbatim_start"): _START,
    ("value x^2 here", "verbatim_content"): "verbatim: the content `x^2` is read as `x²` on the page but not in the gold (a caret in a region; neon sweep wave 1)",
    **{(t, "verbatim_start"): _START for t in ("add 1/2 cup", "add ½ cup", "add 1/4 cup", "add ¼ cup", "add 3/4 cup", "add ¾ cup", "add ¹/₄ cup", "add 1⁄4 cup", "add $\\frac{1}{2}$ cup")},
}
KNOWN_CONTAINER: dict[tuple[str, str], str] = {}


@pytest.mark.parametrize("family, s", STRINGS, ids=[f"{f}:{i}" for i, (f, _) in enumerate(STRINGS)])
@relation(HOLDS, domain=f"{len(STRINGS)} strings of the neon sweep corpus x 31 test types (present, exact_case, absent, order, repeat, table_cell and its locators, verbatim, format, heading_levels, list_markers, blank_field, figure, no_invented_text)", pool=None)
def test_a_page_that_prints_exactly_the_gold_passes_every_text_type(family, s):
    """A page whose text is exactly the gold string passes the gold test, in every test type that reads text, for every string of the sweep corpus: the identity law (the reader never fails a page that prints what the gold says). [M603]
    Why it matters for a score: a page that is the answer must score as the answer; a scorer that fails identical text fails every faithful system on that string."""
    res = evaluate_all_types(s, s)
    failing = {k: v[1][:100] for k, v in res.items() if v[0] is False and (s, k) not in KNOWN}
    assert not failing, (s, failing)


CONTAINERS = {
    "p": "<p>{}</p>",
    "td": "<table><tr><td>{}</td></tr></table>",
    "li": "<ul><li>{}</li></ul>",
    "h2": "<h2>{}</h2>",
    "figcaption": "<figure><figcaption>{}</figcaption></figure>",
}
@more_evidence()
@pytest.mark.parametrize("s, kind", sorted(KNOWN), ids=[f"{k[:20]}|{t}" for k, t in sorted(KNOWN)])
def test_a_known_identity_failure_still_fails(s, kind):
    """Each KNOWN identity failure is a strict expected failure: when the fix lands this test fails and the entry is removed (the identity relation then holds for it). [M603]
    Why it matters for a score: an open identity failure is listed with its reason, never silent."""
    got = evaluate_all_types(s, s)[kind][0]
    assert got is False, f"{s!r} now passes {kind}: remove it from KNOWN"


PAIRS = [(a, b) for (_, a), (_, b) in zip(STRINGS[::2], STRINGS[1::2])]


def verdicts(gold: str, text: str) -> dict[str, dict[str, bool | None]]:
    """For each claim, its verdict in each container."""
    out: dict[str, dict[str, bool | None]] = {}
    for name, wrap in CONTAINERS.items():
        page = wrap.format(text)
        out.setdefault("present", {})[name] = _run("present", {"content": _arg(gold)}, page)[0]
        out.setdefault("present_exact", {})[name] = _run("present", {"content": _arg(gold, exact_case=True)}, page)[0]
        out.setdefault("order", {})[name] = _run("order", {"before": _arg(gold), "after": _arg("ZZAFTER")}, wrap.format(text) + "<p>ZZAFTER</p>")[0]
        out.setdefault("repeat", {})[name] = _run("repeat", {"content": _arg(gold)}, page, {"expected_count": 1})[0]
        out.setdefault("verbatim", {})[name] = _run("verbatim", {"start": _arg("ZZSTART"), "content": _arg(gold), "end": _arg("ZZEND")}, "<p>ZZSTART</p>" + page + "<p>ZZEND</p>")[0]
    return out


@pytest.mark.parametrize("gold, page", PAIRS, ids=[f"pair{i}" for i in range(len(PAIRS))])
@relation(HOLDS, domain=f"{len(PAIRS)} (gold, page) pairs of the neon corpus x 5 claims (present, present exact_case, order, repeat, verbatim) x 5 containers (p, td, li, h2, figcaption)", pool=None)
def test_a_claims_verdict_does_not_depend_on_the_element_that_holds_the_text(gold, page):
    """For the same gold and page text, `present`, `present` with exact_case, `order`, `repeat` and `verbatim` give the same verdict whether the text sits in a paragraph, a table cell, a list item, a heading or a figure caption: the container law. [M604]
    Why it matters for a score: where the model puts the text is a layout choice, not a reading of it."""
    got = verdicts(gold, page)
    split = {c: {k: v for k, v in per.items()} for c, per in got.items() if len({v for v in per.values() if v is not None}) > 1 and (gold, c) not in KNOWN_CONTAINER}
    assert not split, (gold, page, split)
