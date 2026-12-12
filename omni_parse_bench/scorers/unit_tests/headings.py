"""The heading hierarchy test of the format family: headings keep their relative levels
(docs/scoring/heading_levels.md)."""
from __future__ import annotations

import html as _html
import itertools
import re
from typing import NamedTuple

from omni_parse_bench.scorers.unit_tests import format_structure

Mark = tuple[bool, str]
_H = re.compile(r"h([1-6])")
_MAX_COMBOS = 20000


class HeadingLevels(NamedTuple):
    headings: tuple[str, ...]   # the texts of the headings, in the gold's reading order
    depths: tuple[int, ...]     # each one's depth in the gold: 0 is the highest; equal depths are one level


def _same(a: int, b: int) -> int:
    return (a > b) - (a < b)


def read(html: str) -> list[tuple[int, str]]:
    """The output's headings in reading order: the level (1 to 6) of each `<h1>` to `<h6>` and its text, white
    space squeezed. Hidden markup is dropped, as `format_structure` drops it."""
    return [(level, text) for level, text, _ in read_html(html)]


# A heading element whose markup is longer than this holds more than a heading (unclosed tags nest the rest of
# the page in it): it is read from its first `MAX_TEXT` characters of text, so that n nested ones do not cost
# n times the page.
MAX_FRAGMENT = 2000
MAX_TEXT = 300


def read_html(html: str) -> list[tuple[int, str, str]]:
    """`read`, each heading also with its html, for reading it as a claim does."""
    out = []
    for el in format_structure._soup(html).find_all(_H):
        text = " ".join(el.get_text(" ").split())
        if text:
            frag = str(el)
            if len(frag) > MAX_FRAGMENT:     # a "heading" that holds a page: read its first lines of text
                frag = _html.escape(text[:MAX_TEXT], quote=False)
            out.append((int(el.name[1]), text, frag))
    return out


# A section number before a heading's text (law `heading_number`): `3.2 `, `1 `, `2.1.3 `, `1.`, `§ 4 `:
# digit groups joined by points, a closing point allowed, a section sign allowed before. A number with a
# letter in it (`Chapter 3 `) is text.
_SECTION_NUMBER = re.compile(r"\s*(?:[§\u00a7]\s*)?\d{1,3}(?:\.\d{1,3})*\.?\s*")


def _starts(fragment: str, gold_text: str) -> bool:
    """Whether the html `fragment` begins with the gold's text as `present` finds it (`format_structure.
    opens_with`), behind at most `MARKER_ROOM` characters that are no text: nothing, a symbol, or a written
    number (`3.2 `)."""
    return format_structure.opens_with(
        fragment, gold_text, lambda p: format_structure._opens(p) or bool(_SECTION_NUMBER.fullmatch(p))
    ) is not None


def _fits(levels: list[int], depths: tuple[int, ...]) -> tuple[int, int] | None:
    """The first pair of headings (indexes into `levels`) whose levels relate otherwise than their depths."""
    for i, j in itertools.combinations(range(len(levels)), 2):
        if _same(levels[i], levels[j]) != _same(depths[i], depths[j]):
            return i, j
    return None


def heading_levels(t: HeadingLevels, v) -> Mark:
    """Each gold heading is a heading of the output (an `<h1>` to `<h6>` that begins with its text), and the
    levels of those headings relate as the gold's depths do: a heading of a smaller depth has a smaller
    h-number, equal depths have equal numbers, and the numbers themselves are never read. A text the output
    holds only outside a heading fails. When a text has several headings, some choice of them must fit.
    See docs/scoring/heading_levels.md."""
    found = read_html(v.html)
    wants = list(t.headings)
    cands = [[k for k, (_, _, frag) in enumerate(found) if _starts(frag, w)] for w in wants]
    for n, c in enumerate(cands):
        if not c:
            plain = any(_starts(frag, wants[n]) for _, _, frag in format_structure._lines_html(v.html))
            return False, (f"[heading] {t.headings[n][:40]!r} is written but not as a heading" if plain
                           else f"[heading] {t.headings[n][:40]!r} is not a heading of the page")
    first = None
    for pick in itertools.islice(itertools.product(*cands), _MAX_COMBOS):
        if len(set(pick)) < len(pick):
            continue
        bad = _fits([found[k][0] for k in pick], t.depths)
        if bad is None:
            return True, ""
        first = first or (pick, bad)
    if first is None:
        return False, "[heading] two of the texts are one heading of the page"
    pick, (i, j) = first
    a, b = t.headings[i][:30], t.headings[j][:30]
    want = {-1: "above", 0: "at the level of", 1: "below"}[_same(t.depths[i], t.depths[j])]
    return False, (f"[heading] {a!r} (h{found[pick[i]][0]}) is not {want} {b!r} (h{found[pick[j]][0]})")
