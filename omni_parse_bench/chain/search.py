"""The window search: the sparse edit-distance rows of the gold's cells against the output's cells, and the
windows it yields.

`_search` is the one dynamic program (OSA over cells, an exact cell touched by no edit, a deleted gold word
priced as a bundle); `_Rows` holds its row transitions and the deterministic count of relaxations the work
budget reads; `_collect_windows` runs it in each cell group of the output and keeps the cheapest window of
each identity. `chain._windows` decides what to search and filters the result.
"""
from __future__ import annotations

import bisect
import re
from collections.abc import Callable, Iterator

from .. import work
from . import equiv
from .core import EXACT, INF, Cell, Window
from .cost import _sub
from ..reading.reader import CONTENT, MARK, Token

Row = dict[int, dict[int, int]]


def _gone(spec: bool, g: Cell) -> int:
    """What deleting the gold's cell `g` costs: INF when no edit touches it."""
    if g.role:
        return g.role
    # a gold Mark is protected
    return (
        INF if g.kind in EXACT or g.glue
        or (spec and g.kind == "m" and not g.sym.isspace()) else (0 if g.free else 1)
    )


# A window takes in at most this many free cells (blanks, breaks, raised marks) in a row between two cells it
# matches or starts and ends on: a longer run is a wall the claim is not found across (law `free_run`).
FREE_RUN = 64

# A window that is not the whole unit starts on the cell it first matches or at most this many free cells
# before it: a window that opens on more of them reads the same text (law `free_run`).
LEADING_FREE = 3


class _Rows:
    """The search's row transitions over the output's cells `b`: a relaxation (counted, the deterministic
    measure of the search's work) and the insertions of the output's cells along a row."""

    def __init__(self, b: list[Cell], k: int, spec_ins: bool) -> None:
        self.b, self.k, self.spec_ins = b, k, spec_ins
        self.states = 0

    def relax(self, row: Row, j: int, c: int, st: int) -> None:
        self.states += 1
        d = row.setdefault(j, {})
        if c < d.get(st, INF):
            d[st] = c

    def close(self, row: Row, cap: int = 0, whole_run: bool = True) -> None:
        """Insertions of the output's cells along the row; at most `cap` free in a row (`FREE_RUN` if 0)."""
        cap = cap or FREE_RUN
        b, n, k, spec_ins = self.b, len(self.b), self.k, self.spec_ins
        # (the states the row holds on entry: an insertion run starts from those, not from the states it
        # writes, or each would restart the count of free cells and the bound would be no bound)
        written: dict[tuple[int, int], int] = {}    # (offset, start) the run wrote: what it held (INF: none)
        for j0 in sorted(row):
            for st, c0 in list(row[j0].items()):
                if written and (was := written.get((j0, st))) is not None:
                    if was == INF:
                        continue
                    c0 = was
                j, c = j0, c0
                free = 0    # the free cells this insertion run has taken in a row
                while j < n:
                    # Note: a later cell of a raised run is free only inserted with the run (`Cell.tail`)
                    gratis = b[j].free and not (b[j].tail and j == j0)
                    if gratis:
                        free += 1
                        if free > cap:
                            break
                    else:
                        free = 0
                    c += (
                        0 if gratis
                        else (
                            INF if b[j].kind in EXACT
                            or (
                                b[j].glue and not (
                                    b[j].kind == "y" and b[j].between and not b[j].touch and spec_ins
                                )
                            ) else 1
                        )
                    )
                    if c > k:
                        break
                    j += 1
                    self.states += 1
                    if whole_run and j < n and b[j].tail:
                        continue    # a raised run is inserted whole: no state stops inside it (`Cell.tail`)
                    d = row.setdefault(j, {})
                    held = d.get(st, INF)
                    if held <= c:
                        break
                    written.setdefault((j, st), held)
                    d[st] = c


def _swappable(c: Cell) -> bool:
    """A gold letter an adjacent swap may move: a plain letter, or a later letter of a word glued after digits
    (kind `y` not glued: only the digit run and the letter touching it are protected). The page's
    letters carry no protection of their own: the swap moves them with the gold's."""
    return c.kind == "c" or (c.kind == "y" and not c.glue)


