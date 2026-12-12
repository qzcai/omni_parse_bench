# ruff: noqa: E501
"""The one predicate for Unicode's Default_Ignorable_Code_Point set: characters that draw nothing. Others ask
this module instead of hard-coding a set. What the reader drops is in `normalize.invisible`; the decisions that
keep some of them (the Mongolian free variation selectors, a Hangul filler inside Hangul, a ZWNJ or ZWJ that
draws something) are `KEPT` and `reading/joiners.py` (relation M705)."""
from __future__ import annotations

import regex

_DEFAULT_IGNORABLE = regex.compile(r"\p{Default_Ignorable_Code_Point}")

# kept by decision: the Mongolian free variation selectors choose a letter's form
KEPT = frozenset("᠋᠌᠍᠏")


def is_default_ignorable(c: str) -> bool:
    """Whether `c` (one character) is a Default_Ignorable_Code_Point: it draws nothing by itself."""
    return bool(_DEFAULT_IGNORABLE.fullmatch(c))


def draws_nothing(s: str) -> bool:
    """Whether `s` is white space and ignorable characters only (an alt of this is blank)."""
    return all(c.isspace() or is_default_ignorable(c) for c in s)
