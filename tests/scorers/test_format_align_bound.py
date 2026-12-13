"""The alignment of the two readers' letters in `format` is linear: an adversarial 5M-letter span is cheap."""
import itertools
import random
import re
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


def test_find_with_mark_digits_matches_regex_and_is_linear():
    rng = random.Random(42)
    alph = "ab0123"
    for _ in range(20_000):
        want = "".join(rng.choice(alph) for _ in range(rng.randint(1, 6)))
        text = "".join(rng.choice(alph) for _ in range(rng.randint(1, 20)))
        pat = re.compile(r"\d*".join(re.escape(c) for c in want))
        ref = [(m.start(), m.end()) for m in itertools.islice(pat.finditer(text), 10)]
        assert layout_format._find_with_mark_digits(want, text, 10) == ref
    # Adversarial table-like digit run that caused exponential backtracking in `re`
    text = "0123456789" * 10_000
    t0 = time.perf_counter()
    assert layout_format._find_with_mark_digits("123456789012345x", text, 1000) == []
    assert layout_format._find_with_mark_digits("123456789012345", "1" * 100_000, 1000) == []
    assert time.perf_counter() - t0 < 0.2