_FOOTNOTE_MARKS = frozenset("\u2020\u2021*\u00a7\u00b6")    # † ‡ * § ¶


def _whole_run(g: Cell, nxt: Cell | None = None) -> bool:
    """Whether the output's raised run is one atom beside the gold cell `g` (`nxt` the gold cell after it):
    it is, except where the gold has plain footnote marks (1 to 3 of `† ‡ * § ¶`, marks under
    present-text.md): a part of a raised run of marks meets those (`178.3**` is found in
    `178.3 <sup>***</sup>`). A gold of digits or letters meets a raised run whole or not at all
    (`Quartile2` is not found in `Quartile<sup>e2</sup>`)."""
    return g.sym not in _FOOTNOTE_MARKS and (nxt is None or nxt.sym not in _FOOTNOTE_MARKS)


def _search_k0(
    a: list[Cell], b: list[Cell], *, whole: bool, rules: frozenset[str],
) -> list[tuple[int, int, int]]:
    """Exact fast path of `_search` for `k == 0` when no 0-cost bundle deletion can fire."""
    m, n = len(a), len(b)
    spec = "quantity_spec" in rules
    states = 0
    row: dict[int, dict[int, None]] = {}
    if whole:
        row[0] = {0: None}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: None}

    def close0(r: dict[int, dict[int, None]], cap: int, whole_run: bool = True) -> None:
        nonlocal states
        written: set[tuple[int, int]] = set()
        for j0 in sorted(r):
            if j0 >= n or not b[j0].free:
                continue
            for st in list(r[j0]):
                if written and (j0, st) in written:
                    continue
                j = j0
                free = 0
                while j < n:
                    bj = b[j]
                    if not (bj.free and not (bj.tail and j == j0)):
                        break
                    free += 1
                    if free > cap:
                        break
                    j += 1
                    states += 1
                    if whole_run and j < n and b[j].tail:
                        continue    # a raised run is inserted whole: no state stops inside it (`Cell.tail`)
                    d = r.get(j)
                    if d is None:
                        r[j] = {st: None}
                        written.add((j, st))
                    elif st in d:
                        break
                    else:
                        d[st] = None
                        written.add((j, st))

    close0(row, FREE_RUN if whole else LEADING_FREE)
    for i in range(m):
        g = a[i]
        dg0 = _gone(spec, g) == 0
        g_plain_c = (
            g.kind == "c" and not (g.caps or g.apart or g.glue or g.capital_i)
            and type(g.sym) is str and g.sym.isascii()
        )
        g_sym = g.sym
        new: dict[int, dict[int, None]] = {}
        for j, d in row.items():
            if dg0:
                states += len(d)
                nd = new.get(j)
                if nd is None:
                    new[j] = dict(d)
                else:
                    nd.update(d)
            if j < n:
                bj = b[j]
                if g_plain_c and bj.kind == "c" and not (bj.apart or bj.glue):
                    sub0 = g_sym == bj.sym
                else:
                    sub0 = _sub(g, bj, rules) == 0
                if sub0:
                    states += len(d)
                    nd = new.get(j + 1)
                    if nd is None:
                        new[j + 1] = dict(d)
                    else:
                        nd.update(d)
        close0(new, FREE_RUN, _whole_run(g, a[i + 1] if i + 1 < m else None))
        row = new
        if not row:
            work.add("search_states", states)
            return []
    work.add("search_states", states)
    work.check_search(m, n, states)
    if whole:
        return [(0, n, 0)] if n in row and 0 in row[n] else []
    return [(st, j, 0) for j, d in row.items() if j == 0 or b[j - 1].end for st in d]


