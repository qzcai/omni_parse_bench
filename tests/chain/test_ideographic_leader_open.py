# ruff: noqa: E501
"""OPEN (owned by 1212-sonnet-strike): a run of four to six ideographic full stops between two words is a leader (a space), as four dots are.
It is not a relation of the registry: the scorer does not keep it yet (the registry holds no deviation), so it is a strict xfail that must be removed when it holds."""
import pytest

from metamorphic.gate1 import at, para


@pytest.mark.xfail(strict=True, reason="OPEN: four ideographic full stops between two words are not read as a leader (four dots are); the leader-glyph generalisation (middle dots, dashes, underscores, stops) is owned by 1212-sonnet-strike")
@pytest.mark.parametrize("run", ["。。。。", "。。。。。", "｡｡｡｡"])
def test_a_run_of_four_or_more_ideographic_full_stops_between_two_words_is_a_leader(run):
    assert at("a b", para(f"a {run} b"), "text")
