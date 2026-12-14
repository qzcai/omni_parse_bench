# ruff: noqa: E501
"""HTML tables as grids of cells, for the table test types: `parse` reads every table of an output into a
`Table`; `heading`, `above`, `beside` and `section` read a cell's place off the grid.

A rewrite of olmOCR-bench's table parser (https://github.com/allenai/olmocr, Apache-2.0; see NOTICE).
"""
from __future__ import annotations

import contextvars
import functools
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from typing import Literal, NamedTuple

from bs4 import Comment, Declaration, Doctype, ProcessingInstruction

from omni_parse_bench.reading import views
from omni_parse_bench.reading.reader import htmltree
from omni_parse_bench.tables import grid as tablegrid
from omni_parse_bench.tables import reads as tablereads

Cell = tuple[int, int]
Direction = Literal["up", "down", "left", "right"]

FIGURES = ["img", "svg", "picture", "canvas", "object", "embed", "video"]   # tags that draw something
MAX_SPAN = 1000   # a colspan or rowspan past this is read as this: no page's table is wider or longer


class Table(NamedTuple):
    """One table: each cell's text keyed by its top-left grid position, which cells are headings, and each
    cell's neighbors in the four directions:

        <table><tr><th>Year</th><th>Total</th></tr>
               <tr><td>2024</td><td>1,240</td></tr></table>

        text      {(0, 0): "Year", (0, 1): "Total", (1, 0): "2024", (1, 1): "1,240"}
        headings  {(0, 0), (0, 1)}
        up        {(1, 1): {(0, 1)}, ...}

    A cell spanning several rows or columns occupies every grid slot it covers but is stored once, so it
    can have several neighbors in one direction. A section row is a row of one label, in its first column
    followed by empty cells (`label_rows`), or merged across the table."""
    text: dict[Cell, str]
    headings: frozenset[Cell]
    up: dict[Cell, frozenset[Cell]]
    down: dict[Cell, frozenset[Cell]]
    left: dict[Cell, frozenset[Cell]]
    right: dict[Cell, frozenset[Cell]]
    grid: tuple[tuple[Cell | None, ...], ...]   # which cell covers each slot, row by row
    covers: dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]]   # the rows and the columns each cell covers
    labels: dict[int, Cell]   # the section rows (`label_rows`), by row
    figures: frozenset[Cell] = frozenset()   # cells holding an image or other figure, whatever its alt text
    column_headed: bool = False   # the first row is a row of column headings (a blank corner cell allowed)
    hidden: bool = False   # the table sits in an element the page does not draw (`<template>`)
    figured: bool = False   # the table sits in a `<figure>`: the system's reading of the figure, no table of the page
    follower: int | None = None   # the index (in `parse`'s result) of the table written right after this one
    parent: tuple[int, Cell] | None = None   # the table around this one (its index) and the cell holding it


def parse(html: str) -> tuple[Table, ...]:
    """Every table in `html` with at least one cell."""
    return _parse(html)


def _row_ranges(soup) -> tuple[list, dict[int, list], set[int], set[int], set[int]]:
    """Every `<tr>` of the page in document order, for each `<table>` (by id) the slice of them that lie
    under it, the `<tr>` ids inside a `<thead>`, the element ids that contain a `<table>`, and the element
    ids that contain a raw newline in text or attrs."""
    trs: list = []
    in_thead: set[int] = set()
    has_table: set[int] = set()
    has_nl: set[int] = set()
    own: dict[int, list] = {}   # each table's own `<tr>`: those whose nearest table it is
    stack = [(soup, iter(soup.contents), len(trs), False, False, False, None)]
    while stack:
        el, kids, start, thead, saw_tbl, saw_nl, owner = stack[-1]
        kid = next(kids, None)
        if kid is None:
            stack.pop()
            if el.name == "table":
                saw_tbl = True
            if saw_tbl:
                has_table.add(id(el))
            if saw_nl:
                has_nl.add(id(el))
            if (saw_tbl or saw_nl) and stack:
                e2, k2, s2, th2, st2, sn2, o2 = stack[-1]
                stack[-1] = (e2, k2, s2, th2, st2 or saw_tbl, sn2 or saw_nl, o2)
            continue
        name = getattr(kid, "name", None)
        if name is None:
            if not saw_nl and "\n" in kid:
                e2, k2, s2, th2, st2, _, o2 = stack[-1]
                stack[-1] = (e2, k2, s2, th2, st2, True, o2)
            continue
        if name == "tr":
            trs.append(kid)
            if owner is not None:
                own[owner].append(kid)
            if thead:
                in_thead.add(id(kid))
        if name == "table":
            own[id(kid)] = []
        kid_nl = bool(kid.attrs) and any(
            "\n" in (v if isinstance(v, str) else " ".join(v))
            for v in kid.attrs.values() if v is not None
        )
        stack.append((kid, iter(kid.contents), len(trs), thead or name == "thead", False, kid_nl,
                      id(kid) if name == "table" else owner))
    return trs, own, in_thead, has_table, has_nl