def _search(a: list[Cell], b: list[Cell], k: int, *, whole: bool, osa: bool, rules: frozenset[str]) -> list[
    tuple[int, int, int]
]:
    """(start, end, cost) of each window of `b` (cell offsets) within `k` of `a`: starting at a cell a
    window may start before, ending after one it may end after; `whole` takes `b` entire. One row per cell of
    `a`, kept sparse: for each offset of `b`, the starts whose cost is at most `k`."""
    if k == 0 and ("space_charged" in rules or not any(c.bundle != (0, 0) for c in a)):
        return _search_k0(a, b, whole=whole, rules=rules)
    m, n = len(a), len(b)
    spec = "quantity_spec" in rules
    # a letter inserted after the first of a unit's letters glues to that letter, not to the Number
    spec_ins = spec and "space_charged" in rules
    dp = _Rows(b, k, spec_ins)
    relax, close = dp.relax, dp.close
    row: Row = {}
    if whole:
        row[0] = {0: 0}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: 0}
    # each row before the page's insertions along it: a deleted word follows a match
    raw: list[Row] = [{j: dict(d) for j, d in row.items()}]
    close(row, FREE_RUN if whole else LEADING_FREE)
    prev2: Row = {}

    pending: dict[int, Row] = {}
    for i in range(1, m + 1):
        g = a[i - 1]
        dg = _gone(spec, g)
        new: Row = {}
        due = pending.pop(i, {})
        if i < m:
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        if g.bundle != (0, 0):
            before, after = g.bundle
            # W4 under SP: the gold blank deleted with its word costs its one
            blank = 1 if "space_charged" in rules else 0
            if (
                before and (
                    cost := blank + sum(_gone(spec, a[x]) for x in range(i - 1 - before, i - 1))
                ) < INF
            ):
                for j, d in raw[i - 1 - before].items():  # the word before the blank goes with it
                    for st, c in d.items():
                        if c + cost <= k:
                            relax(new, j, c + cost, st)
            if after and (cost := blank + sum(_gone(spec, a[x]) for x in range(i, i + after))) < INF:
                for j, d in raw[i - 1].items():  # the word after the blank goes with it
                    for st, c in d.items():
                        if c + cost <= k:
                            relax(pending.setdefault(i + after, {}), j, c + cost, st)
        for j, d in row.items():
            sub = None  # g against b[j]: one price for every state at j
            for st, c in d.items():
                if c + dg <= k:
                    relax(new, j, c + dg, st)
                if j < n:
                    if sub is None:
                        sub = _sub(g, b[j], rules)
                    if (cs := c + sub) <= k:
                        relax(new, j + 1, cs, st)
        if osa and i >= 2 and _swappable(g) and _swappable(a[i - 2]) and g.sym != a[i - 2].sym:
            for j, d in prev2.items():
                if (
                    j + 1 < n
                    and b[j].kind in ("c", "y")
                    and b[j + 1].kind in ("c", "y")
                    and b[j].sym == g.sym
                    and b[j + 1].sym == a[i - 2].sym
                ):
                    for st, c in d.items():
                        if c + 1 <= k:
                            relax(new, j + 2, c + 1, st)
        raw.append({j: dict(d) for j, d in new.items()})
        close(new, 0, _whole_run(g, a[i] if i < m else None))
        # the gold ends with a deleted word: no letter of the page may be inserted after it (that is a merge,
        # not a deletion)
        if i == m:
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        prev2, row = row, new
        if not row and not pending:
            work.add("search_states", dp.states)
            return []
    work.add("search_states", dp.states)
    work.check_search(m, n, dp.states)
    if whole:
        return [(0, n, row[n][0])] if n in row and 0 in row[n] else []
    return [(st, j, c) for j, d in row.items() if j == 0 or b[j - 1].end for st, c in d.items()]


# A group shorter than this many cells is searched whole: slicing it saves less than finding the slices costs.
_SLICE_MIN_CELLS = 2000

# Slices that cover more than this share of a group are not worth it: the group is searched whole.
_SLICE_MAX_SHARE = 0.5

_KEY_BASE, _FREE_KEY_BASE = 0xE000, 0xF0000    # an anchor letter's code: on a held cell, on a free cell
_OTHER, _FREE_OTHER = "\x00", "\x01"            # a cell that matches no anchor letter: held, free


def _anchor_letter(c: Cell) -> bool:
    """A gold cell an anchor may hold: a plain letter that no edit costs nothing to delete, swap away or
    bundle away (`_gone` is 1), and that `_sub` prices 0 only against an output cell whose symbol is the same
    letter, in either case. See `_anchor_slices`."""
    return (
        c.kind == "c" and type(c.sym) is str and c.sym.isalpha() and len(c.sym.lower()) == 1
        and not (c.glue or c.free or c.apart or c.role) and c.bundle == (0, 0)
    )


