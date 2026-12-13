# ruff: noqa: E501
"""The neon regression sweep as a tracked check (tools/sweep.py, neon 0fcf4a48): its 37-item named checklist (`check_known_42`) is a strict xfail per
open item, with its owner. An item that passes is a fixed defect (it must be removed from OPEN: its xfail fails the moment it is fixed); a new
item that fails and is not listed here fails the test. The full matrix (12,236 evals) runs in probes' cluster run on each tip:
    uv run python tools/sweep.py --out current.json --compare previous_tip.json"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))
import sweep  # noqa: E402

# checklist id -> owner of the open defect; remove the id when it is fixed
OPEN: dict[str, str] = {
    **dict.fromkeys(["c11_verbatim_glued_frac"], "unif"),
    **dict.fromkeys(["c08_blank_field_p_under_latex"], "principles"),
    "c10_format_edges": "release",
    **dict.fromkeys(["c17_row_groups_3dot_unit", "c18_no_excess_struck_mark", "c26_p5_inline_math_struck"], "strike"),
    # assigned by the overseer 12-12 17:20; (fixed <sha>) = a fix on a branch not yet in this tip: when picked, the strict test fails: remove the id
    "c05_tc_locators_unit_case": "quant (fixed 2a48705b)",
    "c24_ufe58_neg_num": "quant",
    "c19_tc_empty_vs_bf_dagger": "principles (container law)",
    # the equation term-boundary rule (pykatex 58947b08 and follow-ups) moved to v1.2 (overseer 12-12 19:05)
    "c13_latex_p9_implicit_mul": "pykatex (v1.2)",
}
RESULTS = sweep.check_known_42()


def test_the_checklist_is_the_37_items_the_ledger_tracks():
    assert len(RESULTS) == 37, sorted(RESULTS)
    assert set(OPEN) <= set(RESULTS), f"an OPEN id that is not a checklist item: {sorted(set(OPEN) - set(RESULTS))}"


@pytest.mark.parametrize("cid", sorted(RESULTS))
def test_a_checklist_item_holds_or_is_listed_open_with_its_owner(cid):
    ok = RESULTS[cid]["ok"]
    if cid in OPEN:
        assert not ok, f"{cid} (owner {OPEN[cid]}) now holds: remove it from OPEN"
    else:
        assert ok, f"{cid}: a regression (not listed open): {RESULTS[cid].get('detail')}"
