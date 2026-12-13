# ruff: noqa: E501
"""The defect ledger (found_defects.yaml): each defect found is a test, so it cannot regress unseen.

An entry with `fixed` must pass now. An entry with `pending` is a strict xfail naming the release that fixes it: when the
fix lands the test XPASSes, which strict turns into an error, and the entry must then move to `fixed`."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parents[1]))

from omni_parse_bench.reading import views  # noqa: E402
from omni_parse_bench.scorers.unit_tests import runners  # noqa: E402
from omni_parse_bench.scorers.unit_tests import tests as _tests  # noqa: E402

LEDGER = yaml.safe_load((Path(__file__).with_name("found_defects.yaml")).read_text())["entries"]
FIELDS = {"id", "found_by", "finding", "test_type", "args", "settings", "output", "expect", "principle", "relation",
          "fixed", "pending", "pad", "kind", "cost"}


def expand(x):
    """The placeholders an entry may use for a long output: {pad} (2200 x), {repN:text} (text N times), {nest:N}
    (N nested tables around a cell), {close:N} (N closing braces)."""
    if isinstance(x, dict):
        return {k: expand(v) for k, v in x.items()}
    if isinstance(x, list):
        return [expand(v) for v in x]
    if not isinstance(x, str):
        return x
    x = x.replace("{pad}", "x" * 2200)
    x = x.replace("{N}", os.environ.get("LEDGER_N", "1"))
    x = re.sub(r"\{rep(\d+):(.*?)\}", lambda m: m[2] * int(m[1]), x, flags=re.S)
    x = re.sub(r"\{repN:(.*?)\}", lambda m: m[1] * int(os.environ.get("LEDGER_N", "1")), x, flags=re.S)
    x = re.sub(r"\{closeN\}", lambda m: "}" * int(os.environ.get("LEDGER_N", "1")), x)
    x = re.sub(r"\{close:(\d+)\}", lambda m: "}" * int(m[1]), x)
    return re.sub(r"\{nest:(\d+)\}", lambda m: "<table><tr><td>" * int(m[1]) + "x" + "</td></tr></table>" * int(m[1]), x)


def verdict(e) -> bool:
    t = _tests.parse("p", {"tests": [{"id": "a", "test_type": e["test_type"], "output_type": "html", "derivation": "authored",
                                      "tags": [], "args": expand(e["args"]), "settings": e.get("settings") or {}}]})[0]
    return runners.run(t.test_type, t.params, views.html(expand(e["output"])))[0]


def scored(e) -> str:
    """The verdict of the public scoring path (`compare.score`, the page guards included) on the entry's output: a cost
    entry is bounded on it, as a user's page is."""
    from omni_parse_bench.scorers.unit_tests import compare
    t = _tests.parse("p", {"tests": [{"id": "a", "test_type": e["test_type"], "output_type": "html", "derivation": "authored",
                                      "tags": [], "args": expand(e["args"]), "settings": e.get("settings") or {}}]})[0]
    return compare.score({"html": expand(e["output"])}, [t])[0].result


# a run that has not finished after this many times its CPU bound in wall time is a hang, not load
HANG_FACTOR = 6

CHILD = """
import os, resource, sys, time
sys.path.insert(0, {tests!r}); sys.path.insert(0, {root!r})
from regressions.test_found_defects import LEDGER, scored
e = next(x for x in LEDGER if x["id"] == {id!r})
sys.stdout.write("ready\\n"); sys.stdout.flush()
t = time.process_time()
v = scored(e)
sys.stdout.write("done %f %d\\n" % (time.process_time() - t, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)); sys.stdout.flush()
"""


def run_cost_child(e, n, seconds):
    """(CPU seconds taken or None if it had not finished after `HANG_FACTOR` times the bound in wall time, peak MB) of one run
    of the entry at size n ({N} in its strings). The bound is CPU time, so that a loaded machine (the suite runs four
    processes at once) is no stall; the wall-time limit only ends a run that hangs."""
    import os
    import select
    import subprocess
    root = Path(__file__).parents[2]
    code = CHILD.format(tests=str(root / "tests"), root=str(root), id=e["id"])
    child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "PYTHONPATH": str(root), "LEDGER_N": str(n)})
    try:
        assert child.stdout.readline().strip() == "ready"
        ready, _, _ = select.select([child.stdout], [], [], HANG_FACTOR * seconds)
        if not ready:
            return None, 0.0
        _, took, rss = child.stdout.readline().split()
        took = float(took)
        child.wait(timeout=10)
        # (the child's own peak: RUSAGE_CHILDREN is the largest of every child this process ever ran)
        peak = int(rss) / (1 << 20 if sys.platform == "darwin" else 1 << 10)
        return took, peak
    finally:
        child.kill()
        child.wait()


def completes_within(e) -> bool:
    """A cost entry `cost: {seconds, mb, sizes, ratio}`: at each size ({N} in the entry) the verdict arrives within `seconds`
    (the worst case at the caps, in CPU time) and below `mb` of peak memory; and the larger size takes at most `ratio` times
    the smaller (linear: doubling the size at most 2.8x the time), unless the smaller takes under 0.3 s. A run that has not
    finished after `HANG_FACTOR` times `seconds` of wall time is killed."""
    c = e["cost"]
    times = []
    for n in c.get("sizes", [0]):
        took, peak = run_cost_child(e, n, c["seconds"])
        if took is None or took > c["seconds"] or peak > c["mb"]:
            return False
        times.append(took)
    return len(times) < 2 or times[0] < 0.3 or times[-1] <= c["ratio"] * times[0]