_READS_CTX: contextvars.ContextVar[_CellReads | None] = contextvars.ContextVar("_READS_CTX", default=None)


@functools.lru_cache(maxsize=16)
def _parse(html: str) -> tuple[Table, ...]:
    out: list[Table] = []
    tags: list = []
    spot: dict[int, tuple[int, int]] = {}   # each cell (by id): its row and its place among the row's cells
    # Note: a soup of its own, because <br> tags are rewritten in place below.
    soup = _fresh_soup(html)
    # A table's rows are its own `<tr>` (those whose nearest table it is), so a cell is read once, by its own table. A cell is read in place (its `<br>` tags and raw newlines are rewritten), so its first
    # reading differs from the next ones and every later one is the second: each cell is read twice at most,
    # whatever the depth (`_CellReads`), and a row's head-ness once.
    _, rows_of, thead_trs, has_table, has_nl = _row_ranges(soup)
    reads = _CellReads(thead_trs, has_table, soup, has_nl)
    tok = _READS_CTX.set(reads)
    try:
        for tag in soup.find_all("table"):
            # the table's own `<tr>` (a nested table's rows are its own), from one scan of the page
            rows = rows_of[id(tag)]
            specs = []
            for r, tr in enumerate(rows):
                in_thead = reads.in_thead(tr)
                row = []
                for i, td in enumerate(reads.cells_of(tr)):
                    spot[id(td)] = (r, i)
                    spec, raw_rowspan = reads.cell_spec(td, in_thead)
                    if raw_rowspan is None:
                        row.append(spec)
                    else:
                        to_end = isinstance(raw_rowspan, str) and raw_rowspan.strip() == "0"
                        rowspan = max(1, len(rows) - r) if to_end else _span(raw_rowspan)
                        row.append((spec[0], rowspan, spec[2], spec[3], spec[4]))
                specs.append(row)
            if specs and (table := _grid(specs)):
                out.append(table)
                tags.append(tag)
    finally:
        _READS_CTX.reset(tok)
    where = {id(tag): i for i, tag in enumerate(tags)}
    return tuple(t._replace(follower=where.get(id(_next_table(tag))), column_headed=_column_headed(tag),
                            hidden=_hidden(tag), figured=tag.find_parent("figure") is not None, parent=_parent(tag, out, where, spot))
                 for t, tag in zip(out, tags, strict=True))


def _parent(tag, out: list[Table], where: dict[int, int], spot: dict[int, tuple[int, int]]):
    """The table around `tag` (its index) and the cell of it that holds `tag`, or None: a table in no cell, or one
    whose cell or table has no grid."""
    holder = tag.find_parent(["td", "th"])
    around = holder.find_parent("table") if holder is not None else None
    if around is None or id(around) not in where or id(holder) not in spot:
        return None
    k = where[id(around)]
    r, i = spot[id(holder)]
    firsts = sorted(c for c in out[k].covers if c[0] == r)
    return (k, firsts[i]) if i < len(firsts) else None


parse.cache_clear = _parse.cache_clear   # type: ignore[attr-defined]


