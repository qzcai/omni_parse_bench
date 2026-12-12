# ruff: noqa: E501
"""The optional readings of a page (struck text, combs, footnote marks) cost a bounded amount: a page of 5 million
characters built to hold the feature at every word is read in at most a fixed multiple of the time a page of the same
size without it takes (docs/scoring/reader.md, "Two readings")."""
import time

import pytest

from omni_parse_bench import chain

CHARS = 5_000_000
RATIO = 4      # the page with the feature, both readings, against the plain page


def _page(unit: str) -> str:
    return "<p>" + unit * (CHARS // len(unit)) + "Smith and Jones</p>"


def _cost(page: str) -> float:
    start = time.perf_counter()
    out = chain.tokens_of_output(page)
    chain.unstruck(out)
    assert len(out.alts or ()) <= chain.MAX_READINGS
    return time.perf_counter() - start


@pytest.mark.parametrize("unit", ["w <s>x</s> ", "w <del>one two three four five</del> "])
def test_a_page_struck_at_every_word_reads_in_bounded_time(unit):
    plain = _cost(_page(unit.replace("<s>", "").replace("</s>", "").replace("<del>", "").replace("</del>", "")))
    struck = _cost(_page(unit))
    assert struck <= RATIO * plain, (struck, plain)


@pytest.mark.parametrize("unit", ["A B ", "1 2 3 4 5 6 7 8 9 | ", "w 1 2 <s>x</s> "])
def test_a_page_of_combs_at_every_word_reads_in_bounded_time(unit):
    plain = _cost(_page(unit.replace(" ", "_").replace("<s>", "").replace("</s>", "")))
    combed = _cost(_page(unit))
    assert combed <= RATIO * plain, (combed, plain)


@pytest.mark.parametrize("unit", ["A<sup>12</sup> ", "w <sup>abcd</sup> x [1234] ", "a\u00b2\u00b3 <s>x</s> 1 2 "])
def test_a_page_of_marks_at_every_word_reads_in_bounded_time(unit):
    plain = _cost(_page("".join(ch for ch in unit.replace("<sup>", "_").replace("</sup>", "_"))))
    marked = _cost(_page(unit))
    assert marked <= RATIO * plain, (marked, plain)
