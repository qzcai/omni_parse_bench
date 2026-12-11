"""The degenerate-output guard (law `bounded_pages`): an output past a cap fails every test of its page.

A page's output is DEGENERATE when its raw text is over `MAX_RAW` characters, its read text (the output
without its tags) over `MAX_TEXT`, its elements nest deeper than `MAX_DEPTH`, or it holds more than
`MAX_ELEMENTS` elements (table cells included). The caps sit above every page of the published runs (the
largest has 129K characters of text, depth 43, 46,903 elements and 503K raw characters) and below what
would make grading cost more than a page's budget. The check is one linear scan of the raw text (no recursion, no reading of the page), so it
costs the same for any output, and it runs before any view of the page is built.
"""
from __future__ import annotations

import json
import re
from typing import Any

MAX_RAW = 1_000_000
MAX_TEXT = 200_000
MAX_DEPTH = 200
MAX_ELEMENTS = 50_000

_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9:-]*)(?:\s[^<>]*)?(/?)>")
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
    return None
