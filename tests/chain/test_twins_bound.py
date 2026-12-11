"""The alignment of two readings of a page (`chain._twins`) is bounded (law `bounded_pages`): where they
differ over more than `TWIN_CELLS` pairs of tokens, the stretch is not aligned (difflib is quadratic in it)
and its tokens have no twin; below the bound it is aligned as before."""
from __future__ import annotations

import difflib

from omni_parse_bench import chain
from omni_parse_bench.reading.reader import SYM, WORD, Token


def _tokens(texts: list[str]) -> list[Token]:
    out = []
    for i, text in enumerate(texts):
        out.append(Token(WORD if text.isalnum() else SYM, text, text, 0, 0, i * 2, i * 2 + 1, frozenset()))
    return out


def _calls(monkeypatch, a: list[str], b: list[str]) -> tuple[int, list[int]]:
    made = []
    init = difflib.SequenceMatcher.__init__

    def counting(self, *args, **kwargs):
        made.append(1)
        init(self, *args, **kwargs)

    monkeypatch.setattr(difflib.SequenceMatcher, "__init__", counting)
    return len(made), chain._twins(_tokens(a), _tokens(b))


def test_a_stretch_under_the_bound_is_aligned(monkeypatch):
    a = ["x"] + [f"a{i}" for i in range(50)] + ["y"]
    b = ["x"] + [f"b{i}" for i in range(50)] + ["y"]
    _, twin = _calls(monkeypatch, a, b)
    assert twin[0] == 0 and twin[-1] == len(a) - 1


def test_a_stretch_over_the_bound_is_not_aligned_and_costs_no_search(monkeypatch):
    n = int(chain.TWIN_CELLS ** 0.5) + 50
    a = ["x"] + [f"a{i % 7}" for i in range(n)] + ["y"]
    b = ["x"] + [f"b{i % 5}" for i in range(n)] + ["y"]
    searches, twin = _calls(monkeypatch, a, b)
    assert searches == 0
    assert twin[0] == 0 and twin[-1] == len(b) - 1       # the edges still pair
    assert set(twin[1:-1]) == {-1}