def _anchor_runs(a: list[Cell], k: int) -> list[tuple[int, int]]:
    """Disjoint, non-adjacent runs of `_anchor_letter`s of the gold, as (start, length): each maximal run, and
    while there are fewer than k + 1 of them, the longest run that can be split into two of at least
    `_ANCHOR_MIN` letters, with the one letter between them left out (so no swap takes a letter of each)."""
    m = len(a)
    runs: list[tuple[int, int]] = []
    x = 0
    while x < m:
        if _anchor_letter(a[x]):
            y = x
            while y < m and _anchor_letter(a[y]):
                y += 1
            runs.append((x, y - x))
            x = y
        else:
            x += 1
    while len(runs) <= k:
        p, n = max(runs, key=lambda r: (r[1], -r[0]), default=(0, 0))
        if n < 2 * _ANCHOR_MIN + 1:
            break
        h = (n - 1) // 2
        runs.remove((p, n))
        runs += [(p, h), (p + h + 1, n - h - 1)]
    return sorted(runs)


# The shortest run a split leaves: a run of one letter matches nearly everywhere.
_ANCHOR_MIN = 2


def _build_anchor_index(b: list[Cell]) -> tuple[list[int], str, list[int], frozenset[str]]:
    """Precompute per-group anchor search structures once for a cell group `b`:
    - `nf`: prefix sums of non-free cells (`nf[i]` = held cells in `b[:i]`);
    - `nonfree_chars`: lowercase single-char symbols of non-free cells (others as `\\x00`);
    - `nonfree_pos`: index in `b` of each character in `nonfree_chars`;
    - `free_letters`: set of lowercase single-char symbols present on free cells of `b`."""
    nf = [0]
    chars: list[str] = []
    pos: list[int] = []
    free_letters: set[str] = set()
    acc = 0
    for i, c in enumerate(b):
        sym = c.sym
        if c.free:
            nf.append(acc)
            if type(sym) is str:
                low = sym.lower()
                if len(low) == 1:
                    free_letters.add(low)
        else:
            acc += 1
            nf.append(acc)
            if type(sym) is str:
                low = sym.lower()
                chars.append(low if len(low) == 1 else "\x00")
            else:
                chars.append("\x00")
            pos.append(i)
    return nf, "".join(chars), pos, frozenset(free_letters)


