# ruff: noqa: E501
"""Relations of the fold cuts of principle P16 (docs/scoring/principles.md): the Id to Text fold merges one mark
drawn in two forms and layout that is not text, never which character is written."""
from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from metamorphic.common import HOLDS, relation
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import runners
from omni_parse_bench.scorers.unit_tests import tests as _tests


def _present(gold: str, page: str) -> bool:
    t = {"id": "a", "test_type": "present", "output_type": "html", "derivation": "authored", "tags": [],
         "args": {"content": {"text": gold, "max_diffs": 0}}, "settings": {}}
    return runners.run("present", _tests.parse("p", {"tests": [t]})[0].params, views.html(f"<p>{page}</p>"))[0]


@relation(HOLDS, domain="3 Hebrew abbreviations written with a gershayim or an ASCII double quote, as gold and as page, in the 4 pairings", pool=None)
@given(st.sampled_from(["צה{}ל", "רא{}ח", "עו{}ד"]), st.booleans(), st.booleans())
def test_the_hebrew_gershayim_is_not_the_ascii_double_quote(form, gold_gershayim, page_gershayim):
    """A gold written with the Hebrew gershayim `״` or the ASCII `"` is found in a page that writes the same mark, and not in a page that writes the other one. [M540]
    Why it matters for a score: the gershayim is a mark of its own (principle P16: the fold merges one mark drawn in two forms, never a different character); folding it to `"` credited a page for a mark it did not print."""
    mark = {True: "״", False: '"'}
    gold, page = form.format(mark[gold_gershayim]), form.format(mark[page_gershayim])
    assert _present(gold, page) == (gold_gershayim == page_gershayim), (gold, page)
