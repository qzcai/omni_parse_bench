"""The work of the search along a run of free cells is bounded (law `free_run`): an insertion run starts from
the states a row holds on entry, so a page that is nothing but raised marks costs a bounded number of steps
for each mark (the run bound), not the square of the page."""
from __future__ import annotations

from omni_parse_bench import score
from omni_parse_bench.chain import search


def _steps(monkeypatch, n: int) -> int:
    spent = []
    close = getattr(search._Rows.close, "__wrapped__", search._Rows.close)

    def counted(self, row, cap=0):
        before = self.states
        close(self, row, cap)
        spent.append(self.states - before)

    counted.__wrapped__ = close
    monkeypatch.setattr(search._Rows, "close", counted)
    test = {
        "id": "t", "test_type": "present", "output_type": "html", "derivation": "publisher_markup",
        "tags": [], "args": {"content": {"text": "17", "max_diffs": 0}}, "settings": {},
    }
    from omni_parse_bench.scorers.unit_tests import tests as _tests
    page = "<p>" + " ".join(f"<sup>{100 + i % 900}</sup>" for i in range(n)) + "</p>"
    [verdict] = score({"html": page}, _tests.parse("p", {"tests": [test]}))
    assert verdict.result == "fail"
    return sum(spent)


def test_a_page_of_raised_marks_costs_a_few_steps_per_mark(monkeypatch):
    n = 4000
    assert _steps(monkeypatch, n) < 2 * search.FREE_RUN * n


def test_the_work_grows_with_the_page_not_with_its_square(monkeypatch):
    small, large = _steps(monkeypatch, 1000), _steps(monkeypatch, 4000)
    assert large < 6 * small
