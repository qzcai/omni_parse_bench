"""The alignment of the two readers' letters in `format` is linear: an adversarial 5M-letter span is cheap."""
import time

from omni_parse_bench.scorers.unit_tests import layout_format


def test_aligning_five_million_letters_is_linear():
    a = list("ab" * 2_500_000)
    b = list("ba" * 2_500_000)    # never agrees in step: the worst case for a search
    t0 = time.perf_counter()
    layout_format._align(a, b)
    assert time.perf_counter() - t0 < 60.0


def test_extra_letters_of_one_reader_are_skipped():
    m = layout_format._align(list("one2two"), list("onetwo"))
    assert m[4] == 3 and m[6] == 5
