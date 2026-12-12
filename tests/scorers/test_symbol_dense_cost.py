"""A page of symbols inside one math span costs time in proportion to its size (no per-character work over
the whole span, no per-cell scan of a long token): doubling the page at most about doubles the time."""
import time

import pytest

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import text_claims

FORMS = {
    "carets": lambda n: "$" + "^2" * n + "$",
    "nested-braced-carets": lambda n: "$" + "^{x" * n + "1" + "}" * n + "$",
}


def took(form: str, n: int) -> float:
    page = f"<p>{FORMS[form](n)}</p>"
    best = float("inf")
    for _ in range(2):
        t0 = time.perf_counter()
        text_claims.found(text_claims.Text("a b", 0), views.html(page))
        best = min(best, time.perf_counter() - t0)
    return best


@pytest.mark.parametrize("form,n", [("carets", 4000), ("nested-braced-carets", 2000)])
def test_doubling_a_symbol_dense_math_span_about_doubles_the_time(form, n):
    small, large = took(form, n), took(form, 2 * n)
    # a quadratic path gives 4x; 2.8x leaves room for allocation noise on a loaded machine
    assert large < 2.8 * max(small, 0.05), (form, small, large)
