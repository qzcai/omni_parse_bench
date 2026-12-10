"""Law `slash_blanks`: the blanks round the slash between two integers are not content, so a spaced `a / b` reads as
the glued fraction `a/b`, which exposes no numerator: `6351` is no copy in `6351 / 409`, as in `6351/409`."""

import pytest

from omni_parse_bench.reading import views


from omni_parse_bench.scorers.unit_tests import repeat
from omni_parse_bench.scorers.unit_tests import text_claims
def repeats(number: str, page: str, expected: int) -> bool:
    return repeat.repeat(repeat.Repeat(text_claims.Number(number), expected), views.html(f"<p>{page}</p>"))[0]


@pytest.mark.parametrize("page, expected, ok", [
    ("+49 6351 / 409 - 0 and +49 6351 / 409 - 170 and Fax 6351 409-171", 1, True),
    ("6351 / 409", 0, True),
    ("6351 /409 and 6351/ 409", 0, True),
    ("6351 \u2044 409", 0, True),
    ("6351/409 and 6351", 1, True),     # the glued fraction is no copy
    ("6351 / 409 and 6351", 1, True),   # nor the spaced one
    ("6351\u2044409 and 6351", 1, True),
])
def test_a_spaced_slash_between_integers_is_the_glued_fraction(page, expected, ok):
    assert repeats("6351", page, expected) is ok
