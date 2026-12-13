"""The repeat test family: a text or a number appears exactly `expected_count` times. A text is counted on the
chain as `present` finds it; a number is counted line by line, bounded by non-digits and without the digits
of a longer number, a fraction, a code or a qualified quantity."""
from __future__ import annotations

import functools
import re
from html import unescape
import unicodedata
from typing import NamedTuple

from omni_parse_bench.reading import normalize, reader, views
from omni_parse_bench.math import quantity
from omni_parse_bench.scorers.unit_tests import numbers
from omni_parse_bench.scorers.unit_tests.text_claims import Number, Text, claim_rules

Mark = tuple[bool, str]


def _mark(passed: bool, why: str) -> Mark:
    """`why` is kept only when the test fails."""
    return passed, "" if passed else why


class Repeat(NamedTuple):
    content: Text | Number      # a `Text` is counted as whole words, a `Number` as `present` finds one
    expected_count: int


def repeat(t: Repeat, v: views.Html) -> Mark:
    """Count non-overlapping places where present finds the same claim."""
    from omni_parse_bench import chain

    text = t.content.number if isinstance(t.content, Number) else t.content.text
    point = chain.CASED if isinstance(t.content, Text) and t.content.exact_case else chain.WORDS
    with chain.slash_bounds(text):
        gold, out = chain.tokens_of_gold(text), chain.tokens_of_output(v.html)
    rules = claim_rules(text, isinstance(t.content, Number))
    # the page is read as `present` reads it (as it is, and without its struck runs within the cap); a copy
    # written only in struck text is no place of the claim, unless the whole page is struck; nor is a copy
    # that opens on the number an `<ol>` item is printed with, unless the claim itself opens on that number
    # (law `ol_enumerators`: the enumerator is an optional token: it creates no copy, it removes none; a
    # claim that writes `1. Office` finds it, and `3. 3. X` holds one `3`, not a `33`)
    def struck(t) -> bool:
        return t.cls in (reader.SPACE, reader.BREAK) or chain._struck(t)

    lead = next((g.text for g in gold if g.cls not in (reader.SPACE, reader.BREAK)), None)
    whole = all(struck(t) for t in out)
    windows = sorted(
        (
            w for w in chain.windows(gold, out, point, 0, rules=rules)
            if (whole or not all(struck(t) for t in out[w.first:w.last + 1]))
            and ("enumerator" not in out[w.first].markup or out[w.first].text == lead)
        ),
        key=lambda w: (w.first, w.last),
    )
    count, end = 0, -1
    placed: list[tuple[int, int]] = []     # where the counted places lie in the text of the page
    for window in windows:
        if window.first > end:
            count += 1
            end = window.last
            placed.append((out[window.first].start, out[window.last].end))
    # struck text is optional: the count is also read with the struck copies as written (a struck copy is a
    # copy) and, from the page without its struck text, there; a count that any reading gives is the page's
    # (law `either_reading`, as a positive claim passes on either)
    also: set[int] = set()
    if not whole:
        printed = _count(chain.windows(gold, out, point, 0, rules=rules), out, lead)
        also.add(printed)
    if isinstance(t.content, Text) and (prose := _text_groups_page(v.html)) is not None:
        # law `text_groups_are_prose`: the words of a text-mode group in a span that also holds math are
        # prose wherever they stand, so each is a place of the claim: counted once, so where the page's own
        # count already holds a place in that span (`\underline{\text{X}}`), the group adds only the places
        # it holds beyond them
        lines, owners, bodies = prose
        with chain.slash_bounds(text):
            out2 = chain.tokens_of_output(lines)
        end = -1
        held: dict[int, int] = {}    # the places in the text groups of each span, by the index of the span
        found2 = chain.windows(gold, out2, point, 0, rules=rules)
        for window in sorted(found2, key=lambda w: (w.first, w.last)):
            if window.first > end:
                end = window.last
                held[owners[out2[window.first].block]] = held.get(owners[out2[window.first].block], 0) + 1
        beyond = _beyond(held, bodies, placed, getattr(out, "text", ""))
        count += beyond
        also = {n + beyond for n in also}    # the text groups are places of each reading of the page
    if t.expected_count in also and count != t.expected_count:
        count = t.expected_count
    return _mark(count == t.expected_count, f"{text[:50]!r} appears {count}x, not {t.expected_count}x")