def case(e):
    marks = []
    if "pending" in e:
        marks.append(pytest.mark.xfail(strict=True, reason=f"fix pending: {e['pending']['target']}"))
    return pytest.param(e, id=e["id"], marks=marks)


@pytest.mark.parametrize("e", [case(e) for e in LEDGER if e.get("kind") != "open"])
def test_a_found_defect_stays_fixed(e):
    """The entry's output gets the verdict the ruled law gives; a cost entry gets it within its time and memory bound."""
    if "cost" in e:
        assert completes_within(e), e["finding"]
        return
    assert verdict(e) is (e["expect"] == "pass"), e["finding"]


def test_every_entry_is_complete_and_names_a_relation_that_exists():
    """Each entry has its fields, a unique id, a principle P#, one of `fixed` or `pending` (or is `kind: open`), and a
    relation M# that the certificate's registry holds."""
    sys.path.insert(0, str(Path(__file__).parents[1]))
    from metamorphic.render_certificate import load_every_test_file
    from metamorphic.common import RELATIONS
    load_every_test_file()
    ids = [e["id"] for e in LEDGER]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for e in LEDGER:
        assert set(e) <= FIELDS, (e["id"], set(e) - FIELDS)
        for k in ("found_by", "finding", "test_type", "args", "output", "expect", "principle", "relation"):
            assert k in e and e[k] is not None, (e["id"], k)
        assert e["expect"] in ("pass", "fail") and re.fullmatch(r"P\d+", e["principle"]), e["id"]
        assert e["relation"] in RELATIONS, f"{e['id']}: relation {e['relation']} is not in the registry"
        assert ("fixed" in e) != ("pending" in e) or e.get("kind") == "open", e["id"]
        if "pending" in e:
            assert set(e["pending"]) == {"target"} and re.fullmatch(r"\d+\.\d+\.\d+", e["pending"]["target"]), e["id"]
        assert e["found_by"] in {"audit", "fuzz", "dataset-run", "review"}, e["id"]


@pytest.mark.parametrize("e", [pytest.param(e, id=e["id"]) for e in LEDGER])
def test_every_entrys_gold_is_a_well_formed_test(e):
    """The entry's args and settings load as a real test of its type (an xfail must fail for the pending fix, never because the
    entry is malformed: the xfail would hide it)."""
    _tests.parse("p", {"tests": [{"id": "a", "test_type": e["test_type"], "output_type": "html", "derivation": "authored",
                                  "tags": [], "args": expand(e["args"]), "settings": e.get("settings") or {}}]})


ALIASES = yaml.safe_load((Path(__file__).with_name("found_defects.yaml")).read_text())["relation_aliases"]


def test_every_relation_alias_names_a_relation_that_exists_and_no_retired_one_is_alive():
    """A collapsed relation  stays an alias in the ledger: its target is in the registry, and the old id is not (it was retired, not left behind)."""
    from metamorphic.common import RELATIONS
    _import_all_relations()
    assert not [t for t in set(ALIASES.values()) if t not in RELATIONS], "alias target missing"
    assert not [old for old in ALIASES if old in RELATIONS], "a retired relation is still registered"


def _import_all_relations():
    """Registers every relation of the certificate: the registry holds only the modules imported so far, and the result must not depend on test order."""
    sys.path.insert(0, str(Path(__file__).parents[1]))
    from metamorphic.render_certificate import load_every_test_file
    load_every_test_file()


def test_every_generalised_relation_and_its_generator_exist():
    """A relation whose rows are instances of a generated one  is named in `generalised_by`: both ids are in the registry."""
    from metamorphic.common import RELATIONS
    _import_all_relations()
    pairs = yaml.safe_load((Path(__file__).with_name("found_defects.yaml")).read_text())["generalised_by"]
    assert not [m for m in list(pairs) + list(pairs.values()) if m not in RELATIONS], "a generalised or generating relation is not registered"


def test_a_cost_bound_is_on_cpu_time_and_a_slowdown_fails_it(monkeypatch):
    """`completes_within` fails a run over its CPU bound, over its memory bound, a larger size over `ratio` times the smaller,
    and a run that never finished; it passes the same entry within them, however long the wall clock took.
    Why it matters for a score: the cost ledger guards the scorer against a page that stalls a grading run; a bound on CPU time holds
    on a loaded machine and still fails a scorer that got slower."""
    e = {"id": "x", "cost": {"seconds": 20, "mb": 450, "sizes": [1, 2], "ratio": 2.8}}

    cases = [  # (CPU seconds at each size, peak MB, completes within its bound)
        ([5.0, 11.0], 100.0, True),
        ([5.0, 20.5], 100.0, False),            # over the CPU bound
        ([5.0, 14.5], 100.0, False),            # more than 2.8x for twice the size
        ([5.0, 11.0], 500.0, False),            # over the memory bound
        ([None, 11.0], 100.0, False),           # never finished
        ([5.0 * 1.6, 11.0 * 1.6], 100.0, True),   # a machine 1.6x slower is within the bound
        ([5.0 * 2.2, 11.0 * 2.2], 100.0, False),  # a scorer 2.2x slower is not
    ]
    for times, peak, ok in cases:
        it = iter(times)
        monkeypatch.setattr(sys.modules[__name__], "run_cost_child", lambda e, n, s, it=it, peak=peak: (next(it), peak))
        assert completes_within(e) is ok, (times, peak)
