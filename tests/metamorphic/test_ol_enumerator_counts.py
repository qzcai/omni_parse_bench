"""An `<ol>` item's number (law `ol_enumerators`) is no copy a `repeat` counts, and no digit that a
number before it runs on into."""
from __future__ import annotations

from omni_parse_bench.scorers.unit_tests import compare, tests as T


def _mark(text_or_number: dict, count: int, html: str) -> str:
    spec = {
        "id": "r", "test_type": "repeat", "output_type": "html", "derivation": "authored", "tags": [],
        "args": {"content": text_or_number}, "settings": {"expected_count": count},
    }
    return compare.score({"html": html}, [T.parse("p", {"tests": [spec]})[0]])[0].result


def test_an_enumerator_opens_no_copy_of_a_number():
    # `3.` is the item's number, then the page's own `3.`: one `3`, not a `33`
    html = "<p>Lat. 33 N</p><ol start='3'><li>3. The hydrography</li></ol>"
    assert _mark({"number": "33"}, 1, html) == "pass"


def test_a_heading_before_a_list_keeps_its_colon():
    html = "<h1>Remarks 8.1:</h1><ol><li>(i) a</li></ol>"
    assert _mark({"text": "Remarks 8.1:", "max_diffs": 0}, 1, html) == "pass"
