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
    **dict.fromkeys(["c01_verbatim_self_x2", "c02_verbatim_start_anchor_self", "c11_verbatim_glued_frac", "c09_exact_case_leaders_sigma", "c20_exact_case_lig_sigma_caps", "c12_words_cased_frac_mark"], "unif"),
    **dict.fromkeys(["c07_blank_field_td_folds", "c08_blank_field_p_under_latex", "c40_blank_field_td_currency"], "principles"),
    "c10_format_edges": "release",
    **dict.fromkeys(["c13_latex_p9_implicit_mul", "c14_figure_alt_latex_num"], "pykatex"),
    **dict.fromkeys(["c15_repeat_struck_additive", "c17_row_groups_3dot_unit", "c18_no_excess_struck_mark", "c21_p5_leader4_plus_struck", "c22_two_sided_leaders", "c26_p5_inline_math_struck", "c32_nested_struck_overlay", "c34_without_struck_col_shift", "c35_without_struck_nested", "c37_no_block_br_span_br"], "strike"),
    **dict.fromkeys(["c27_cjk_sup1_mark", "c28_p5_cjk_middot_mark", "c29_p5_num_mark_unit", "c30_p5_chillu_dagger", "c31_p5_adjacent_marks", "c38_leading_sup1"], "quant"),
    # assigned by the overseer 12-12 17:20; (fixed <sha>) = a fix on a branch not yet in this tip: when picked, the strict test fails: remove the id
    "c03_figure_alt_overlay_strike": "quant (fixed 2a48705b)",
    "c05_tc_locators_unit_case": "quant (fixed 2a48705b)",
    "c24_ufe58_neg_num": "quant",
    "c42_fullwidth_currency_slash": "quant",
    "c04_list_markers_br": "principles (fixed 5af776bb)",
    "c19_tc_empty_vs_bf_dagger": "principles (container law)",
    "c06_tc_headings_non_leaders": "strike (fixed 704b7792)",
    "c23_tc_headings_greek_K": "strike (704b7792 may fix)",
    "c36_verbatim_upper_SUP": "unif (fixed 39cee12a)",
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
