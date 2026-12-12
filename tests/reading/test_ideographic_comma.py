# ruff: noqa: E501
"""U+3001 '、' and U+3002 '。' are marks of their own (principle P16): the fold makes them `,` and `.` only between
two digits (a decimal point or a separator), never elsewhere; the full-width compatibility forms (U+FF0C) are the
ASCII marks as NFKC says. The roles are unchanged: '、' never joins digits."""

import pytest

from omni_parse_bench import chain


def least(gold: str, out: str, point: str, top: int = 2):
    g, o = chain.tokens_of_gold(gold), chain.tokens_of_output(f"<p>{out}</p>")
    if point == "Cased":
        return 0 if chain.match(g, o, point, 0) else None
    return next((k for k in range(top + 1) if chain.match(g, o, point, k)), None)


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize(
    "gold, out",
    [
        ("a、b", "a、b"),
        ("a。b", "a。b"),
        ("a，b", "a,b"),
        ("a．b", "a.b"),
    ],
)
def test_the_marks_that_are_one_mark_in_two_forms_are_equal(gold, out, point):
    assert least(gold, out, point) == 0


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
@pytest.mark.parametrize("gold, out", [("a、b", "a,b"), ("a,b", "a、b"), ("a。b", "a.b"), ("a.b", "a。b"), ("x a、 b", "x a, b")])
def test_the_ideographic_comma_and_full_stop_are_their_own_marks_outside_digits(gold, out, point):
    assert least(gold, out, point) != 0      # one substitution at a budget, no match without one


@pytest.mark.parametrize("point", ["Text", "Cased", "Words"])
def test_the_ideographic_comma_never_joins_digits(point):
    assert least("1、234", "1,234", point) is None