def _anchor_slices(
    a: list[Cell], b: list[Cell], k: int,
    index: tuple[list[int], str, list[int], frozenset[str]] | None = None,
) -> list[tuple[int, int]] | None:
    """The cell ranges of `b` that hold every window `_search(a, b, k)` returns, or None when the gold has too
    few anchors to tell (the group is then searched whole).

    An anchor is a run of gold cells that are `_anchor_letter`s (`_anchor_runs`): the runs are disjoint and no
    two are adjacent. Take any path of the search within `k`. An edit that costs c > 0 touches at most c
    anchors: a substitution, a deletion and an insertion between two of an anchor's cells touch one; a swap
    moves two adjacent letters, so at most one anchor; a deleted word (`bundle`) costs at least one for each
    anchor letter it takes. So among any k + 1 anchors one is untouched: each of its letters meets an output
    cell at cost 0, which `_sub` gives only for the same letter (`o.sym == g.sym` or `o.sym.lower() == g.sym`,
    so equal under `lower()`), and only free cells (inserted for 0) lie between them. The anchor's regex
    below finds every such run. From that run's first cell x, the window's start has at most p + k held (not
    free) cells before x (p gold cells before the anchor, each meeting at most one; at most k inserted), and
    its end at most m - p + k held cells from x on.

    Which k + 1 anchors is free; those found in the fewest places give the smallest ranges. A window's cost
    depends only on the cells it covers (`_search` reads nothing outside them), so searching each range alone
    finds exactly the windows the whole group gives, with the same costs."""
    m = len(a)
    runs = _anchor_runs(a, k)
    if len(runs) <= k:
        return None
    if index is None:
        index = _build_anchor_index(b)
    nf, nonfree_chars, nonfree_pos, free_letters = index
    found = []      # (where each anchor could match untouched, its start, its length)
    fallback_runs: list[tuple[int, int]] = []
    for p, n in runs:
        word = "".join(a[i].sym.lower() for i in range(p, p + n))
        if free_letters.isdisjoint(word):
            hits: list[int] = []
            at = nonfree_chars.find(word)
            while at >= 0:
                hits.append(nonfree_pos[at])
                at = nonfree_chars.find(word, at + 1)
            found.append((hits, p, n))
        else:
            fallback_runs.append((p, n))
    if fallback_runs:
        letters = sorted({a[i].sym.lower() for p, n in fallback_runs for i in range(p, p + n)})
        code = {ch: i for i, ch in enumerate(letters)}
        keys: dict = {}
        other = (_OTHER, _FREE_OTHER)
        for sym in {c.sym for c in b}:
            num = code.get(sym.lower() if type(sym) is str else None)
            keys[sym] = other if num is None else (chr(_KEY_BASE + num), chr(_FREE_KEY_BASE + num))
        text = "".join(keys[c.sym][c.free] for c in b)
        gap = f"[{_FREE_OTHER}{chr(_FREE_KEY_BASE)}-{chr(_FREE_KEY_BASE + len(letters) - 1)}]*"
        for p, n in fallback_runs:
            pattern = gap.join(
                f"[{chr(_KEY_BASE + code[a[i].sym.lower()])}{chr(_FREE_KEY_BASE + code[a[i].sym.lower()])}]"
                for i in range(p, p + n)
            )
            hits = [h.start() for h in re.finditer(f"(?=(?:{pattern}))", text)]
            found.append((hits, p, n))
    spans: list[tuple[int, int]] = []
    for hits, p, _ in sorted(found, key=lambda f: (len(f[0]), -f[2], f[1]))[: k + 1]:
        before, after = p + k, m - p + k
        for x in hits:
            lo = bisect.bisect_left(nf, nf[x] - before)
            hi = bisect.bisect_right(nf, nf[x] + after) - 1
            spans.append((lo, hi))
    spans.sort()
    merged: list[tuple[int, int]] = []
    for lo, hi in spans:
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def _group_triples(
    a: list[Cell], b: list[Cell], k: int, osa: bool, rules: frozenset[str],
    index: tuple[list[int], str, list[int], frozenset[str]] | None = None,
) -> tuple[list[tuple[int, int, int]], bool]:
    """`_search(a, b, k)` of one cell group, and whether it was read in slices (`_anchor_slices`): the same
    windows and costs, in slice order rather than the order of the whole search."""
    if len(b) >= _SLICE_MIN_CELLS and equiv.current() is None:
        slices = _anchor_slices(a, b, k, index=index)
        if slices is not None and sum(hi - lo for lo, hi in slices) <= _SLICE_MAX_SHARE * len(b):
            triples = []
            for lo, hi in slices:
                part = _search(a, b[lo:hi], k, whole=False, osa=osa, rules=rules)
                triples += [(lo + s, lo + e, c) for s, e, c in part]
            return triples, True
    return _search(a, b, k, whole=False, osa=osa, rules=rules), False


def _ties(placed: list[tuple[tuple, Window]]) -> bool:
    """Whether the windows of one group leave a choice to the order they come in: an identity with two windows
    at its lowest cost (`_collect_windows` keeps the first), or two identities over the same tokens (the sort
    by tokens keeps them in the order they were found)."""
    best: dict[tuple, int] = {}
    count: dict[tuple, int] = {}
    for key, w in placed:
        if key not in best or w.cost < best[key]:
            best[key], count[key] = w.cost, 1
        elif w.cost == best[key]:
            count[key] += 1
    if any(n > 1 for n in count.values()):
        return True
    spans = [(key[0], key[1]) for key in best]
    return len(set(spans)) != len(spans)


