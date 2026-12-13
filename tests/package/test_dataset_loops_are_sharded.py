# ruff: noqa: E501
"""Every loop over the dataset's tests splits by the pool shard.

With OPB_DATASET set the suite runs over the whole dataset (141,799 tests), and the 32-pod gate finishes only if every
pod checks its own share: a loop over `TESTS` (or over a pool built from it) is written `for t in pool_shard(TESTS)`
(tests/support/shard.py). This scan reads the source of every file under tests/ and fails on a function whose body has
a `for` loop or a comprehension over such a pool that no `pool_shard(...)` surrounds. It runs without the dataset."""
from __future__ import annotations

import ast
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parents[1]

# The pools of the dataset's tests: `TESTS` (support/answers.py) and the lists cut from it in metamorphic/common.py.
POOL_NAMES = {"TESTS", "TEXT", "NUMBER", "ORDER", "REPEAT", "REPEAT_NUMBER", "CELL", "LAYOUT", "NO_INVENTED",
              "ORDER_DIGIT", "CELL_DIGIT"}
# Calls that return such a pool.
POOL_CALLS = {"of", "exact_case_tests"}

# (The pool definitions in metamorphic/common.py, `of` and `exact_case_tests`, are no test file and are not scanned: they
# filter every test by its type, with no scorer call, so that pool_shard can slice the lists.)
# A loop that must walk a whole pool, as {(path relative to tests/, function, the iterable as written): reason}. Each reason
# says why the walk cannot be split and what makes it cheap. Nothing else is exempt.
WHOLE_POOL = {
    ("metamorphic/test_red_team_kills.py", "of_type", "TESTS"):
        "the pool of one test type, sliced by pool_shard in `real` before the check walks it; an isinstance filter, "
        "no scorer call, and `real` skips on the whole pool being empty",
    ("metamorphic/test_outputs_and_scores.py", "test_a_test_whose_output_is_missing_fails_as_no_output_and_the_others_are_unaffected",
     "TESTS"):
        "the set of pages that hold a blank test: a page's tests may sit in two shards, so it reads every test; "
        "two attribute reads per test, no scorer call",
    ("metamorphic/test_outputs_and_scores.py", "test_an_output_of_the_wrong_shape_fails_only_the_tests_that_read_it",
     "TESTS"):
        "the first five html and the first five blocks tests, for the batch check at the end: a filter by output "
        "type with no scorer call (two scans of the pool, each well under a second); five pairs are scored on every pod",
    ("package/test_properties.py", "test_the_real_tests_with_an_edit_budget_are_the_ones_the_certificate_counts", "TESTS"):
        "pins whole-pool counts (37,615 present, 24,408 cells), which a shard cannot reach; isinstance and attribute "
        "reads only, no scorer call: well under a second",
}


def _is_shard(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", None)) == "pool_shard"


WRAPPERS = {"sorted", "list", "set", "tuple", "reversed", "enumerate", "zip", "frozenset", "filter", "map"}


def _not_sharded(node: ast.AST) -> bool:
    return (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not) and isinstance(node.operand, ast.Call)
            and getattr(node.operand.func, "id", None) == "sharded")


def _only_when_whole(node: ast.AST) -> bool:
    """An `if not sharded():` block, or an `and` chain that has `not sharded()` in it."""
    if isinstance(node, ast.If):
        return _not_sharded(node.test) or (isinstance(node.test, ast.BoolOp) and any(map(_not_sharded, node.test.values)))
    return isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And) and any(map(_not_sharded, node.values))


def whole_pool_refs(node: ast.AST, pools: set[str]) -> list[ast.AST]:
    """The pool a loop walks directly: a pool name, a call returning one, or such a name inside a list or tuple
    display, a `+`, a subscript (not a slice, which is bounded), `.items()`/`.values()` or a wrapper such as `sorted`
    or `enumerate`. A pool passed to another call (`score(out, TESTS)`) is not walked here. Under `pool_shard(...)`
    nothing is returned."""
    if _is_shard(node):
        return []
    if isinstance(node, ast.Name):
        return [node] if node.id in pools else []
    if isinstance(node, ast.Starred):
        return whole_pool_refs(node.value, pools)
    if isinstance(node, ast.List | ast.Tuple | ast.Set):
        return [r for e in node.elts for r in whole_pool_refs(e, pools)]
    if isinstance(node, ast.BinOp):
        return whole_pool_refs(node.left, pools) + whole_pool_refs(node.right, pools)
    if isinstance(node, ast.Subscript):
        return [] if isinstance(node.slice, ast.Slice) else whole_pool_refs(node.value, pools)
    if isinstance(node, ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp):
        return [r for g in node.generators for r in whole_pool_refs(g.iter, pools)]
    if isinstance(node, ast.Call):
        name = getattr(node.func, "id", None)
        if name in POOL_CALLS:
            return [node]
        if name in WRAPPERS:
            return [r for a in node.args for r in whole_pool_refs(a, pools)]
        if isinstance(node.func, ast.Attribute) and node.func.attr in {"items", "values", "keys"}:
            return whole_pool_refs(node.func.value, pools)
    return []


