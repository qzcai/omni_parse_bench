"""The table grid: where each cell of a table sits (`place`) and which cells it neighbors (`links`).

Pure structure, no HTML: `tables._grid` builds the `Table`. A cell is its
top-left grid position `(row, column)`; a spec is `(text, rowspan, colspan, is_heading[, has_figure])`.
"""
from __future__ import annotations

Cell = tuple[int, int]

_STEPS = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
_EMPTY: frozenset[Cell] = frozenset()


def place(specs: list[list[tuple]]) -> tuple[
    dict[Cell, str], set[Cell], set[Cell], list[list[Cell | None]],
] | None:
    """Places cells on a grid, carrying rowspans down: the text, headings and figure cells and the grid
    (padded to its used width), or None when there is no cell or no used slot. The table model is the
    browser's (`_place_row`)."""
    text: dict[Cell, str] = {}
    headings: set[Cell] = set()
    figures: set[Cell] = set()
    grid: list[list[Cell | None]] = []
    carried: list[tuple[Cell, int] | None] = []   # per column: a rowspan still running down

    def carry(col: int) -> Cell:
        cell, left = carried[col]
        carried[col] = (cell, left - 1) if left > 1 else None
        return cell

    for r, row in enumerate(specs):
        grid.append(_place_row(r, row, carried, carry, text, headings, figures))
    while any(carried):
        grid.append([carry(c) if carried[c] is not None else None for c in range(len(carried))])

    width = 0
    for row in grid:
        for c in range(len(row) - 1, -1, -1):
            if row[c] is not None:
                if c + 1 > width:
                    width = c + 1
                break
    if not text or width == 0:
        return None
    for i, row in enumerate(grid):
        if len(row) < width:
            grid[i] = row + [None] * (width - len(row))
        elif len(row) > width:
            grid[i] = row[:width]
    return text, headings, figures, grid


def links(text: dict[Cell, str], grid: list[list[Cell | None]]) -> tuple[
    tuple[dict[Cell, frozenset[Cell]], ...], dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]],
]:
    """Each cell's neighbors up, down, left and right (in that order), and the rows and columns each cell
    covers."""
    height = len(grid)
    width = len(grid[0]) if grid else 0

    if height and width and len(text) == height * width:
        up: dict[Cell, frozenset[Cell]] = {}
        down: dict[Cell, frozenset[Cell]] = {}
        left: dict[Cell, frozenset[Cell]] = {}
        right: dict[Cell, frozenset[Cell]] = {}
        covers: dict[Cell, tuple[tuple[int, ...], tuple[int, ...]]] = {}
        h_1 = height - 1
        w_1 = width - 1
        col_tuples = [(c,) for c in range(width)]
        for r in range(height):
            rt = (r,)
            row = grid[r]
            prev_row = grid[r - 1] if r > 0 else None
            next_row = grid[r + 1] if r < h_1 else None
            for c in range(width):
                cell = row[c]
                up[cell] = frozenset((prev_row[c],)) if prev_row is not None else _EMPTY
                down[cell] = frozenset((next_row[c],)) if next_row is not None else _EMPTY
                left[cell] = frozenset((row[c - 1],)) if c > 0 else _EMPTY
                right[cell] = frozenset((row[c + 1],)) if c < w_1 else _EMPTY
                covers[cell] = (rt, col_tuples[c])
        return (up, down, left, right), covers

    # Note: neighbors are read off the slots each cell holds, not the spans it declares: the grid, not the
    # HTML, is what the tests read.
    rel_up: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_down: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_left: dict[Cell, set[Cell]] = {c: set() for c in text}
    rel_right: dict[Cell, set[Cell]] = {c: set() for c in text}
    rows_of: dict[Cell, set[int]] = {}
    cols_of: dict[Cell, set[int]] = {}
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell is None:
                continue
            rows_of.setdefault(cell, set()).add(r)
            cols_of.setdefault(cell, set()).add(c)
            if r > 0 and grid[r - 1][c] != cell:
                rr = r - 1
                while rr >= 0:
                    if (x := grid[rr][c]) is not None and x != cell:
                        rel_up[cell].add(x)
                        break
                    rr -= 1
            if r + 1 < height and grid[r + 1][c] != cell:
                rr = r + 1
                while rr < height:
                    if (x := grid[rr][c]) is not None and x != cell:
                        rel_down[cell].add(x)
                        break
                    rr += 1
            if c > 0 and row[c - 1] != cell:
                cc = c - 1
                while cc >= 0:
                    if (x := row[cc]) is not None and x != cell:
                        rel_left[cell].add(x)
                        break
                    cc -= 1
            if c + 1 < width and row[c + 1] != cell:
                cc = c + 1
                while cc < width:
                    if (x := row[cc]) is not None and x != cell:
                        rel_right[cell].add(x)
                        break
                    cc += 1
    covers = {x: (tuple(sorted(rows_of[x])), tuple(sorted(cols_of[x]))) for x in rows_of}
    return tuple(
        {c: frozenset(v) if v else _EMPTY for c, v in d.items()}
        for d in (rel_up, rel_down, rel_left, rel_right)
    ), covers


def _place_row(r, row, carried, carry, text, headings, figures) -> list[Cell | None]:
    """One row of the grid by the WHATWG table model: the slots a rowspan still holds are taken first, then
    each cell takes the first free slot from where the last one ended. A cell that reaches over a slot already
    taken leaves it to its holder, whose rowspan is never cut short; the cell holds the free slots it
    covers."""
    slots: list[Cell | None] = (
        [carry(c) if carried[c] is not None else None for c in range(len(carried))] if carried else []
    )
    col = 0
    for item in row:
        if len(item) == 5:
            t, rowspan, colspan, is_heading, has_fig = item
        else:
            t, rowspan, colspan, is_heading = item
            has_fig = False
        while col < len(slots) and slots[col] is not None: col += 1
        cell = (r, col)
        text[cell] = t
        if is_heading: headings.add(cell)
        if has_fig: figures.add(cell)
        end = col + colspan
        slots.extend([None] * (end - len(slots)))
        carried.extend([None] * (end - len(carried)))
        for c in range(col, end):
            if slots[c] is None:
                slots[c] = cell
                carried[c] = (cell, rowspan - 1) if rowspan > 1 else None
        col = end
    return slots
