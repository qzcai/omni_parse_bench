# ruff: noqa: E501
"""The red-team ledger (redteam_ledger.yaml): each defect a red team found is a test, so it cannot regress unseen.

An entry with `fixed_in` must pass now. An entry with `pending` is a strict xfail naming the branch that fixes it: when the
fix lands the test XPASSes, which strict turns into an error, and the entry must then move to `fixed_in`."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parents[1]))

from omni_parse_bench.reading import views  # noqa: E402
from omni_parse_bench.scorers.unit_tests import runners  # noqa: E402
from omni_parse_bench.scorers.unit_tests import tests as _tests  # noqa: E402

LEDGER = yaml.safe_load((Path(__file__).with_name("redteam_ledger.yaml")).read_text())["entries"]
FIELDS = {"id", "found_by", "finding", "test_type", "args", "settings", "output", "expect", "principle", "relation",
          "fixed_in", "pending", "pad", "kind"}


def expand(x):
    """The placeholders an entry may use for a long output: {pad} (2200 x), {repN:text} (text N times), {nest:N}
    (N nested tables around a cell)."""
    if isinstance(x, dict):
        return {k: expand(v) for k, v in x.items()}
    if isinstance(x, list):
        return [expand(v) for v in x]
    if not isinstance(x, str):
        return x
    x = x.replace("{pad}", "x" * 2200)
    x = re.sub(r"\{rep(\d+):(.*?)\}", lambda m: m[2] * int(m[1]), x, flags=re.S)
    return re.sub(r"\{nest:(\d+)\}", lambda m: "<table><tr><td>" * int(m[1]) + "x" + "</td></tr></table>" * int(m[1]), x)


def verdict(e) -> bool:
    t = _tests.parse("p", {"tests": [{"id": "a", "test_type": e["test_type"], "output_type": "html", "derivation": "authored",
                                      "tags": [], "args": expand(e["args"]), "settings": e.get("settings") or {}}]})[0]
    return runners.run(t.test_type, t.params, views.html(expand(e["output"])))[0]


def case(e):
    marks = []
    if "pending" in e:
        marks.append(pytest.mark.xfail(strict=True, reason=f"fix pending: {e['pending']['sha']} on {e['pending']['branch']}"))
    return pytest.param(e, id=e["id"], marks=marks)


@pytest.mark.parametrize("e", [case(e) for e in LEDGER if e.get("kind") != "open"])
def test_a_found_defect_stays_fixed(e):
    """The entry's output gets the verdict the ruled law gives."""
    assert verdict(e) is (e["expect"] == "pass"), e["finding"]


def test_every_entry_is_complete_and_names_a_relation_that_exists():
    """Each entry has its fields, a unique id, a principle P#, one of `fixed_in` or `pending` (or is `kind: open`), and a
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
        assert ("fixed_in" in e) != ("pending" in e) or e.get("kind") == "open", e["id"]
        if "pending" in e:
            assert {"branch", "sha"} <= set(e["pending"]), e["id"]