def _collect_windows(
    a: list[Cell], b: list[Cell], out: list[Token], k: int, whole: bool, rules: frozenset[str],
    ok: Callable[[Window], bool] | None = None,
) -> dict[tuple, Window]:
    """The cheapest window of each identity (the content tokens it covers; inside a word, also where its first
    and last letters sit), searched in each cell group of `b` alone. A long group may be read in slices
    (`_anchor_slices`), which finds the same windows; where the order they come in could then pick another
    of two equal windows (`_ties`), the group is searched whole instead, so the result is the same.

    With `ok` (a caller that needs to know only whether a window passes it) the search stops at the first
    window of a group read whole that costs nothing (no window is cheaper) and passes `ok`: the dict then
    holds that window, and the windows found before it."""
    found: dict[tuple[int, int], Window] = {}
    osa = "osa" in rules
    bounds = getattr(b, "_group_bounds", None)
    if bounds is None:
        bounds = [0]
        for x in range(1, len(b)):
            if b[x].group != b[x - 1].group:
                bounds.append(x)
        bounds.append(len(b))
        if hasattr(b, "_group_bounds"):
            b._group_bounds = bounds
    has_idx = hasattr(b, "_anchor_indices")
    for lo, hi in zip(bounds, bounds[1:], strict=False):
        group = b if (lo == 0 and hi == len(b)) else b[lo:hi]
        idx = None
        if has_idx and len(group) >= _SLICE_MIN_CELLS and equiv.current() is None:
            cache = b._anchor_indices
            if cache is None:
                cache = b._anchor_indices = {}
            idx = cache.get((lo, hi))
            if idx is None:
                idx = cache[(lo, hi)] = _build_anchor_index(group)
        triples, sliced = _group_triples(a, group, k, osa, rules, index=idx)
        if ok is not None and not sliced:
            for key, w in _place_iter(triples, lo, b, out):
                old = found.get(key)
                if old is None or w.cost < old.cost:
                    found[key] = w
                    if w.cost == 0 and ok(w):
                        return found
            continue
        placed = _place(triples, lo, b, out)
        if sliced and _ties(placed):
            placed = _place(_search(a, group, k, whole=False, osa=osa, rules=rules), lo, b, out)
        for key, w in placed:
            old = found.get(key)
            if old is None or w.cost < old.cost:
                found[key] = w
    return found


def _place(
    triples: list[tuple[int, int, int]], lo: int, b: list[Cell], out: list[Token],
) -> list[tuple[tuple, Window]]:
    """Each (start, end, cost) of a group's search as its window and the identity it is kept under, in order;
    a window that holds no content is left out."""
    return list(_place_iter(triples, lo, b, out))


def _place_iter(
    triples: list[tuple[int, int, int]], lo: int, b: list[Cell], out: list[Token],
) -> Iterator[tuple[tuple, Window]]:
    """`_place`, one window at a time."""
    for s, e, cost in triples:
        toks = [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls in CONTENT]
        toks = toks or [b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls == MARK]
        have = frozenset(toks)
        if toks and all(b[x].free for x in range(lo + s, lo + e) if b[x].tok in have):
            # the content of the window is free marks alone (a raised run) and it matches a Mark (a gold
            # `[25]`): the Mark is a token of it, else the run is counted beside the Mark
            marks = [
                b[x].tok for x in range(lo + s, lo + e) if out[b[x].tok].cls == MARK and not b[x].free
            ]
            if marks and marks[-1] > toks[-1]:
                toks = [*toks, marks[-1]]
            if marks and marks[0] < toks[0]:
                toks = [marks[0], *toks]
        if not toks:
            continue
        w = Window(toks[0], toks[-1], cost, lo + s, lo + e)
        # a window that starts or ends inside a word (glued words) is told apart by where it sits
        inside = (lo + s > 0 and b[lo + s - 1].tok == b[lo + s].tok) or (
            lo + e < len(b) and b[lo + e - 1].tok == b[lo + e].tok
        )
        if inside:  # where its first and last letters sit, whatever spaces the window also holds
            body = [x for x in range(lo + s, lo + e) if b[x].kind not in ("s", "b")]
            if not body:
                continue  # a window of blanks alone inside one token holds no content
            key = (w.first, w.last, body[0], body[-1])
        else:
            key = (w.first, w.last)
        yield key, w
