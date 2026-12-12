# ruff: noqa: E501
"""The edit cost bound (docs/scoring/chain.md, "Edit cost bound"): the early exits that spare the search for a cell
that holds more than the gold's cells and `k` edits can make up never change a verdict."""
import random
import sys
from pathlib import Path


from omni_parse_bench import chain
from omni_parse_bench.scorers.unit_tests import table_cells

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scoring_probes"))

WORDS = ["Total", "due", "5", "kg", "Smith", "and", "Jones", "x1", "10", "mg", "Line", "Regulation", "a", "b", "é", "ΔT"]
BITS = ["<br>", "<sup>1</sup>", "<b>", "</b>", "<s>x</s>", "$x^2$", "[1]", "*", "...", "....", " ", "<i>", "</i>", "<p>", "</p>", "-\n"]


def _cells(rng, n):
    out = []
    for _ in range(n):
        s = " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 25)))
        for _ in range(rng.randint(0, 3)):
            i = rng.randint(0, len(s))
            s = s[:i] + rng.choice(BITS) + s[i:]
        out.append(s)
    return out


def _verdict(want, cell, k, locator):
    table_cells._chain_cell_cached.cache_clear()
    return table_cells._chain_cell(want, cell, k, cell if "<" in cell else "", locator)


def test_the_early_exits_never_change_a_verdict_on_10000_random_cells():
    rng = random.Random(563)
    cells = _cells(rng, 2500)
    n = 0
    for cell in cells:
        plain = "".join(ch for ch in cell if ch not in "<>")
        words = plain.split()
        for want in (" ".join(words[: rng.randint(1, 4)]), " ".join(words), rng.choice(WORDS)):
            for k, locator in ((0, False), (2, False), (1, True)):
                if not want.strip():
                    continue
                chain.EARLY_EXIT = True
                fast = _verdict(want, cell * 3 if len(cell) < 40 else cell, k, locator)
                chain.EARLY_EXIT = False
                try:
                    slow = _verdict(want, cell * 3 if len(cell) < 40 else cell, k, locator)
                finally:
                    chain.EARLY_EXIT = True
                assert fast == slow, (want, cell, k, locator)
                n += 1
                if n >= 10000:
                    return
    assert n >= 10000


def test_the_early_exits_never_change_a_verdict_on_the_table_cell_fixtures():
    import table_cell as probes

    for table in probes.TABLES:
        for case in table.cases:
            chain.EARLY_EXIT = True
            table_cells._chain_cell_cached.cache_clear()
            fast = case.run()
            chain.EARLY_EXIT = False
            try:
                table_cells._chain_cell_cached.cache_clear()
                slow = case.run()
            finally:
                chain.EARLY_EXIT = True
            assert fast == slow, case.label


def test_a_cell_with_more_letters_than_the_gold_can_make_up_is_not_read():
    big = "<table><tr><td>" + " ".join(f"word{i}" for i in range(400)) + "</td><td>5</td></tr></table>"
    from omni_parse_bench.reading import views

    t = table_cells.TableCell("Smith", {}, 0, (), None, (), {})
    assert not table_cells.table_cell(t, views.html(big))[0]
    chain.EARLY_EXIT = False
    try:
        table_cells._chain_cell_cached.cache_clear()
        assert not table_cells.table_cell(t, views.html(big))[0]
    finally:
        chain.EARLY_EXIT = True