class _CellReads:
    """The reading of each cell of one page, once however many tables hold it (a table holds the rows of the
    tables nested in it). Reading a cell rewrites it (`_newlines_to_spaces`, `<br>` to a newline), so the first
    reading is of the cell as written, the second of the rewritten cell, and every later one equals the
    second: the first two are kept and the rest are looked up."""

    def __init__(self, thead_trs: set[int] | None = None, has_table: set[int] | None = None, soup=None,
                 has_nl: set[int] | None = None) -> None:
        self._cells: dict[int, list[tuple]] = {}
        self._specs: dict[int, list[tuple[tuple, object]]] = {}
        self._thead_trs = thead_trs or set()
        self._has_table = has_table or set()
        self._soup = soup
        self._has_nl: set[int] | None = has_nl
        self._decoded: dict[int, str] = {}
        self._tds: dict[int, list] = {}

    def cells_of(self, tr) -> list:
        key = id(tr)
        tds = self._tds.get(key)
        if tds is None:
            tds = [c for c in tr.contents if getattr(c, "name", None) in ("th", "td")]
            self._tds[key] = tds
        return tds

    def in_thead(self, tr) -> bool:
        return id(tr) in self._thead_trs

    def _decode_contents(self, tag) -> str:
        if id(tag) not in self._has_table:
            return tag.decode_contents()
        return self._decode_inner(tag)

    def _decode_inner(self, tag) -> str:
        parts = []
        for c in tag.contents:
            if getattr(c, "name", None) is None:
                parts.append(c.output_ready() if type(c).__name__ == "NavigableString" else c.decode())
            elif id(c) in self._decoded:
                parts.append(self._decoded[id(c)])
            elif id(c) in self._has_table:
                inner = self._decode_inner(c)
                if not c.attrs:
                    s = f"<{c.name}>{inner}</{c.name}>"
                else:
                    stub = self._soup.new_tag(c.name, attrs=c.attrs)
                    open_tag = stub.decode()[:-len(f"</{c.name}>")]
                    s = f"{open_tag}{inner}</{c.name}>"
                self._decoded[id(c)] = s
                parts.append(s)
            else:
                s = c.decode()
                self._decoded[id(c)] = s
                parts.append(s)
        return "".join(parts)

    def cell_spec(self, td, in_thead: bool) -> tuple[tuple, object]:
        key = id(td)
        seen = self._specs.get(key)
        if seen is None:
            raw = self.cell(td, in_thead)
            raw_rowspan = raw[1]
            spec = (raw[0], 1, raw[2], raw[3], raw[4])
            seen = [(spec, raw_rowspan)]
            self._specs[key] = seen
        elif len(seen) == 1:
            t1 = self.cell(td, in_thead)
            spec = (t1[0], 1, t1[2], t1[3], t1[4])
            seen.append((spec, t1[1]))
        return seen[-1]

    def cell(self, td, in_thead: bool) -> tuple:
        seen = self._cells.setdefault(id(td), [])
        if not seen:
            seen.append(self._read(td, in_thead))
        elif len(seen) == 1:
            # A cell read a second time sits inside a cell read before it (a table holds its nested tables'
            # rows, outermost first), which already rewrote its newlines and `<br>` tags: the second reading
            # is the first without a line-end hyphen's raw newline (nothing is left of it).
            text, *rest = seen[0]
            again = CellText(text)
            again.html = getattr(text, "html", "")
            seen.append((again, *rest))
        return seen[-1]

    @staticmethod
    def _read(td, in_thead: bool) -> tuple:
        contents = td.contents
        if len(contents) == 1 and type(contents[0]).__name__ == "NavigableString":
            raw = str(contents[0])
            if "\n" not in raw and "&" not in raw and "<" not in raw and ">" not in raw:
                return (
                    _text(td, raw, "", raw),
                    td.get("rowspan"),
                    1 if (cs := td.get("colspan")) is None else _span(cs),
                    td.name == "th" or in_thead,
                    False,
                )
        ctx = _READS_CTX.get()
        if ctx is not None and ctx._has_nl is not None and id(td) not in ctx._has_nl:
            has_str_nl, has_attr_nl = False, False
        else:
            has_str_nl, has_attr_nl = _scan_newlines(td)
        wrapped = _wrapped_text(td, has_str_nl or has_attr_nl)
        if has_str_nl:
            _newlines_to_spaces(td)
            if ctx is not None:
                ctx._decoded.clear()
                ctx._has_nl = None
        # before the <br> tags below are read as newlines: the shared reader tells a line break from a newline
        markup = ctx._decode_contents(td) if ctx is not None else td.decode_contents()
        brs = td.find_all("br") if "<br" in markup else ()
        if brs:
            for br in brs:
                br.replace_with("\n")
            if ctx is not None:
                ctx._decoded.clear()
                ctx._has_nl = None
        has_fig = td.find(FIGURES) is not None if any(f"<{f}" in markup for f in FIGURES) else False
        # (a cell without a `<br>` reads as the markup just taken: one serialization less)
        return (_text(td, markup, wrapped, None if brs else markup), td.get("rowspan"),
                1 if (cs := td.get("colspan")) is None else _span(cs),
                td.name == "th" or in_thead, has_fig)


_NEWLINE = re.compile(r"[ \t\r\f]*\n[ \t\r\n\f]*")


def _newlines_to_spaces(td) -> None:
    """A raw newline in a cell's source is whitespace, a space: only `<br>` and block elements make lines
    (T1.2). Text in `<pre>` and `<textarea>` keeps its newlines."""
    for node in td.find_all(string=True):
        if "\n" in node and not isinstance(node, Comment | Doctype | ProcessingInstruction | Declaration) \
                and node.find_parent(["pre", "textarea"]) is None:
            node.replace_with(_NEWLINE.sub(" ", str(node)))


