"""Where a cell sits among its headings and labels, read off a `tables.Table` grid: `heading` (the heading
cells a walk reaches), `above` and `beside` (the cells over and left of it, merged ones read through).
`tables` re-exports them.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Literal

from omni_parse_bench.reading import normalize

if TYPE_CHECKING:
    from omni_parse_bench.tables import Table

Cell = tuple[int, int]
Direction = Literal["up", "down", "left", "right"]


def heading(table: Table, cell: Cell, direction: Direction) -> frozenset[Cell]:
    """The heading cells reached walking from `cell` in `direction`, else the cells at the edge. The walk
    stays in the rows `cell` covers (for `left` and `right`) or the columns it covers (for `up`), so a
    cell that spans rows never leads it into another row. `cell` is not its own heading, and a heading cell
    that has no other heading on its walk is read at the edge like any other cell. An empty heading cell
    (a blank corner, a header row's gap) isn't a heading: the walk goes on."""
    step = getattr(table, direction)
    lane = 1 if direction == "up" else 0   # the rows (left, right) or columns (up) the walk must share
    mine = set(table.covers[cell][lane])
    seen, todo, headings, ends = set(), {cell}, set(), set()
    while todo:
        c = todo.pop()
        seen.add(c)
        if c != cell and c in table.headings and table.text.get(c, "").strip(): headings.add(c)
        if nxt := {n for n in step.get(c, ()) if mine & set(table.covers[n][lane])} - seen: todo |= nxt
        else: ends.add(c)
    return frozenset((headings or ends) - {cell})


# For a cell that covers one row (`left`, `right`) or one column (`up`) the walk of `heading` follows one
# neighbor at a time (the slot beside it in that row, or above it in that column): a chain. These caches hold,
# per table, direction and lane, the chain's next cell, and per test of a heading (`key`) what a walk finds.
_CHAIN: dict = {"table": None, "next": {}, "found": {}}


def _chain_next(table: Table, direction: Direction, lane: int, m: int, c: Cell) -> Cell | None | bool:
    """The one cell the walk from `c` goes to in lane `m`; None at the chain's end; False if it forks."""
    memo = _CHAIN["next"]
    key = (direction, m, c)
    if key not in memo:
        found = [n for n in getattr(table, direction).get(c, ()) if m in table.covers[n][lane]]
        memo[key] = found[0] if len(found) == 1 else (None if not found else False)
    return memo[key]


def heading_found(table: Table, cell: Cell, direction: Direction, pred, key) -> bool | None:
    """Whether `pred` accepts a cell of `heading(table, cell, direction)`: one of its headings, or, when it
    has none, one of the cells at the edge. Read once per cell of a chain (not once per walk) for a cell that
    covers one row or column; None for a cell that covers several (read `heading` itself)."""
    lane = 1 if direction == "up" else 0
    lanes = table.covers[cell][lane]
    if len(lanes) != 1:
        return None
    m = lanes[0] if isinstance(lanes, tuple) else next(iter(lanes))
    if _CHAIN["table"] is not table:
        _CHAIN.update(table=table, next={}, found={})
    found = _CHAIN["found"]
    path: list[Cell] = []
    c = cell
    while (direction, m, key, c) not in found:
        nxt = _chain_next(table, direction, lane, m, c)
        if nxt is False:
            return None
        path.append(c)
        if nxt is None:
            found[direction, m, key, c] = (False, False, c)    # (heading beyond, ok, edge)
            path.pop()
            break
        c = nxt
    for c in reversed(path):
        n = _chain_next(table, direction, lane, m, c)
        beyond_h, beyond_ok, edge = found[direction, m, key, n]
        is_head = n in table.headings and table.text.get(n, "").strip()
        ok = beyond_ok or (bool(is_head) and pred(n))
        found[direction, m, key, c] = (beyond_h or bool(is_head), ok, edge)
    has_head, ok, edge = found[direction, m, key, cell]
    if has_head:
        return ok
    return edge != cell and pred(edge)


def above(table: Table, cell: Cell, cols: tuple[int, ...] | None = None) -> list[Cell]:
    """The cells over `cell`'s columns (or over `cols`, some of them), top to bottom. An empty slot in a
    section row (`label_rows`) reads as the row's label: a section header written as its label and empty
    cells. Any other empty slot reads as the nearest non-empty cell to its left in its row: a heading over
    several columns written once, beside empty cells, as a printed table shows a merged heading."""
    rows, own = table.covers[cell]
    cols = own if cols is None else cols
    top = min(rows)
    run = _ABOVE.get(table, cols)
    while len(run.counts) <= top:
        run.extend(table)
    out = Above(run.out[:run.counts[top]])
    out.run, out.count = run, run.counts[top]
    return out


class Above(list):
    """The cells over a cell, with the run they are the first `count` of (`run.out`): a reading that goes over
    them in order may keep its state on the run for the cells that follow (`run.greedy`)."""

    run: _AboveRun
    count: int


class _AboveRun:
    """The cells over some columns of one table read row by row, kept for the table: the cells over row `r`
    are the first `counts[r]` of `out`, so each row is read once however many cells ask (a cell asks for the
    rows above it, which are the rows above the cell before it, and one more)."""

    def __init__(self, table: Table, cols: tuple[int, ...]) -> None:
        self.cols = cols
        self.out: list[Cell] = []
        self.seen: set[Cell] = set()
        self.greedy: dict = {}    # the readings kept for the cells over each row (see `Above`)
        self.counts = [0]    # counts[r]: how many of `out` lie over row r (rows 0 to r - 1)

    def extend(self, table: Table) -> None:
        """Read the next row."""
        r = len(self.counts) - 1
        labels = table.labels
        for c in self.cols:
            x = table.grid[r][c]
            if _empty(table, x):
                x = labels[r] if r in labels else _filled(table, ((r, j) for j in range(c - 1, -1, -1)))
            if x is not None and x not in self.seen:
                self.seen.add(x)
                self.out.append(x)
        self.counts.append(len(self.out))


class _AboveRuns:
    """The `_AboveRun` of each columns tuple of the table last read."""

    def __init__(self) -> None:
        self.table: Table | None = None
        self.runs: dict[tuple[int, ...], _AboveRun] = {}

    def get(self, table: Table, cols: tuple[int, ...]) -> _AboveRun:
        if self.table is not table:
            self.table, self.runs = table, {}
        run = self.runs.get(cols)
        if run is None:
            run = self.runs[cols] = _AboveRun(table, tuple(cols))
        return run


_ABOVE = _AboveRuns()


def above_all(table: Table, cell: Cell) -> list[Cell]:
    """The cells over every column `cell` covers (the headings that cover its whole span), top to bottom."""
    cols = table.covers[cell][1]
    first = above(table, cell, cols[:1])
    rest = [set(above(table, cell, cols[i:i + 1])) for i in range(1, len(cols))]
    return [x for x in first if all(x in r for r in rest)]


def beside(table: Table, cell: Cell) -> list[Cell]:
    """The cells to the left of `cell` in its rows, left to right. An empty slot reads as the nearest
    non-empty cell above it in its column, up to the header: a row label over several rows written
    once, above empty cells, as a printed table shows a merged label."""
    rows, cols = table.covers[cell]
    run = _BESIDE.get(table, rows)
    left = min(cols)
    while len(run.counts) <= left:
        run.extend(table)
    return run.out[:run.counts[left]]


def beside_spanning(table: Table, cell: Cell) -> list[Cell]:
    """The cells of `beside(table, cell)` that cover more than one row (the row groups), read from the run's
    state: the cells of one table that share their rows read each column once, not once each."""
    rows, cols = table.covers[cell]
    run = _BESIDE.get(table, rows)
    left = min(cols)
    while len(run.counts) <= left:
        run.extend(table)
    n = run.counts[left]
    while run.checked < n:
        x = run.out[run.checked]
        if len(table.covers[x][0]) > 1:
            run.spanning.append(x)
        run.checked += 1
        run.spanning_counts.append(len(run.spanning))
    return run.spanning[:run.spanning_counts[n - 1]] if n else []


class _BesideRun:
    """The cells beside a column of some rows of one table read column by column, kept for the table: the
    cells left of column `c` are the first `counts[c]` of `out` (the same run as `_AboveRun`, across)."""

    def __init__(self, rows: tuple[int, ...]) -> None:
        self.rows = rows
        self.out: list[Cell] = []
        self.seen: set[Cell] = set()
        self.counts = [0]    # counts[c]: how many of `out` lie left of column c (columns 0 to c - 1)
        self.spanning: list[Cell] = []
        self.spanning_counts: list[int] = []    # per cell of `out` read so far: how many spanning ones so far
        self.checked = 0

    def extend(self, table: Table) -> None:
        """Read the next column."""
        c = len(self.counts) - 1
        for r in self.rows:
            x = table.grid[r][c]
            if _empty(table, x):
                x = _filled(table, ((i, c) for i in range(r - 1, -1, -1)), stop=table.headings)
            if x is not None and x not in self.seen:
                self.seen.add(x)
                self.out.append(x)
        self.counts.append(len(self.out))


class _BesideRuns:
    """The `_BesideRun` of each rows tuple of the table last read."""

    def __init__(self) -> None:
        self.table: Table | None = None
        self.runs: dict[tuple[int, ...], _BesideRun] = {}

    def get(self, table: Table, rows: tuple[int, ...]) -> _BesideRun:
        if self.table is not table:
            self.table, self.runs = table, {}
        run = self.runs.get(rows)
        if run is None:
            run = self.runs[rows] = _BesideRun(tuple(rows))
        return run


_BESIDE = _BesideRuns()


def _empty(table: Table, x: Cell | None) -> bool:
    return x is None or not table.text[x].strip()


def _filled(table: Table, slots, stop: frozenset[Cell] = frozenset()) -> Cell | None:
    """The first non-empty cell along `slots`; None at a cell in `stop` or when there is none."""
    for r, c in slots:
        x = table.grid[r][c] if c < len(table.grid[r]) else None
        if x in stop: return None
        if not _empty(table, x): return x
    return None


# The reading of each row of one table for `section`, kept while the same table is read: a row's label does
# not depend on the cell asked about.
_ROWS: dict = {"table": None, "rows": {}}


def _row(table: Table, r: int, repeated: Callable[[str], bool] | None, key) -> tuple[Cell | None, bool]:
    """The section label of row `r` (None when it has none) and whether the row holds any text."""
    memo = None
    if key is not None:
        if _ROWS["table"] is not table:
            _ROWS.update(table=table, rows={})
        memo = _ROWS["rows"]
        if (key, r) in memo:
            return memo[key, r]
    labels = table.labels
    width = len(table.grid[0]) if table.grid else 0
    label = labels.get(r)
    if label is None:
        across = {x for x in table.grid[r] if x is not None}
        if len(across) == 1 and (x := next(iter(across)))[0] == r and table.text[x].strip() and width > 1:
            label = x
        elif repeated is not None:
            label = repeated_label(table, r, repeated)
        if label is None:
            label = own_label(table, r)
    has_text = label is None and any(x is not None and table.text[x].strip() for x in table.grid[r])
    if memo is not None:
        memo[key, r] = (label, has_text)
    return label, has_text


def section(
    table: Table, cell: Cell, repeated: Callable[[str], bool] | None = None, key=None,
) -> list[str]:
    """The labels of the section rows nearest above `cell`, top to bottom: the consecutive run of
    them closest to it ("1982" then "Age"), or [] when no section row is above it. A row's own
    cells may read as its label too (`own_label`). With `repeated` (a test of a label), a row that writes
    one label that passes it in every cell (`repeated_label`) is one too. `key` names `repeated` (a hashable
    that is equal for equal tests): the rows are then read once per table, not once per cell."""
    top = min(table.covers[cell][0])
    if key is not None:
        return _section_indexed(table, top, repeated, key)
    run: list[str] = []
    for r in range(top - 1, -1, -1):
        label, has_text = _row(table, r, repeated, key)
        if label is None:
            # Note: a blank spacer row between two section rows doesn't end their run.
            if run and has_text: break
            continue
        run.insert(0, table.text[label])
    return run


def _section_indexed(table: Table, top: int, repeated, key) -> list[str]:
    """`section` for the rows above row `top`, read from two pointers per row kept for the table (the run is
    walked by its own rows, not by every row above the cell): `prev[r]` is the nearest section row above row
    `r` (-1 for none) and `stop[r]` the nearest row above it that is a section row or holds text. A run
    starts at the nearest section row above `top`, then goes up while the next row with a label or text is a
    section row too: a blank row between two section rows does not end it (as in `section`)."""
    _row(table, 0, repeated, key)    # (binds the table's memo)
    index = _ROWS.setdefault("index", {})
    if index.get("table") is not table:
        index.clear()
        index["table"] = table
    entry = index.get(key)
    if entry is None:
        prev, stop, labels = [], [], []
        last_label = last_stop = -1
        for r in range(len(table.grid)):
            prev.append(last_label)
            stop.append(last_stop)
            label, has_text = _row(table, r, repeated, key)
            labels.append(label)
            if label is not None:
                last_label = last_stop = r
            elif has_text:
                last_stop = r
        entry = index[key] = (prev, stop, labels)
    prev, stop, labels = entry
    run: list[str] = []
    r = prev[top] if 0 <= top < len(prev) else -1
    if top >= len(prev):
        r = max((i for i, x in enumerate(labels) if x is not None), default=-1)
    while r >= 0:
        run.append(table.text[labels[r]])
        r = stop[r]
        if r >= 0 and labels[r] is None:
            break
    run.reverse()
    return run


def own_label(table: Table, r: int) -> Cell | None:
    """The label of row `r` read from the cells that start in it (cells a rowspan carries in do not count):
    one own cell that spans two or more columns and reaches the last one (the carried cells holding the rest),
    or a lone own cell in the first column (the reference's (ii)), or an own first cell holding the only text
    among two or more own cells. A lone one-column own cell right of a carried cell is data, not a label."""
    width = len(table.grid[0]) if table.grid else 0
    own = sorted({x for x in table.grid[r] if x is not None and x[0] == r}, key=lambda x: x[1])
    if not own: return None
    if len(own) == 1:
        cols = table.covers[own[0]][1]
        # Note: it reaches the last column when every slot right of it is a carried cell's: a colspan that
        # overlaps a rowspan holds the free slots up to it (WHATWG), and a merged label there is still the
        # row's label.
        reaches = all(table.grid[r][c] is not None for c in range(max(cols) + 1, width))
        return (
            own[0] if (cols[0] == 0 or (len(cols) > 1 and reaches)) and table.text[own[0]].strip() else None
        )
    full = [x for x in own if table.text[x].strip()]
    return own[0] if len(full) == 1 and full[0] == own[0] else None


def repeated_label(table: Table, r: int, wanted: Callable[[str], bool]) -> Cell | None:
    """The first cell of row `r` when the row writes one label in each cell instead of merging it, and
    `wanted` accepts that label: every slot is a cell that starts in the row and covers no other, and all
    fold to one string. Any other repeated row (`Yes Yes`, `0 0`) is data: only a test that names the label
    reads its row as a section."""
    row = table.grid[r]
    if len(row) < 2 or any(x is None or x[0] != r or len(table.covers[x][0]) > 1 for x in row): return None
    folded = {normalize.fold(table.text[x]) for x in row}
    return row[0] if len(folded) == 1 and "" not in folded and wanted(table.text[row[0]]) else None
