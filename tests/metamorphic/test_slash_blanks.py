# ruff: noqa: E501
"""Relations of the blanks round the slash of a fraction (M426 and M427; law `slash_blanks`, docs/scoring/reader.md, "A
segmented field"): a slash between two digit groups reads the same with a blank on either side, both sides or none,
in the gold and in the page, and the digits and their order still decide."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, every_real_test, passes, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import repeat, text_claims, verbatim

INTS = st.sampled_from(["1", "2", "5", "97", "100", "2020", "21", "6351"])
DECIMALS = st.sampled_from(["3.5", "97.5", "0.25", "12,5"])
OPERAND = st.one_of(INTS, DECIMALS)
SLASH = st.sampled_from(["/", " / ", " /", "/ "])
LEAD = st.sampled_from(["", "the score was ", "got "])
TAIL = st.sampled_from(["", " in total", ", then 30 and 25"])


def reads(gold: str, page: str) -> list[bool]:
    """The verdicts of a verbatim, a present and a repeat test over `gold` on the page."""
    html = "<p>" + page.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</p>"
    v = views.html(html)
    return [
        verbatim.verbatim(verbatim.Verbatim(None, None, gold, 0), v)[0],
        passes(text_claims.Present(text_claims.Text(gold, 0)), html),
        repeat.repeat(repeat.Repeat(text_claims.Text(gold, 0), 1), v)[0],
    ]


@relation(HOLDS, domain="8 integers and 4 decimals as each operand, 4 spacings of the slash (none, both sides, either side) in the gold and in the page, 3 lead-ins, 3 tails; verbatim, present and repeat tests; the fraction also inside dollars", pool=None)
@given(OPERAND, OPERAND, SLASH, SLASH, LEAD, TAIL, st.booleans())
def test_blanks_round_the_slash_of_a_fraction_never_change_a_verdict(a, b, gs, ps, lead, tail, dollars):
    """A test passes a page that writes the slash between two numbers with other blanks round it (none, a blank
    on either side, both, two), whichever of the two the gold writes: `97/100` and `97 / 100`, `3.5/5` and `3.5 / 5`,
    `$97 / 100$` and `97/100`. [M426]
    Why it matters for a score: a model that sets a fraction with a space round its slash reads the page as well as one
    that glues it, and a gold copied either way is the same claim."""
    wrap = (lambda s: f"${s}$") if dollars else (lambda s: s)
    gold = f"{lead}{wrap(a + gs + b)}{tail}"
    page = f"{lead}{a}{ps}{b}{tail}"
    assert reads(gold, page) == [True, True, True], (gold, page)
    assert reads(page, gold) == [True, True, True], (page, gold)


@relation(HOLDS, domain="the fraction with a digit of an operand changed, the operands swapped, the slash replaced by a space or a colon, or another number beside it, with the spacings of M426", pool=None)
@given(INTS, INTS, SLASH, SLASH, LEAD, TAIL, st.integers(0, 3))
def test_a_changed_or_missing_slash_or_operand_still_fails(a, b, gs, ps, lead, tail, how):
    """The same test fails a page that writes another number in place of an operand, the operands in the other
    order, no slash (a space or a colon in its place), whatever blanks stand round the slash. [M427]
    Why it matters for a score: the blanks are free, the fraction's digits, their order and its slash are not."""
    if a == b:
        return
    gold = f"{lead}{a}{gs}{b}{tail}"
    wrong_b = b[:-1] + str((int(b[-1]) + 1) % 10)
    page = {0: f"{a}{ps}{wrong_b}", 1: f"{b}{ps}{a}", 2: f"{a} {b}", 3: f"{a}:{b}"}[how]
    assert not any(reads(gold, f"{lead}{page}{tail}")), (gold, page)


@every_real_test({"M426": "exact text", "M427": "exact text"},
                 note="every real text test with a fraction of two digit groups (`a/b`) passes the page that writes its content with blanks round the slash, and its content with blanks against the page that glues it, and fails with a digit of the fraction changed")
def test_every_real_text_test_reads_the_blanks_round_its_fractions_as_free():
    """Every real present text test whose content writes a fraction `a/b` of two digit groups passes its own content
    with blanks round each such slash, and a gold that writes the blanks passes the glued page; with a digit of the
    fraction changed, the blanks do not rescue it. [M426, M427]
    Why it matters for a score: as above, over the dataset's own strings."""
    import re
    from metamorphic.common import of
    from metamorphic.test_fold_and_case import EXACT
    pattern = re.compile(r"(?<![\w./,\-])(\d+(?:[.,]\d+)?)/(\d+(?:[.,]\d+)?)(?![\w/]|[.,]\d)")
    bad, n = [], 0
    for t in EXACT:
        text = t.params.content.text
        if not isinstance(t.params, text_claims.Present) or not pattern.search(text) or t.params.content.place:
            continue
        if not passes(t.params, "<p>" + text.replace("&", "&amp;").replace("<", "&lt;") + "</p>"):
            continue    # a test its own content does not pass is another relation's
        n += 1
        spaced = pattern.sub(r"\1 / \2", text)
        esc = lambda s: "<p>" + s.replace("&", "&amp;").replace("<", "&lt;") + "</p>"  # noqa: E731
        if not passes(t.params, esc(spaced)):
            bad.append(t.id + " (spaced page)")
        if not passes(text_claims.Present(text_claims.Text(spaced, 0)), esc(text)):
            bad.append(t.id + " (spaced gold)")
        m = pattern.search(text)
        wrong = text[:m.end() - 1] + str((int(text[m.end() - 1]) + 1) % 10) + text[m.end():]
        if passes(t.params, esc(pattern.sub(r"\1 / \2", wrong))):
            bad.append(t.id + " (wrong digit)")
    assert not bad, f"{len(bad)} of {n} real text tests read the blanks round a fraction wrongly: {bad[:6]}"