_HYPHEN_NEWLINE = re.compile(r"(?<=[^\W\d_])[-\u2010\u00ad][ \t\r\f]*\n[ \t\r\n\f]*(?=[^\W\d_])")


def _scan_newlines(td) -> tuple[bool, bool]:
    """Whether a raw newline is in any text node (`has_str_nl`) or any attribute (`has_attr_nl`) of `td`."""
    has_str = False
    has_attr = False
    for node in td.descendants:
        if isinstance(node, str):
            if not has_str and "\n" in node:
                has_str = True
                if has_attr:
                    break
        elif not has_attr and any(
            "\n" in (v if isinstance(v, str) else " ".join(v))
            for v in node.attrs.values() if v is not None
        ):
            has_attr = True
            if has_str:
                break
    return has_str, has_attr


def _has_newline(td) -> bool:
    """Whether a raw newline is anywhere in the cell's source, in its text or an attribute (the only places the
    serialization `_wrapped_text` searches can hold one): a scan of the tree, not a serialization of it."""
    has_str, has_attr = _scan_newlines(td)
    return has_str or has_attr


def _wrapped_text(td, has_nl: bool | None = None) -> str:
    """The cell's markup with each hyphen that ends a source line kept as a hyphen and a newline, as the page
    reads a line-end wrap (`Me-\net`), and every other raw newline a space; "" when the cell has no such
    hyphen. `_newlines_to_spaces` reads that newline as a blank, which the wrap law of a flat `Me- et` does
    not meet as it meets the wrap."""
    if not (_has_newline(td) if has_nl is None else has_nl):
        return ""
    html = td.decode_contents()
    if not _HYPHEN_NEWLINE.search(html):
        return ""
    keep = "\ue000"
    html = _HYPHEN_NEWLINE.sub(lambda m: m[0][0] + keep, html)
    return _NEWLINE.sub(" ", html).replace(keep, "\n")


def _column_headed(tag) -> bool:
    """Whether the first row of the table `tag` holds column headings and nothing else but blank cells: `<th>`
    (or `<thead>`) cells that do not say `scope=row`, perhaps after a blank corner cell. A body row led by a
    row header (`<th scope=row>`, or a `<th>` beside data) is not one."""
    rows = tag.find_all("tr")
    cells = rows[0].find_all(["th", "td"], recursive=False) if rows else []
    heads = blank = 0
    in_thead = bool(rows) and rows[0].find_parent("thead") is not None
    for td in cells:
        if td.name == "th" or in_thead:
            if str(td.get("scope", "")).strip().lower() in ("row", "rowgroup"):
                return False
            heads += 1
        elif td.get_text(strip=True) or td.find(FIGURES):
            return False
        else:
            blank += 1
    return heads > 0



_HIDDEN = ("script", "style", "template")    # what a page never shows


def _hidden(el) -> bool:
    """Whether `el` sits inside an element that is not drawn (`_HIDDEN`)."""
    return any(p.name in _HIDDEN for p in el.parents)


def _next_table(tag):
    """The table that comes next in the page as it reads, in the same table or outside any: nothing visible
    (text, an image) between them, however the markup nests them (a wrapper `<div>`, a comment, an empty
    element), or None. What is not drawn (`<script>`, `<style>`, `<template>`, tables in them) is not
    between them."""
    if _hidden(tag):
        return None
    owner = tag.find_parent("table")
    last = tag
    while getattr(last, "contents", None):
        last = last.contents[-1]
    for el in last.next_elements:
        if isinstance(el, Comment | Doctype | ProcessingInstruction | Declaration) or _hidden(el):
            continue
        if isinstance(el, str):
            if el.strip():
                return None
        elif el.name == "table":
            return el if el.find_parent("table") is owner else None
        elif el.name in FIGURES:
            return None
    return None


class CellText(str):
    """A cell's text that also keeps the cell's markup in `html`, when it holds `<sup>`, `<sub>`, `<br>`, a
    table or a block element (else ""), so the shared reader can read the script boundary and the block
    break the flattened text loses (`10<sup>5</sup>` is `10⁵`, not `105`; `<p>10</p><p>kg</p>` breaks between
    the number and its unit, as the page does)."""
    html: str = ""
    wrapped: str = ""   # the markup with a line-end hyphen's raw newline kept (`Me-\net`), if any


