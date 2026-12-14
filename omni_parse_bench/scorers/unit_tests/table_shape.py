"""The table test types `max_tables`, `empty_cell_ratio` and `no_block_in_cell`: how the output builds its
tables, not what a cell says."""
from __future__ import annotations

import unicodedata
from typing import NamedTuple

from bs4 import Comment, NavigableString

from omni_parse_bench import tables
from omni_parse_bench.reading import reader

Mark = tuple[bool, str]

# A table of fewer cells than this is too small for a share of empty cells to mean anything.
MIN_CELLS = 20
EPS = 1e-9
# Block markup: an element that sets its content apart from a cell's own line. A single <br> is a line break
# within a cell and is no block; two in a row (`BR_RUN`) are a paragraph break and are.
BLOCKS = ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd", "table", "pre",
          "blockquote", "hr")


class MaxTables(NamedTuple):
    max_tables: int          # the most tables the output may hold


class EmptyCellRatio(NamedTuple):
    max_empty_cell_ratio: float   # the most that the cells without visible text may be of all cells


class NoBlockInCell(NamedTuple):
    """No cell holds block markup; the test has no setting."""


def max_tables(t: MaxTables, v) -> Mark:
    """The page draws at most `t.max_tables` `<table>` elements, nested ones too; a table inside a `<figure>`
    is the system's reading of the figure and is not counted. See docs/scoring/max_tables.md."""
    soup = tables._fresh_soup(reader.visible_html(v.html, hidden=True, alt=False))
    if (n := sum(1 for x in soup.find_all("table") if x.find_parent("figure") is None)) > t.max_tables:
        return False, f"{n} tables, more than {t.max_tables}"
    return True, ""


def _group_cells(tb) -> set:
    """The cells of the table's group-heading rows: a row of two or more cells whose first cell has visible
    text and spans nothing, and whose other cells are all empty (`2019 | | |`, a label over rows)."""
    def empty(c) -> bool:
        return _blank(tb.text[c]) and c not in tb.figures

    out: set = set()
    for row in tb.grid:
        cells = list(dict.fromkeys(c for c in row if c is not None))
        if len(cells) < 2:
            continue
        first = cells[0]
        spans_rows, spans_cols = tb.covers[first]
        if empty(first) or len(spans_rows) + len(spans_cols) != 2 or not all(empty(c) for c in cells[1:]):
            continue
        out.update(cells)
    return out


def empty_cell_ratio(t: EmptyCellRatio, v) -> Mark:
    """Each table the page draws with `MIN_CELLS` or more cells (a merged cell is one cell) is judged on its
    own: its share of cells with no visible text (white space and invisible characters only, and no image) is
    at most the ratio, and the first table over it is named. The empty cells of group-heading rows are
    excused against the filled cells outside them: with `excused` the lesser of the two counts,
    the share is `(empty - excused) / (cells - excused)`. The minimum counts all the table's cells. See
    docs/scoring/empty_cell_ratio.md. A table in a `<figure>` is not judged (max_tables.md)."""
    for n, tb in enumerate((x for x in tables.parse(v.html) if not x.hidden and not x.figured), 1):
        cells = len(tb.text)
        if cells < MIN_CELLS:
            continue
        blank = {c for c, s in tb.text.items() if _blank(s) and c not in tb.figures}
        group = _group_cells(tb)
        excused = min(len(blank & group), len(set(tb.text) - blank - group))
        empty = len(blank)
        if empty - excused > t.max_empty_cell_ratio * (cells - excused) + EPS:
            return False, (f"table {n}: {empty - excused} of {cells - excused} cells are empty "
                           f"({(empty - excused) / (cells - excused):.0%}), more than "
                           f"{t.max_empty_cell_ratio:.0%}")
    return True, ""


def no_block_in_cell(t: NoBlockInCell, v) -> Mark:
    """No `<td>` or `<th>` holds an element of `BLOCKS`, or a run of two `<br>`. See
    docs/scoring/no_block_in_cell.md."""
    soup = tables._fresh_soup(reader.visible_html(v.html, hidden=True, alt=False))
    if found := _block_in_cell(soup):
        return False, found
    return True, ""


def _blank(s: str) -> bool:
    """Whether `s` shows nothing: only white space and invisible characters."""
    return all(c.isspace() or unicodedata.category(c) in ("Cf", "Cc", "Zs", "Zl", "Zp") for c in s)


def _block_in_cell(soup) -> str:
    """The first block markup in a cell, named, with how many more there are; "" when there is none."""
    found: list[str] = []
    for el in soup.find_all(list(BLOCKS) + ["br"]):
        cell = el.find_parent(["td", "th"])
        if cell is None or cell.find_parent("figure") is not None:
            continue    # (a table in a figure is not judged: max_tables.md)
        if el.name == "br":
            if not _br_run(el):
                continue
            name = "<br><br>"
        else:
            name = f"<{el.name}>"
        found.append(f"a {name} in a cell: {cell.get_text(' ', strip=True)[:60]!r}")
    return found[0] + (f" (and {len(found) - 1} more)" if len(found) > 1 else "") if found else ""


def _br_run(br) -> bool:
    """Whether the next thing after `br`, white space and comments aside, is another `<br>`."""
    for s in br.next_siblings:
        if isinstance(s, Comment) or (isinstance(s, NavigableString) and not s.strip()):
            continue
        if _shows_nothing(s):
            continue    # an empty or blank inline element (`<span></span>`, `<b> </b>`) is transparent
        return getattr(s, "name", None) == "br"
    return False


_DRAWS = ["img", "svg", "canvas", "video", "hr", "input", "br", *BLOCKS]


def _shows_nothing(el) -> bool:
    """Whether `el` draws nothing: no text but blanks, and nothing in it that draws or breaks."""
    name = getattr(el, "name", None)
    if name is None or name in _DRAWS or name in ("td", "th"):
        return False
    return _blank(el.get_text()) and el.find(_DRAWS) is None