def _count(found, out, lead) -> int:
    """The non-overlapping places among the windows `found`, none opening on a list's printed number (unless
    it is the claim's own first token `lead`)."""
    count, end = 0, -1
    for window in sorted(found, key=lambda w: (w.first, w.last)):
        opens = out[window.first]
        if window.first > end and ("enumerator" not in opens.markup or opens.text == lead):
            count += 1
            end = window.last
    return count


def _text_groups_page(html: str) -> tuple[str, list[int], list[str]] | None:
    """The page's text-mode groups that stand in a span with math too, each on a line of its own (every other
    part of the page left out), the index of the span that holds each line, and each span's body; or None
    when it has none."""
    from omni_parse_bench import chain
    from omni_parse_bench.math import mathspans

    if "$" not in html:
        return None
    page = chain._PAGE_RUN.get()
    key = ("text_groups_page", html)
    if page is not None and key in page:
        return page[key]
    lines, owners, bodies = [], [], []
    for span in mathspans.find(html):
        if span.read and mathspans.has_math_beside_text(span.body):
            for group in mathspans.text_groups(span.body):
                lines.append(group)
                owners.append(len(bodies))
            bodies.append(span.body)
    res = ("".join(f"<p>{line}</p>" for line in lines), owners, bodies) if lines else None
    if page is not None:
        page[key] = res
    return res


def _find(body: str, text: str, at: int) -> tuple[int, int] | None:
    """Where the math `body` stands in the `text` of the page, from `at` on: as written, or by its last 14
    characters when the page's reading changed one of the others."""
    words = body.split()
    whole = re.compile(r"\s+".join(map(re.escape, words))).search(text, at)
    if whole:
        return whole.span()
    tail = re.compile(r"\s*".join(map(re.escape, "".join(words)[-14:]))).search(text, at)
    return (max(at, tail.end() - len(body)), tail.end()) if tail else None


def _beyond(held: dict[int, int], bodies: list[str], placed: list[tuple[int, int]], text: str) -> int:
    """The places the text groups of the spans hold beyond those the page's own count holds in the same spans
    (a place of the page that overlaps a span's source, found by its body in the text of the page, in
    order, covers that place of its text groups: law `text_groups_are_prose`, counted once)."""
    extra, at = 0, 0
    for k, body in enumerate(bodies):
        # the page's text keeps the body's white space as one blank or line, so it is found as written
        # between its edges; where the page's reading changed a character of it (`\\text{①}`), by its last
        # words, and the span is as long as the body before them
        body = unescape(body)
        found = _find(body, text, at) if text and body.strip() else None
        counted = 0
        if found:
            where, at = found
            counted = sum(1 for a, b in placed if a < at and where < b)
        extra += max(0, held.get(k, 0) - counted)
    return extra


@functools.lru_cache(maxsize=64)
def _number_lines(html: str, marks: bool = False) -> tuple[str, ...]:
    """The lines a page shows without alt text, for counting numbers: its text view with each block and each
    <br> a line of its own, a footnote marker (`<sup>2</sup>`, `[2]`) and a list's numbers left out, each line
    folded. A line is the unit because a space groups digits ("12 500") and a block break is a space to
    fold. With `marks`, a footnote marker is kept, as `present` reads it (a spaced number)."""
    page = re.sub(r"<br\s*/?>", views.BREAK, re.sub(r"<(/?)ol\b", r"<\1ul", html, flags=re.I), flags=re.I)
    q = views.reading(views.Seq(page), alt=False, marks=marks)
    # case kept: an ISO code is upper case
    return tuple(line if marks else normalize.unmarked_cased(line) for line in q.s.split(views.BREAK))


