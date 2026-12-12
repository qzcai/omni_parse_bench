# ruff: noqa: E501
"""M607: the NESTING law over the neon corpus: a claim that passes with `exact_case` (the Cased point) passes without it (the Words point), for every test type that takes `exact_case` on a text arg. (Text => Cased is chain-level and not reachable through a runner: M540 holds it for verbatim and blank_field.)"""
from __future__ import annotations

import pytest

from metamorphic import sweep_types
from metamorphic.common import HOLDS, more_evidence, relation
from metamorphic.sweep_strings import STRINGS

PAIRS = [(a, b) for (_, a), (_, b) in zip(STRINGS[::2], STRINGS[1::2], strict=False)]
PAIRS = PAIRS + [(b, a) for a, b in PAIRS]
# marks after a case fraction (rt-51, 12-12): the corpus has none
EXTRA = [("add 1/4 cup", "add ¼<sup>1</sup> cup"), ("¼ cup", "¼[1] cup"), ("add 1/2 cup", "add ½<sup>2</sup> cup"),
         ("add ¹/₄ cup", "add ¹/₄<sup>a</sup> cup"), ("add 3/4 cup", "add ¾<sup>abcd</sup> cup"), ("add 1/4 cup", "add 1/4<sup>1</sup> cup"),
         ("a 1/4 b", "a 1/4 [1] b"), ("1/4", "1/4<sup>1</sup>")]
PAIRS = PAIRS + EXTRA


def nested(gold: str, out: str) -> dict[str, tuple[bool, bool]]:
    """harness -> (verdict with exact_case, verdict without) for the harnesses that pass with exact_case and give a verdict both ways."""
    sweep_types.EXACT = True
    try:
        exact = sweep_types.evaluate_all_types(gold, out)
    finally:
        sweep_types.EXACT = False
    plain = sweep_types.evaluate_all_types(gold, out)
    return {k: (exact[k][0], plain[k][0]) for k in exact if k in plain and exact[k][0] is True and plain[k][0] is not None}


# (gold, page, harness) on which exact_case passes and the plain claim fails today: rt-51 (marks after fractions), owner quant
KNOWN: set[tuple[str, str, str]] = {
    (g, o, k) for g, o in [("add 1/4 cup", "add ¼<sup>1</sup> cup"), ("¼ cup", "¼[1] cup"), ("add 1/2 cup", "add ½<sup>2</sup> cup"),
                           ("add ¹/₄ cup", "add ¹/₄<sup>a</sup> cup"), ("add 3/4 cup", "add ¾<sup>abcd</sup> cup")]
    for k in ("present", "figure_caption")
} | {("¼ cup", "¼[1] cup", "figure_alt")}


@pytest.mark.parametrize("gold, out", PAIRS, ids=[f"pair{i}" for i in range(len(PAIRS))])
@relation(HOLDS, domain=f"{len(PAIRS)} (gold, page) pairs of the neon corpus (both directions) x 31 harnesses with exact_case on the gold's text args", pool=None)
def test_a_claim_that_passes_at_cased_passes_at_words(gold, out):
    """A claim that passes with `exact_case` (the Cased point: case kept) also passes without it (the Words point), whatever the test type: the chain nests, Cased is a stricter reading of Words and never a different one. [M607]
    Why it matters for a score: a stricter claim cannot pass where the looser one fails, or the case rule would reorder pages instead of ranking them."""
    broken = {k: v for k, v in nested(gold, out).items() if v[1] is False and (gold, out, k) not in KNOWN}
    assert not broken, (gold, out, broken)


@more_evidence()
@pytest.mark.parametrize("gold, out, harness", sorted(KNOWN), ids=[f"kn{i}" for i in range(len(KNOWN))])
def test_a_known_nesting_break_still_breaks(gold, out, harness):
    """Each KNOWN nesting break is a strict expected failure: when its fix lands the nesting holds, this test fails and the entry is removed. [M607]
    Why it matters for a score: an open break of the nesting is listed with its owner, never silent."""
    assert nested(gold, out).get(harness, (True, True))[1] is False, "no longer breaks: remove it from KNOWN"
