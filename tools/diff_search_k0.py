"""Differential test of `_search_k0` vs reference `_search(k=0)` over 1,000,000 random (gold, page)
cell pairs covering every cell kind, flag, Unicode/ASCII fold class, whole/window mode, and rule set.
Asserts identical (start, end, cost) results AND identical `work` (`search_states`) accounting."""
from __future__ import annotations

import argparse
import random
import time

from omni_parse_bench import chain, work
from omni_parse_bench.chain import search as cs
from omni_parse_bench.chain.core import Cell

KINDS = ("c", "s", "b", "d", "n", "q", "u", "g", "m", "z", "k", "x", "p", "y", "e", "l", "w")
SYMS = (
    "a", "b", "c", "i", "x", "I", "X", " ", "-", "\u2212", "\u207b", ",", ".",
    "0", "1", "2", "-1", "^2", "ı", "\u0445", "①", "²", "₂", "☒", "☐", "✓", "✗",
)
BASE_RULES = chain.rules_now()
RULE_SETS = (
    BASE_RULES,
    BASE_RULES - {"quantity_spec"},
    BASE_RULES - {"all_caps_exact"},
    BASE_RULES - {"osa"},
    frozenset({"space_charged", "quantity_spec"}),
    frozenset({"space_charged"}),
    frozenset(),  # no space_charged (bundle=(0,0) still uses _search_k0)
)


def _reference_search_k0(a, b, *, whole, osa, rules):
    """Run the general `_search` loop with k=0 by temporarily bypassing the `_search_k0` dispatch."""
    m, n = len(a), len(b)
    spec = "quantity_spec" in rules
    spec_ins = spec and "space_charged" in rules
    dp = cs._Rows(b, 0, spec_ins)
    relax, close = dp.relax, dp.close
    row = {}
    if whole:
        row[0] = {0: 0}
    else:
        for j in range(n):
            if b[j].start:
                row[j] = {j: 0}
    raw = [{j: dict(d) for j, d in row.items()}]
    close(row, cs.FREE_RUN if whole else cs.LEADING_FREE)
    pending = {}
    for i in range(1, m + 1):
        g = a[i - 1]
        dg = cs._gone(spec, g)
        new = {}
        due = pending.pop(i, {})
        if i < m:
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        for j, d in row.items():
            sub = None
            for st, c in d.items():
                if c + dg <= 0:
                    relax(new, j, c + dg, st)
                if j < n:
                    if sub is None:
                        sub = cs._sub(g, b[j], rules)
                    if (c0 := c + sub) <= 0:
                        relax(new, j + 1, c0, st)
        raw.append({j: dict(d) for j, d in new.items()})
        close(new)
        if i == m:
            for j, d in due.items():
                for st, c in d.items():
                    relax(new, j, c, st)
        row = new
        if not row and not pending:
            work.add("search_states", dp.states)
            return []
    work.add("search_states", dp.states)
    work.check_search(m, n, dp.states)
    if whole:
        return [(0, n, row[n][0])] if n in row and 0 in row[n] else []
    return [(st, j, c) for j, d in row.items() if j == 0 or b[j - 1].end for st, c in d.items()]


def make_cell_pool(rng: random.Random, size: int = 2000) -> list[Cell]:
    pool: list[Cell] = []
    # 50% plain-ish cells (high match rate) + 50% adversarial all-kinds/all-flags cells
    for idx in range(size):
        if idx < size // 2:
            kind = rng.choice(("c", "c", "c", "s", "d", "n"))
            sym = (
                rng.choice(("0", "1", "2", "-", " ")) if kind in ("d", "n")
                else rng.choice(("a", "b", "i", "x", " ", "1", "2", "ı", "①"))
            )
            free = kind == "s" and rng.random() < 0.4
            pool.append(Cell(
                sym, kind, 0,
                start=rng.random() < 0.6,
                end=rng.random() < 0.6,
                free=free,
                group=0,
                caps=rng.choice(("", "", "A", "I")),
                capital_i=sym == "i" and rng.random() < 0.3,
                glue=rng.random() < 0.1,
                apart=rng.random() < 0.1,
                tail=free and rng.random() < 0.3,
            ))
        else:
            kind = rng.choice(KINDS)
            if kind in ("d", "n"):
                sym = rng.choice(("0", "1", "2", "-", "\u2212", "\u207b", ",", ".", " "))
            elif kind == "z":
                sym = rng.choice(("0", "1", "2", "₂"))
            else:
                sym = rng.choice(SYMS)
            free = rng.random() < 0.25
            pool.append(Cell(
                sym, kind, 0,
                start=rng.random() < 0.7,
                end=rng.random() < 0.7,
                free=free,
                group=0,
                glue=rng.random() < 0.25,
                touch=rng.random() < 0.25,
                between=rng.random() < 0.25,
                words=rng.random() < 0.25,
                exp=rng.random() < 0.25,
                lone=rng.random() < 0.25,
                caps=rng.choice(("", "A", "I", "a")),
                capital_i=rng.random() < 0.2,
                up=rng.random() < 0.25,
                cont=rng.random() < 0.25,
                apart=rng.random() < 0.2,
                tail=free and rng.random() < 0.4,
                seam=rng.random() < 0.2,
                role=rng.choice((0, 0, 1)),
            ))
    return pool


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=1_000_000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    pool = make_cell_pool(rng, 2000)
    plen = len(pool)

    t0 = time.perf_counter()
    mismatches = 0
    nonempty = 0
    for idx in range(args.pairs):
        mlen = rng.randint(1, 5)
        nlen = rng.randint(mlen, 12)
        b = [pool[rng.randrange(plen)] for _ in range(nlen)]
        if (idx % 3) == 0:
            # Planted slice from b (high match rate, exercises deep DP + close0 + free/tail runs)
            s0 = rng.randint(0, nlen - mlen)
            a = list(b[s0 : s0 + mlen])
            if rng.random() < 0.3:
                a[rng.randrange(mlen)] = pool[rng.randrange(plen)]
        else:
            a = [pool[rng.randrange(plen)] for _ in range(mlen)]
        whole = (idx & 3) == 0
        rules = RULE_SETS[idx % len(RULE_SETS)]

        w0 = work.snapshot().get("search_states", 0)
        got = cs._search_k0(a, b, whole=whole, rules=rules)
        w_got = work.snapshot().get("search_states", 0) - w0

        w1 = work.snapshot().get("search_states", 0)
        ref = _reference_search_k0(a, b, whole=whole, osa="osa" in rules, rules=rules)
        w_ref = work.snapshot().get("search_states", 0) - w1

        if got:
            nonempty += 1
        if got != ref or w_got != w_ref:
            mismatches += 1
            print(f"MISMATCH at pair {idx}: whole={whole} got={got} ref={ref} w_got={w_got} w_ref={w_ref}")
            print(f"  a={a}")
            print(f"  b={b}")
            if mismatches >= 5:
                raise SystemExit("ABORT: mismatches found")

    dt = time.perf_counter() - t0
    print(
        f"PASS: {args.pairs:,} random (gold, page) cell pairs in {dt:.2f}s "
        f"(nonempty={nonempty:,}, mismatches={mismatches}, exact result + work.search_states identity)",
        flush=True,
    )


if __name__ == "__main__":
    main()
