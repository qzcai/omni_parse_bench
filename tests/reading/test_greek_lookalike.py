"""A Greek letter with a Latin look-alike inside a word that also holds an ASCII Latin letter reads as that
letter: gold `NFkB` finds `NFκB`. All-Greek words and Cyrillic are untouched."""
from __future__ import annotations

import pytest

from omni_parse_bench.reading import normalize, views
from omni_parse_bench.scorers.unit_tests import runners, text_claims


def found(gold: str, page: str, k: int = 0) -> bool:
    return runners.present(text_claims.Present(text_claims.Text(gold, k)), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("gold, page", [("NFkB", "NFκB"), ("IkBa", "IκBa")])
def test_kappa_reads_as_latin_both_ways(gold, page):
    assert found(gold, page)
    assert found(page, gold)


OTHERS = list(zip("ονρι", "kovpi"[1:], strict=True)) + list(zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX", strict=True))  # noqa: E501


@pytest.mark.parametrize("letter, latin", OTHERS)
def test_every_other_greek_letter_stays_greek_in_a_latin_word(letter, latin):
    """Only kappa is read as a Latin letter: `ρ` is not `p`, a Greek capital Nu is not `N`."""
    assert not found(f"a{latin}b", f"a{letter}b")
    assert not found(f"a{letter}b", f"a{latin}b")


@pytest.mark.parametrize("word", ["κοινο", "ΝΟΡ", "Στρας", "ΑΒ"])
def test_an_all_greek_word_is_untouched(word):
    assert normalize.fold(word) == word.lower()
    assert normalize.greek_in_latin(word) == (word if word != "κοινο" else word)


def test_cyrillic_is_not_greek():
    assert not found("Sop", "Sор")  # Cyrillic о and р


def test_accents_and_other_letters_stay():
    assert not found("aoB", "aόB")  # an accented omicron is another letter
    assert normalize.fold("aσb") == "aσb"
