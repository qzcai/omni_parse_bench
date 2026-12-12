# ruff: noqa: E501
"""The one leader predicate (laws `leader_after_period`, `leaders_are_layout`): a leader is a run of one kind of
leader glyph (dots, the middle dot, the dash family; blanks may sit inside it) between two words, at the end of a
line or cell, or before a number. A run weighs the sum of its glyphs' weights, `…` three and every other glyph
one; four or more is layout, on the gold's side and on the page's alike, and three or fewer is text (three dots
are an ellipsis). The fold, the cell reader (`table_cells`) and the chain's interior-run reading all use these."""
from __future__ import annotations

# the leader glyphs and what each weighs in a run
DOTS = ".·。"
DASHES = "-‐‑‒–—―−"
WEIGHTS: dict[str, int] = {"…": 3, **dict.fromkeys(DOTS + DASHES, 1)}
MIN_WEIGHT = 4   # a run of at least this weight is a leader; a shorter one (an ellipsis, a dash pair) is text
GLYPHS = "".join(WEIGHTS)


def weight(run: str) -> int:
    """The weight of a run of leader glyphs: `…` three, every other glyph one, blanks nothing."""
    return sum(WEIGHTS.get(ch, 1) for ch in run if not ch.isspace())


def is_leader(run: str) -> bool:
    return weight(run) >= MIN_WEIGHT
