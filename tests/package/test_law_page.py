# ruff: noqa: E501
"""The law page generator (tools/law_page.py) runs at the tip and every example it prints is true."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]


def load():
    sys.path.insert(0, str(ROOT / "tests"))
    spec = importlib.util.spec_from_file_location("law_page", ROOT / "tools" / "law_page.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT
    return mod


def test_the_law_page_has_no_stale_example_no_missing_example_and_no_missing_class():
    """Every op of `fold.FOLD` and rule of `reader.RULES` has a class (tests/package/test_principles.py) and a canonical example, and
    each example gives at the tip the verdict the page prints: 0 stale."""
    assert load().problems() == []


def test_the_law_page_fails_on_a_rule_missing_from_its_class_table():
    """The live finding (caret_exponent had no class at 50b4a6a2): drop a rule from RULE_CLASS and the check names it."""
    mod = load()
    src = (ROOT / "tests/package/test_principles.py").read_text(encoding="utf-8").replace('"caret_exponent": TOKEN,', "")
    assert "no class for caret_exponent" in mod.problems(src)


def test_the_law_page_fails_on_a_stale_example():
    mod = load()
    saved = dict(mod.EXAMPLES)
    try:
        mod.EXAMPLES["wingdings"] = ("☐ yes", " yes", False)
        assert "stale example for wingdings" in mod.problems()
    finally:
        mod.EXAMPLES.clear()
        mod.EXAMPLES.update(saved)