def _number_copies(text: str, v: views.Html) -> int:
    """How many copies of the number `text` the page holds: the places `present` finds it as a Number, each
    counted once (a copy is a match of `_number_pattern` with the gold's sign and, if the gold has one, its
    percent sign), counted line by line (`_number_lines`). Matches never overlap and are bounded by
    non-digits, so 12.5 is not a copy inside 12.5.7. A gold of plain or space-grouped digits ("500",
    "12 500") is also no copy where a group of digits continues across a space: 500 is not a copy in "12 500"
    and neither is 12 (a gold of three digits is not preceded by a number of up to three digits and a space,
    a gold is not followed by a space and three digits). `present` is more lenient on both counts."""
    n = numbers.number(text)
    if n is None:
        raise ValueError(f"invalid repeat number: {text!r}")
    given = numbers.NUMBER.match(text.strip())
    written = given["body"]
    pattern, plain = _number_pattern(written), re.sub(r"\s", " ", written)
    # digits that a further group could continue, and ones that are themselves a group to continue
    grouped = bool(re.fullmatch(r"\d{1,3}(?: \d{3})*", plain))
    starts_group = grouped and bool(re.match(r"\d{3}(?: |$)", plain))
    copies = 0
    gold_currency = bool(given["cur"])  # a gold `$1` counts the qualified copies of itself
    # Note: a gold written with spaces ("12 500") has a place between its groups where a footnote marker could
    # be dropped and join two numbers that `present` reads as two ("12<sup>2</sup> 500"), so it is counted on
    # the lines with their markers kept; a marker after it ("12 500<sup>1</sup>") is still not a group
    for line in _number_lines(v.html, " " in plain):
        line = normalize.typography(line)
        for m in pattern.finditer(line):
            if ((m["pre"] or "").strip() == "-") != n.negative or not (m["pct"] or not n.percent):
                continue
            if (
                
                    bool(m["pct"]) != n.percent or _unit_follows(line, m.end())
                    or (
                        bool(_CURRENCY_FIRST.match(m[0])) or _currency_around(line, m.start(), m.end())
                    ) != gold_currency
                
            ):
                # real1: a bare Number is no copy of a qualified quantity (`$1,500`, `100%`, `100
                # kg`), as `present` finds it
                continue
            if (
                re.match(r"[/\u2044]\d", line[m.end():])
                and not re.search(r"\d[/\u2044]$", line[:m.start()])
            ):
                # (A): the numerator of a fraction (`(102/635)`) is no copy of the Number; only a glued
                # a/b is a Fraction (`6351 / 409` is Number, Sym, Number)
                continue
            if _glued_to_letters(line, m):
                # fix list (4): digits inside a glued code (`SNUVR220803`) or a glued quantity (`75亿`) are no
                # copy, as the reader's tokens have it
                continue
            if (starts_group and re.search(r"(?<![\w.,])\d{1,3}(?: \d{3})* $", line[:m.start()])
                    or grouped and re.match(r" \d{3}(?!\w)", line[m.end():])):
                continue
            copies += 1
    return copies


def _unit_follows(line: str, at: int) -> bool:
    """Whether a unit or percent sign follows the number that ends at `at` (R17: the number is then no bare
    Number). A unit after a blank that the reader leaves a word (`spaced_end`, spec 2.5:
    `as`, `am`, `pm`; a chain glued to more letters or digits, `428 ml min1`) is no unit (`P < 0.05 as
    compared`)."""
    if not _UNIT_AFTER_CASED.match(line, at):
        return False
    if at < len(line) and line[at] in " \u00a0\u202f\u2009" and reader._spec_spaced_end(line, at) is None:
        word = line[at + 1 : at + 1 + len(_UNIT_AFTER_CASED.match(line, at)[0].strip())]
        # only a lower-case P word the reader leaves a word is no unit (`as`); a unit outside P cut by the
        # identifier guard (`428 ml min1`) still binds (2.5 item 5), an upper-case member of P (`123 ET`)
        # stays one, as the pinned test has it
        return word not in quantity.RESERVED or not word.islower()
    return True


