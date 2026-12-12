# ruff: noqa: E501
"""A typed caret exponent is a raised run (rule `caret_exponent`, law `caret-is-superscript`).

`10^2`, `x^4` and `m^-1` outside math are the base followed by a raised run, as `10<sup>2</sup>` and the Unicode
`10²`, `x⁴`, `m⁻¹` are: one syntax written three ways, so the three are graded alike, and the run then follows every
rule of a raised run (quantity exponents, the either-reading of a raised run glued to a word, marks).

The exponent is a braced group (`x^{n+1}`, read without its braces), a parenthesized group (`x^(n+1)`, read with its
parentheses), or a run of digits and letters with an optional leading sign (`m^-1`, `x^n`). The base is the
character right before the caret: a letter, a digit or a closing bracket. A caret with no base, a space after it
or no exponent stays a literal caret. Text already raised, lowered, code or a math span is left alone.
"""

from __future__ import annotations

import re

from ...math import mathspans
from .records import CODE_TEXT

_RUN = re.compile(r"[+\-−]?[^\W_]+")
_CLOSERS = ")]}"
_OPEN = {"{": "}", "(": ")"}
_SKIP = ("sup", "sub", CODE_TEXT)
_BRACKETED = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.S)
# the Unicode superscript glyphs: an exponent that has them is written as them, the form a raised run is read in too
_GLYPHS = str.maketrans("0123456789+-\u2212=()in", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
                        "\u207a\u207b\u207b\u207c\u207d\u207e\u2071\u207f")
_GLYPH_SET = frozenset(_GLYPHS)


def _group(t: str, at: int) -> int:
    """The index just past the group opened at `t[at]` ('{' or '('), or -1 if it does not close in `t`."""
    open_, close, depth = t[at], _OPEN[t[at]], 0
    for i in range(at, len(t)):
        depth += (t[i] == open_) - (t[i] == close)
        if depth == 0:
            return i + 1
    return -1


def raise_carets(segments: list, is_math) -> list:
    """`segments` (text, markup) with each caret exponent of the plain ones split into the base text and a
    raised segment. `is_math(markup)` says a segment stands for a math span."""
    out: list = []
    last = ""  # the last character before the segment, on this line
    line = "".join(t for t, _ in segments)
    if "^" not in line: return segments
    # Note: a caret inside a math span (`$..$`, `\\(..\\)`, `\\[..\\]`) is the span's own, read as math
    spans = [(x.start, x.end) for x in mathspans.find(line)] + [m.span() for m in _BRACKETED.finditer(line)]
    inside = lambda at: any(a <= at < b for a, b in spans)  # noqa: E731
    pos = 0  # offset of the segment in `line`
    for text, markup in segments:
        here, pos = pos, pos + len(text)
        if "^" not in text or is_math(markup) or any(m in markup for m in _SKIP):
            out.append((text, markup))
            last = text[-1:] if text else last
            continue
        i = start = 0
        while (k := text.find("^", i)) >= 0:
            base = text[k - 1] if k else last
            i = k + 1
            if inside(here + k):
                continue
            if not (base.isalnum() or base in _CLOSERS) or k + 1 >= len(text):
                continue
            c = text[k + 1]
            if c in _OPEN:
                end = _group(text, k + 1)
                exp = text[k + 1:end] if c == "(" else text[k + 2:end - 1]
            elif m := _RUN.match(text, k + 1):
                end, exp = m.end(), m[0]
            else:
                continue
            if end < 0 or not exp.strip("()"):
                continue
            if text[start:k]:
                out.append((text[start:k], markup))
            # Note: `10^2` is `10²` when the exponent has glyphs, else a `<sup>` run: either way a raised run
            glyphs = all(ord(c) in _GLYPH_SET for c in exp)
            out.append((exp.translate(_GLYPHS), markup) if glyphs else (exp, markup | {"sup"}))
            start = i = end
        if start < len(text):
            out.append((text[start:], markup))
        last = text[-1:]
    return out