def module_pools(tree: ast.Module) -> set[str]:
    """The pool names this module has: the ones it imports, and the names it builds from a whole pool at module level
    (`LATEX = [t for t in TESTS ...]`; a name it assigns to something else, as a `TESTS` path, is no pool)."""
    pools = {a.asname or a.name for s in tree.body if isinstance(s, ast.ImportFrom) for a in s.names} & POOL_NAMES
    grew = True
    while grew:
        grew = False
        for stmt in tree.body:
            if not isinstance(stmt, ast.Assign) or not whole_pool_refs(stmt.value, pools):
                continue
            for target in stmt.targets:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name) and name.id not in pools:
                        pools.add(name.id)
                        grew = True
    return pools


def unsharded_loops(path: Path) -> list[tuple[str, int, str]]:
    """(function, line, source of the iterable) for each loop or comprehension over a whole pool in a function body."""
    tree = ast.parse(path.read_text())
    pools = module_pools(tree)
    found = []
    # what a `pool_shard(...)` call encloses (the sorted string set it slices is built from the whole pool, once) is sharded
    inside = {id(d) for n in ast.walk(tree) if _is_shard(n) for d in ast.walk(n)}
    # and a whole-pool total asserted only `if not sharded()` (a check of the whole pool, which a shard cannot make)
    inside |= {id(d) for n in ast.walk(tree) if _only_when_whole(n) for d in ast.walk(n)}
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for node in (d for stmt in fn.body for d in ast.walk(stmt)):     # the body: a decorator runs at import
            if id(node) in inside:
                continue
            if isinstance(node, ast.For | ast.AsyncFor):
                iters = [node.iter]
            elif isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
                iters = [g.iter for g in node.generators]
            else:
                continue
            found += [(fn.name, it.lineno, ast.unparse(it)) for it in iters if whole_pool_refs(it, pools)]
    return found


def scan() -> dict[tuple[str, str, str], int]:
    loops: dict[tuple[str, str, str], int] = {}
    for path in sorted(TESTS_DIR.rglob("test_*.py")):
        rel = path.relative_to(TESTS_DIR).as_posix()
        if rel == Path(__file__).relative_to(TESTS_DIR).as_posix() or "/fixtures/" in f"/{rel}":
            continue
        for fn, line, src in unsharded_loops(path):
            loops.setdefault((rel, fn, src), []).append(line)
    return loops


def test_no_function_loops_over_the_dataset_without_the_pool_shard():
    bad = {k: v for k, v in scan().items() if k not in WHOLE_POOL}
    assert not bad, "loops over a pool of the dataset's tests without pool_shard (tests/support/shard.py):\n" + "\n".join(
        f"  {rel}:{line} {fn}: {src}" for (rel, fn, src), lines in sorted(bad.items()) for line in lines)


def test_every_whole_pool_exemption_is_still_needed():
    stale = [k for k in WHOLE_POOL if k not in scan()]
    assert not stale, f"exempt, but no loop over a whole pool is left: {stale}"


def test_the_scan_sees_an_unsharded_loop_and_a_sharded_one(tmp_path):
    src = ("from support.shard import pool_shard, sharded\nfrom support.answers import TESTS, TEXT, ORDER\n"
           "LATEX = [t for t in TESTS if t.x]\n"
           "def test_a():\n    for t in TESTS: pass\n"
           "def test_b():\n    return [t for t in LATEX]\n"
           "def test_c():\n    for t in pool_shard(TESTS): pass\n    return [t for t in pool_shard(LATEX)]\n"
           "def test_d():\n    for t in [*TEXT, *ORDER]: pass\n"
           "def test_e():\n    if not sharded():\n        return sum(1 for t in TESTS)\n"
           "def test_f():\n    return score(out, TESTS[:4]), score(out, TESTS)\n")
    f = tmp_path / "x.py"
    f.write_text(src)
    assert [fn for fn, _, _ in unsharded_loops(f)] == ["test_a", "test_b", "test_d"]
