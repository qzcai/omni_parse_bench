"""The scorer never raises on any page text: every text-reading test type, on arbitrary code points (astral,
combining, folds that make several characters like `¼`, lone surrogates). A scorer error is a failed test for
a faithful page (compare.score), so it must not happen."""
from __future__ import annotations

import html as html_lib

from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests


def _params(kind, args, settings_=None):
    t = {"id": "a", "test_type": kind, "output_type": "html", "derivation": "authored", "tags": [],
         "args": args, "settings": settings_ or {}}
    return _tests.parse("p", {"tests": [t]})[0].params


def _text(s):
    return {"text": s, "max_diffs": 0}


TESTS = [
    ("present", _params("present", {"content": _text("Total 5 kg")})),
    ("present", _params("present", {"content": _text("Nom :")}, {"blank_after": True})),
    ("order", _params("order", {"before": _text("a"), "after": _text("b")})),
    ("verbatim", _params("verbatim", {"start": _text("A"), "end": _text("B"), "content": _text("x")})),
    ("no_invented_text", _params("no_invented_text", {"content": {"text": "hello world " * 8}, "extra": []})),
    ("table_cell", _params("table_cell", {"cell": _text("5")})),
    ("heading_levels", _params("heading_levels", {"headings": [_text("Intro"), _text("Methods")]},
                               {"depths": [0, 1]})),
]
SPECIAL = "℡№™㎏℃ﬃßẞﷻ⁄½¼¾ǆ0123456789.,+-−$€°′″¹²³́̈‍̸\U0001f600 "
CHARS = st.one_of(
    st.characters(blacklist_categories=(), max_codepoint=0x1FFFF),
    st.integers(0xD800, 0xDFFF).map(chr),
    st.sampled_from(list(SPECIAL)),
)
SHAPES = [
    "<p>{}</p>", "<table><tr><td>{}</td><td>{}</td></tr></table>", "<h1>{}</h1><h2>{}</h2>", "<p>A {} B</p>",
    "<p>{}</p><p>{}</p>",
]


@settings(max_examples=150, deadline=None, suppress_health_check=list(HealthCheck))
@given(st.text(CHARS, max_size=30), st.text(CHARS, max_size=30), st.sampled_from(SHAPES))
@example("\x19Í\x8d¼", "2×", "<table><tr><td>{}</td><td>{}</td></tr></table>")
@example("¼", "5", "<p>{}</p><p>{}</p>")
def test_no_test_type_raises_on_any_text(x, y, shape):
    both = html_lib.escape(x), html_lib.escape(y)
    page = shape.replace("{}", "{0}", 1).replace("{}", "{1}", 1).format(*both)
    for kind, params in TESTS:
        runners.run(kind, params, views.html(page))
