"""The degenerate-output guard (law `bounded_pages`): an output past a cap fails every test of its page.

A page's output is DEGENERATE when its raw text is over `MAX_RAW` characters, its read text (the output
without its tags) over `MAX_TEXT`, its elements nest deeper than `MAX_DEPTH`, or it holds more than
`MAX_ELEMENTS` elements (table cells included), or a run of `REPEAT_WORDS` consecutive words occurs
`MAX_PASSAGE` times or more in an output of at least `LOOP_TEXT` characters of text (a loop). The first four
caps sit above every page of the published runs (the
largest has 129K characters of text, depth 43, 46,903 elements and 503K raw characters) and below what
would make grading cost more than a page's budget. The check is one linear scan of the raw text (no
recursion, no reading of the page), so it costs the same for any output, and it runs before any view of
the page is built.
"""
from __future__ import annotations

import collections
import html
import json
import re
from typing import Any

import regex

from omni_parse_bench.math import mathspans

MAX_RAW = 1_000_000
MAX_TEXT = 200_000
MAX_DEPTH = 200
MAX_ELEMENTS = 50_000
# A passage of REPEAT_WORDS words (the words of `no_excess_repeats`: letters, digits and marks, a Han, kana
# character a word of its own) written MAX_PASSAGE times in an output of LOOP_TEXT characters of text or more:
# a loop. Faithful outputs of that size write one at most 88 times; the map-label pages that write one 521 to
# 868 times hold under 17,000 characters. The loops that cost minutes write one thousands of times.
REPEAT_WORDS = 16
MAX_PASSAGE = 500
LOOP_TEXT = 20_000     # a loop is looked for in outputs of at least this many characters of text

_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9:-]*)(?:\s[^<>]*)?(/?)>")
_SPACELESS = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_WORD = regex.compile(rf"[{_SPACELESS}]|(?:(?![{_SPACELESS}])[\p{{L}}\p{{N}}\p{{M}}])+")
_MATHML = re.compile(r"<math\b.*?</math\s*>", re.S | re.I)
_MATH_DELIMITED = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.S)
_VOID = frozenset(
    "area base br col embed hr img input link meta param source track wbr".split()
)


def check(value: Any) -> str | None:
    """Which cap `value` is over (`raw output over 1,000,000 characters`, ...), or None. A string is read as
    HTML; any other value is only measured as JSON text."""
    if not isinstance(value, str):
        try:
            size = len(json.dumps(value, ensure_ascii=False, default=str))
        except (TypeError, ValueError):
            return None
        return f"raw output over {MAX_RAW:,} characters" if size > MAX_RAW else None
    if len(value) > MAX_RAW:
        return f"raw output over {MAX_RAW:,} characters"
    depth = deepest = elements = 0
    markup = sum(m.end() - m.start() for m in _COMMENT.finditer(value))    # a comment is no read text
    for m in _TAG.finditer(value):
        markup += m.end() - m.start()
        close, name, selfclose = m[1], m[2].lower(), m[3]
        if not close:
            elements += 1
        if close:
            depth = max(0, depth - 1)
        elif not selfclose and name not in _VOID:
            depth += 1
            deepest = max(deepest, depth)
    if len(value) - markup > MAX_TEXT:
        return f"text over {MAX_TEXT:,} characters"
    if deepest > MAX_DEPTH:
        return f"nesting deeper than {MAX_DEPTH} elements"
    if elements > MAX_ELEMENTS:
        return f"more than {MAX_ELEMENTS:,} elements"
    return _loop(value) if len(value) - markup >= LOOP_TEXT else None


def _loop(value: str) -> str | None:
    """`a 16-word passage written N times` when some run of `REPEAT_WORDS` consecutive words of the text
    (tags, comments and math left out, entities read, case folded) occurs `MAX_PASSAGE` times or more, else
    None. One pass over the words (at most `MAX_TEXT` characters of them: the text cap is checked first)."""
    text = html.unescape(_TAG.sub(" ", _COMMENT.sub(" ", _MATHML.sub(" ", value))))
    text = _MATH_DELIMITED.sub(" ", text)
    for m in reversed(mathspans.find(text)):    # a page's own repeated symbols are no loop
        text = text[: m.start] + " " + text[m.end :]
    text = text.lower()
    words = _WORD.findall(text)
    if len(words) < REPEAT_WORDS * 2:
        return None
    seen: collections.Counter = collections.Counter()
    for i in range(len(words) - REPEAT_WORDS + 1):
        seen[tuple(words[i : i + REPEAT_WORDS])] += 1
    top = max(seen.values())
    if top >= MAX_PASSAGE:
        return f"a {REPEAT_WORDS}-word passage written {top:,} times"
    return None
