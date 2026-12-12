# ruff: noqa: E501
"""The forms a `number` argument may take in a gold (docs/scoring/reader.md, "A `number` argument"): the loader's
validator (`runners.VALID_PRESENT`) accepts one canonical written number and refuses the rest, which are `text` claims."""
import pytest

from omni_parse_bench.scorers.unit_tests import runners, text_claims

ACCEPTED = ["5", "-5", "−5", "5%", "$5", "$50.00", "€5", "(5)", "5.", "5,", "0.5", "1,000", "1 000", "1.000",
            "1,000.50", "1.000,50", "-4.8%", "1,240.00"]
REJECTED = [".5", "-.5", "$.50", "+5", "1,5", "1,2", "16,17", "12,34,56", "1 234,56", "5 %", "5kg", "1.2E-5", "1e5",
            "10²", "1/2", "12。34", "", "٣", "١٢٣", "۱۲۳", "१२", "１２"]


def valid(text: str) -> bool:
    check, _ = runners.VALID_PRESENT
    return check(text_claims.Present(text_claims.Number(text)))


@pytest.mark.parametrize("form", ACCEPTED)
def test_a_canonical_written_number_is_a_valid_number_argument(form):
    assert valid(form), form


@pytest.mark.parametrize("form", REJECTED)
def test_any_other_form_is_refused_as_a_number_argument(form):
    assert not valid(form), form


def test_a_number_argument_is_ASCII_digits_only_so_no_digit_script_is_read_as_its_number():
    """P11: `int("٣")` is 3, so a pattern with `\\d` would take a native-digit claim as a number; those are text claims."""
    assert not valid("٣") and not valid("1٣") and not valid("1,٠٠٠") and valid("3")
