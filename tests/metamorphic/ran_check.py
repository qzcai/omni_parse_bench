# ruff: noqa: E501
"""Every relation of the certificate is backed by a test that ran.

A relation whose every test was skipped or deselected in a run is a row of the certificate that nothing checked. `unbacked` names such
relations given the names of the test functions that ran (passed, failed or failed as expected; not skipped, not deselected); the conftest
applies it at the end of a whole-suite run and fails the run on any."""
from __future__ import annotations

HERE_FILES = "tests/metamorphic/"


def unbacked(ran: set[str]) -> list[str]:
    """The labels of the registered relations none of whose tests is among the function names `ran`."""
    from metamorphic.render_certificate import checks_of, in_label_order, load_every_test_file
    from metamorphic.common import RELATIONS
    load_every_test_file()
    return [label for label in in_label_order(RELATIONS)
            if not any(c["fn"].__name__ in ran for c in checks_of(label))]


def whole_suite(seen_files: set[str]) -> bool:
    """Whether a run saw every test file of the certificate (so a relation without a ran test is a hole, not a narrowed run)."""
    from pathlib import Path
    here = Path(__file__).parent
    return {f"{HERE_FILES}{p.name}" for p in here.glob("test_*.py")} <= seen_files
