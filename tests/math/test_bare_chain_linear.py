"""`quantity.bare_chain` walks the unit chains of a line once for all its starts (a line `a b a b ...` of N
units cost N squared before): the same verdict at every start as the per-start walk, and linear cost."""
import random
import time

from omni_parse_bench.math import quantity
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import text_claims

from _bare_chain_reference import reference_bare_chain

ALPHA = list("abmgsWKMkL") + [" ", "·", "-", "/", "²", "⁻", "¹", "1", "2", "^", "*", " ", quantity.SUP_OPEN,
                              quantity.SUP_CLOSE, "µ", "℃", "°"]


def test_the_shared_walk_agrees_with_the_per_start_walk_on_random_lines():
    rng = random.Random(7)
    found = 0
    for _ in range(10000):
        u = "".join(rng.choice(ALPHA) for _ in range(rng.randint(1, 14)))
        for p in range(len(u) + 1):
            want = reference_bare_chain(u, p)
            assert quantity.bare_chain(u, p) == want, (u, p)
            found += bool(want)
    assert found > 100  # the lines reach chains, not only the empty answer


def test_a_line_of_glued_words_costs_in_proportion_to_its_size():
    def took(n):
        page = "<p>" + "ab " * n + "</p>"
        t0 = time.perf_counter()
        text_claims.found(text_claims.Text("a b", 0), views.html(page))
        return time.perf_counter() - t0

    small, large = min(took(2000), took(2000)), min(took(8000), took(8000))
    assert large < 6 * max(small, 0.05), (small, large)  # 4x the page: quadratic is 16x