_SCRIPTS = re.compile(
    r"<(?:su[pb]|br|table|p|div|li|ul|ol|dl|dt|dd|h[1-6]|blockquote|pre|section|article|figure|figcaption)[\s>/]",
    re.I)


def _text(td, markup: str | None = None, wrapped: str = "", inner: str | None = None) -> str:
    """A cell's text, read the way the page's text is (`views.text`): inputs, alt text and math. `markup`: the
    cell's inner HTML as written, when `td` has been changed since (its `<br>` tags read as newlines)."""
    s = td.decode_contents() if inner is None else inner
    out = CellText(views.text(s, alt=False).strip() or views.text(s).strip())
    if _SCRIPTS.search(markup if markup is not None else s):
        out.html = markup if markup is not None else s
    out.wrapped = wrapped
    return out


heading = tablereads.heading
heading_found = tablereads.heading_found
above = tablereads.above
above_all = tablereads.above_all
beside = tablereads.beside
beside_spanning = tablereads.beside_spanning


def section(
    table: Table, cell: Cell, repeated: Callable[[str], bool] | None = None, key=None,
) -> list[str]:
    """The labels of the section rows nearest above `cell`, top to bottom: the consecutive run of
    them closest to it ("1982" then "Age"), or [] when no section row is above it. With `repeated` (a test
    of a label), a row that writes one label that passes it in every cell (`tablereads.repeated_label`) is one
    too, and so is a row's own cells (`own_label`)."""
    return tablereads.section(table, cell, repeated, key if repeated is not None else "plain")


def label_rows(table: Table) -> dict[int, Cell]:
    """Each row whose only text is one cell in its first column, among two or more cells starting
    in it: a section header written as its label followed by empty cells."""
    return table.labels


def _labels(text: dict[Cell, str]) -> dict[int, Cell]:
    # Note: a label further right is a heading flattened beside empty cells ("| | Univariable | |"),
    # which covers only its own column; one after a row group's label is a gap in a data row.
    count: dict[int, int] = {}
    full_cell: dict[int, Cell | None] = {}
    for c, v in text.items():
        r = c[0]
        count[r] = count.get(r, 0) + 1
        if v.strip():
            full_cell[r] = None if r in full_cell else c
    return {
        r: c
        for r, c in full_cell.items()
        if c is not None and c[1] == 0 and count[r] > 1
    }


def spanning_rows(table: Table, cell: Cell) -> bool:
    """Whether `cell` covers more than one row."""
    return len(_covered(table, cell)[0]) > 1


def _covered(table: Table, cell: Cell) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """The rows and the columns `cell` covers."""
    return table.covers[cell]


def _grid(specs: list[list[tuple]]) -> Table | None:
    """Places cells on a grid, carrying rowspans down, then links each cell to its neighbors."""
    placed = tablegrid.place(specs)
    if placed is None:
        return None
    text, headings, figures, grid = placed
    rel, covers = tablegrid.links(text, grid)
    return Table(text, frozenset(headings), *rel, tuple(map(tuple, grid)), covers, _labels(text),
                 frozenset(figures))


def _span(value: str | int | None) -> int:
    """A span attribute as a positive int up to MAX_SPAN: 1 when missing or malformed."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 1
    return min(n, MAX_SPAN) if n > 0 else 1


def _fresh_soup(html: str):
    return _soup_of(htmltree._parse_readonly(html, True))


def _soup_of(root):
    """The tree of the reader's html5lib parse (`htmltree._parse`, the WHATWG algorithm) as a soup, which this
    module walks: one parse for the reader and the tables, so a stray `<` that html.parser reads as a tag
    start (`<td><High school</td>`) cuts a cell here only where it cuts one there."""
    import bs4

    soup = bs4.BeautifulSoup("", "html.parser")

    # iterative, not recursive: a page nested past Python's recursion limit (a thousand open elements) is
    # read like any other
    stack = [(root, soup, False)]
    while stack:
        el, parent, closing = stack.pop()
        if closing:                     # the element's tail follows its subtree
            if el.tail:
                parent.append(bs4.NavigableString(el.tail))
            continue
        if not isinstance(el.tag, str):   # a comment or processing instruction
            if el.tag is ET.Comment:
                parent.append(Comment(el.text or ""))
            if el.tail:
                parent.append(bs4.NavigableString(el.tail))
            continue
        tag = soup.new_tag(el.tag, attrs=dict(el.attrib))
        parent.append(tag)
        if el.text:
            tag.append(bs4.NavigableString(el.text))
        stack.append((el, parent, True))
        stack.extend((child, tag, False) for child in reversed(list(el)))
    return soup
