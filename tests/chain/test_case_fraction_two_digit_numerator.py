# ruff: noqa: E501
"""Open finding (v1.2, owner: unif): a case fraction with a TWO-digit raised numerator after a word.

`1/4` is found in `a¹/₄` (the glued form of the fraction stands anywhere), but `10/10` is not found in `a¹⁰/₁₀`:
the reader takes the raised digits glued to the word (`a¹⁰`) for a footnote mark or an exponent run before the case
fraction is read. When it is fixed this test passes and the strict xfail fails: remove the mark then."""
import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def _found(gold: str, page: str) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, 0)), views.html(f"<p>{page}</p>"))[0]


def test_a_one_digit_numerator_after_a_word_is_a_case_fraction():
    assert _found("1/4", "a¹/₄") and _found("3/4", "Total³/₄")


@pytest.mark.xfail(strict=True, reason="v1.2 (unif): a two-digit raised numerator glued to a word is read as its footnote/exponent run")
def test_a_two_digit_numerator_after_a_word_is_a_case_fraction():
    assert _found("10/10", "a¹⁰/₁₀")


@pytest.mark.xfail(strict=True, reason="v1.2 (unif): `a1/4` is the word `a1` and `/4`; the page's `a¹/₄` is `a` and the fraction `1/4`: a fraction glued to a preceding letter, both ways")
def test_a_plain_fraction_glued_to_a_letter_is_the_case_fraction_written_so():
    assert _found("term a1/4 end", "term a¹/₄ end") and _found("term a¹/₄ end", "term a1/4 end")