def _glued_to_letters(line: str, m: re.Match) -> bool:
    """Whether the number of the match has a letter glued right before its digits (a code: `SNUVR220803`) or
    right after them (`75亿`)."""
    body_start = m.start() + len(m.group("pre") or "")
    before = line[body_start - 1] if body_start > 0 else ""
    after = line[m.end()] if m.end() < len(line) else ""
    cur = m[0][:1] in "$€£¥" if m[0] else False
    return (bool(before) and before.isalpha() and not cur) or bool(after) and after.isalpha()


def _unit_pattern(flags: int = re.I) -> re.Pattern[str]:
    """What may follow a number as its unit: `%` or `‰`, a unit of two letters or more after one space or
    none, any unit of the glued table right after it."""
    units = reader.QTY_SUFFIX
    long_ = sorted((re.escape(u) for u in units if len(u) >= 2 and u != "in"), key=lambda x: -len(x))
    every = sorted((re.escape(u) for u in units), key=lambda x: -len(x))
    # the text is folded (lower case), so the units are read in any case
    return re.compile(rf" ?(?:[%‰]|(?:{'|'.join(long_)})(?!\w))|(?:{'|'.join(every)})(?!\w)", flags)


# a line that keeps its case binds a unit as the reader does: `123 et` is no `123 ET`
_UNIT_AFTER_CASED = _unit_pattern(0)


_CURRENCY_FIRST = re.compile(r"(?:-|\(\s?)?[$€£¥]")


_CODE_BEFORE = re.compile(r"(?<![^\W\d_])([A-Z]{3})\s?$")


_CODE_AFTER = re.compile(r"\s?([A-Z]{3})(?![^\W\d_])")


def _currency_around(line: str, start: int, end: int) -> bool:
    """Whether the number at `line[start:end]` is a quantity of money as the reader reads one: a currency
    symbol before it (`$100`, `-$5`, `₹100`, `$ 100`) or after it (`100€`), an ISO 4217 code before it
    (`USD100`, `USD 100`) or after it (`100USD`, `100 USD`)."""
    before, after = line[:start], line[end:]
    head = before.rstrip()[-1:] if before[-1:] in " \u00a0" else before[-1:]
    if head and unicodedata.category(head) == "Sc":
        return True
    tail = after.lstrip(" \u00a0")[:1] if after[:1] in " \u00a0" else after[:1]
    if tail == "$" and before.count("$") % 2 == 1:
        # (2): the '$' that closes a math span (`$ (p = 0.03) $`) is no currency sign of the number
        # inside it
        tail = ""
    if tail and unicodedata.category(tail) == "Sc":
        return True
    b, a = _CODE_BEFORE.search(before), _CODE_AFTER.match(after)
    return bool(b and b[1] in quantity.ISO4217) or bool(a and a[1] in quantity.ISO4217)


def _number_pattern(written: str) -> re.Pattern[str]:
    """The number anywhere in a text, its digits and separators as `written` ("1,240" is not in "1240",
    "1 240" nor "1.240"; a space of any width is a space).

    A number starts after anything but a digit or a digit's separator, so "No.12345" holds 12345, and
    ends before anything but a digit or a separator and a digit, so "12.5" is not in "12.5.7" nor
    "12.5,3", but is in "12.5. Next"; a "-" is its sign only after a non-word character, so "E-4065"
    and "COVID-19" are positive."""
    return re.compile(r"(?<!\d)(?<!\d[.,])(?P<pre>(?<!\w)-(?=[\d$€£¥])|\(\s?)?(?:[$€£¥]\s?)?"
                      + re.escape(normalize.typography(written)) + r"(?![.,]\d)(?P<pct>\s?%)?\)?(?![\d])")
