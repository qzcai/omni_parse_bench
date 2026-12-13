"""Layout and formatting test-family runners."""
from __future__ import annotations

import bisect
import re
import unicodedata
from collections.abc import Sequence
from typing import NamedTuple

from omni_parse_bench.math import marks
from omni_parse_bench.reading import views
from omni_parse_bench.scorers.unit_tests import schema
from omni_parse_bench.scorers.unit_tests.text_claims import Text

Box = views.Box
Block = views.Block
Mark = tuple[bool, str]
MIN_PLACE_COVER = 0.5
COVER_EPS = 1e-9
AREA_EPS = 1e-9
AS_TEXT = frozenset({"text", "list", "form"})


def _mark(passed: bool, why: str) -> Mark:
    return passed, "" if passed else why


class LayoutKind(NamedTuple):
    content: Text   # its place says where; its text is shown to a reader, never compared
    kind: str       # one of views.LABELS


def layout_kind(t: LayoutKind, blocks: Sequence[Block]) -> Mark:
    """The block that holds the content's place (`holder`) is labeled `kind`; for `text`, a list or
    form block is text too (`AS_TEXT`)."""
    b = holder(t.content.place, blocks)
    if b is None: return _mark(False, f"no block covers {MIN_PLACE_COVER:.0%} of its place")
    ok = b.label in AS_TEXT if t.kind == "text" else b.label == t.kind
    return _mark(ok, f"its block is labeled {b.label!r}, not {t.kind!r}: {b.text[:60]!r}")


class LayoutAbsent(NamedTuple):
    kinds: tuple[str, ...]  # labels of views.LABELS no block may carry; never "text"


def layout_absent(t: LayoutAbsent, blocks: Sequence[Block]) -> Mark:
    """No block of the output, anywhere on the page, is labeled one of `kinds`. A label is compared as
    written: `AS_TEXT` is not applied (a list block is a list here), and `text` is never a kind, since
    `page_near_empty` reads text. Every other block, its text and its box are ignored. See
    docs/scoring/layout_absent.md."""
    bad = [b for b in blocks if any(schema.label_le(b.label, k) for k in t.kinds)]
    if not bad:
        return True, ""
    b = bad[0]
    box = ", ".join(f"{x:.2f}" for x in b.bbox)
    more = f" (and {len(bad) - 1} more)" if len(bad) > 1 else ""
    article = "an" if b.label[0] in "aeiou" else "a"
    return False, f"{article} {b.label} block at [{box}]: {b.text[:60]!r}{more}"


def holder(place: Sequence[Box], blocks: Sequence[Block]) -> Block | None:
    """The smallest block covering at least MIN_PLACE_COVER of the place's area, or None; of blocks of equal
    area (within a relative `AREA_EPS`), the first listed.

    Note: coverage of the place, not IoU, since a vendor's block may rightly be larger than our place (a list
    for an item), and the smallest is the most specific."""
    total = sum(_area(x) for x in place)
    if total <= 0: return None
    held = [b for b in blocks
            if sum(_area(_intersection(x, b.bbox)) for x in place) / total >= MIN_PLACE_COVER - COVER_EPS]
    best = None
    for b in held:
        if best is None or _area(b.bbox) < _area(best.bbox) * (1 - AREA_EPS): best = b
    return best


class Format(NamedTuple):
    # Note: before and after are context only, None when the test gives none; the context (before + span +
    # after) is found exactly, so max_diffs is always 0 (a test's args carry it, and the loader refuses more);
    # marks is what every letter or digit of the span must carry (and the ones next to it must not), absent
    # what none of them may.
    before: str | None
    span: str
    after: str | None
    max_diffs: int
    marks: tuple[str, ...]
    absent: tuple[str, ...]


def _format_page(html: str):
    """Per-page marks reading and chain-to-marks letter alignment, cached across format tests of one page."""
    from omni_parse_bench import chain

    page = chain._PAGE_RUN.get()
    key = ("format_page", html, chain.reader_rules())
    if page is not None and (cached := page.get(key)) is not None:
        return cached
    flat = marks.read(html)
    pos = [k for k, c in enumerate(flat.text) if c.isalnum()]
    # (a comment never closed hides nothing, as the marks reader reads it: the chain reads it without)
    out = chain.tokens_of_output(_UNCLOSED_COMMENT.sub("", html))
    # the page as printed, and without its struck text (a struck run is optional, whatever its length): the
    # context is placed on each, the struck letters left out of the second
    readings = [(out, pos)]
    if (bare := chain.unstruck(out)) is not None:
        readings.append((bare, [k for k in pos if "strike" not in flat.marks[k]]))
    prepared = []
    for toks, pp in readings:
        # the chain's letters and digits, each with the token it is in
        # math as the text it renders
        shown = [marks.fold(t.canon if t.cls == "Math" else t.text) for t in toks]
        cs = [c for x in shown for c in x if c.isalnum()]
        owner = [i for i, x in enumerate(shown) for c in x if c.isalnum()]
        first_of: dict[int, int] = {}
        for n, i in enumerate(owner):
            first_of.setdefault(i, n)
        ms = [flat.text[k] for k in pp]
        low = [c.lower() for c in cs]    # the marks reader reads in lower case
        to_m = None if low == ms else _align(low, ms)
        prepared.append((toks, pp, low, owner, first_of, to_m, "".join(ms), "".join(low)))
    result = (flat, prepared)
    if page is not None:
        page[key] = result
    return result


def format_mark(p: Format, v: views.Html) -> Mark:
    """Whether the span carries the marks the page prints on it (`marks`), and not the words around it, or
    none of the marks in `absent`. Reads the output's markup (`marks.read`), never the text view. See
    docs/scoring/format.md."""
    flat, prepared = _format_page(v.html)
    return marks.check(flat, p.before or "", p.span, p.after or "", p.marks, p.absent,
                       _places(p, flat, prepared))

# the most letters one reader may hold that the other does not, at one place, when the two are aligned
# (a list number, an alt text, an input value): the cost is linear, len * (2 * BAND + 1) at most
ALIGN_BAND = 64
# a stretch the two readers hold differently (maths: the chain reads what it renders, the marks reader the
# LaTeX it is written in) is crossed by the next run of WIDE_GRAM letters they share within WIDE_SPAN letters;
# at most WIDE_STEPS such crossings are tried in a page, so the cost stays linear
WIDE_SPAN, WIDE_GRAM, WIDE_STEPS = 1500, 8, 2000


def _cross(a: Sequence[str], b: Sequence[str], i: int, j: int) -> tuple[int, int] | None:
    """The nearest (di, dj) after which `a` and `b` agree for WIDE_GRAM letters, both within WIDE_SPAN."""
    grams: dict[tuple, int] = {}
    for dj in range(min(WIDE_SPAN, len(b) - j - WIDE_GRAM + 1) - 1, -1, -1):
        grams[tuple(b[j + dj : j + dj + WIDE_GRAM])] = dj
    best = None
    for di in range(min(WIDE_SPAN, len(a) - i - WIDE_GRAM + 1)):
        dj = grams.get(tuple(a[i + di : i + di + WIDE_GRAM]))
        if dj is not None and (best is None or di + dj < sum(best)):
            best = (di, dj)
        if best is not None and di >= sum(best):
            break
    return best


def _align(a: Sequence[str], b: Sequence[str]) -> dict[int, int]:
    """Map each index of `a` to the index of `b` holding the same letter, walking both in step: where they
    differ, the nearest next agreement within ALIGN_BAND letters on either side is taken (the extra letters
    of one reader are skipped); failing that, a stretch the readers hold differently is crossed (`_cross`);
    with none, a folded letter (one for one) maps. Linear: each step looks at most 2 * ALIGN_BAND + 1
    letters ahead, and at most WIDE_STEPS steps look WIDE_SPAN."""
    out: dict[int, int] = {}
    i = j = 0
    wide = WIDE_STEPS
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            out[i] = j
            i, j = i + 1, j + 1
            continue
        for d in range(1, ALIGN_BAND + 1):
            if j + d < len(b) and a[i] == b[j + d] and a[i : i + 3] == b[j + d : j + d + 3]:
                j += d    # letters only the marks reader holds
                break
            if i + d < len(a) and a[i + d] == b[j] and a[i + d : i + d + 3] == b[j : j + 3]:
                i += d    # letters only the chain holds
                break
        else:
            if wide > 0 and (step := _cross(a, b, i, j)) is not None:
                wide -= 1
                i, j = i + step[0], j + step[1]
                continue
            wide -= 1
            out[i] = j    # a folded letter: one for one
            i, j = i + 1, j + 1
    return out


def _places(p: Format, flat: marks.Marked, prepared: list) -> list[tuple[int, int, int, int]] | None:
    """Where the context (before + span + after) stands in the marks reader's text, as `present` finds it:
    the chain's windows at Words on the output's tokens (a wrapped word, a folded letter, math are read as
    everywhere), each mapped to the marks reader's characters through the letters and digits both readers
    hold (aligned where they differ: a list's numbers, an alt text, an input's value are one reader's only).
    None only when the span has no letter or digit (footnote symbols): the context is then found as
    written. When no word-level window holds the context (a span that starts or ends inside a word,
    `l'<i>Histoire`), it is placed by its letters (`_by_letters`) and the marks are read on exactly the span's
    letters."""
    from omni_parse_bench import chain
    from omni_parse_bench.scorers.unit_tests import text_claims

    lb, ls, la = (marks.letters(x or "") for x in (p.before, p.span, p.after))
    if not ls:
        return None
    found: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    # whether the span's text is on the page with its word edges relaxed, and nothing else (the context
    # around it only locates it)
    with chain.slash_bounds(p.span or ""):
        span_gold = chain.tokens_of_gold(p.span or "")
    span_rules = text_claims.claim_rules(p.span or "") - EDGE_RULES
    relaxed = any(chain.windows(span_gold, entry[0], chain.WORDS, 0, rules=span_rules) for entry in prepared)
    gb, gs, ga = (len(_gold_letters(x)) for x in (p.before, p.span, p.after))
    want_gold = "".join(_gold_letters(x) for x in (p.before, p.span, p.after))
    parts = [x for x in (p.before, p.span, p.after) if x]
    contexts = (parts[0],) if len(parts) == 1 else tuple(dict.fromkeys(sep.join(parts) for sep in ("", " ")))
    gold_contexts = []
    for context in contexts:
        with chain.slash_bounds(context):
            gold_contexts.append((chain.tokens_of_gold(context), text_claims.claim_rules(context)))
    for toks, pp, low, owner, first_of, to_m, _letters_str, _low_str in prepared:
        cs_len = len(low)
        for gold, crules in gold_contexts:
            for w in chain.windows(gold, toks, chain.WORDS, 0, rules=crules):
                start = first_of.get(w.first, cs_len)
                end = bisect.bisect_right(owner, w.last)
                if (idx := _subsequence(low, start, end, want_gold)) is None or gs == 0:
                    continue    # (letters the gold has not, a footnote mark in the span, are skipped)
                e0, e1, e2, e3 = idx[0], idx[gb] if gb else idx[0], idx[gb + gs - 1], idx[-1]
                if to_m is None:
                    m0, m1, m2, m3 = e0, e1, e2, e3
                else:
                    m0, m1, m2, m3 = to_m.get(e0), to_m.get(e1), to_m.get(e2), to_m.get(e3)
                    if m0 is None or m1 is None or m2 is None or m3 is None:
                        continue
                place = (pp[m0], pp[m1] if gb else pp[m0],
                         _past_accents(flat.text, pp[m2] + 1), pp[m3] + 1)
                found[place[0], place[3]] = place
    # no word-level window: the context by its letters, where a span edge falls inside a word of the page.
    # The span's text is a claim (signs, digits, separators, currency, case, its blanks between digits): the
    # letters place it only when the page holds the context with its word edges relaxed and nothing else
    if not found:
        want = "".join(_letters(x or "") for x in (p.before, p.span, p.after))
        for _toks, pp, _low, _owner, _first_of, _to_m, letters_str, _low_str in prepared:
            found = _by_letters(pp, letters_str, (lb, ls, la), want)
            if not relaxed:    # (a raised or lowered figure is a script: its digits are the claim)
                found = {k: v for k, v in found.items() if _script(flat, v[1], v[2])}
            if found:
                break
    if not found and relaxed and gs:
        # the context as the chain's letters, where the page holds digits of marks between them (the context
        # only locates the span): the same placing, on the readers' own letters
        for _toks, pp, low, _owner, _first_of, to_m, _letters_str, low_str in prepared:
            def at(n: int, to_m=to_m) -> int | None:
                return n if to_m is None else to_m.get(n)

            for m_start, m_end in _find_with_mark_digits(want_gold, low_str, MAX_LETTER_PLACES):
                idx = _subsequence(low, m_start, m_end, want_gold)
                if not idx or any(not _mark_digit(flat, pp, at, n) for n in range(idx[0], idx[-1])
                                  if n not in set(idx)):
                    continue
                ends = (idx[0], idx[gb] if gb else idx[0], idx[gb + gs - 1], idx[-1])
                mapped = [at(n) for n in ends]
                if None in mapped:
                    continue
                place = (pp[mapped[0]], pp[mapped[1]] if gb else pp[mapped[0]],
                         pp[mapped[2]] + 1, pp[mapped[3]] + 1)
                found[place[0], place[3]] = place
    return _exact_edges(sorted(found.values()), p, flat)


def _find_with_mark_digits(want: str, text: str, limit: int) -> list[tuple[int, int]]:
    """Exact linear-time equivalent of `[(m.start(), m.end()) for m in islice(re.finditer(
    r"\\d*".join(map(re.escape, want)), text), limit)]`, avoiding exponential regex backtracking when
    `want` holds digits and `text` has long digit runs (table pages)."""
    if not want or not text or limit <= 0:
        return []
    m, n = len(want), len(text)
    if m == 1:
        out: list[tuple[int, int]] = []
        at = text.find(want)
        while at >= 0 and len(out) < limit:
            out.append((at, at + 1))
            at = text.find(want, at + 1)
        return out
    segs: list[tuple[str, str]] = []  # (digits_before, non_digit_anchor)
    buf: list[str] = []
    for c in want:
        if c.isdecimal():
            buf.append(c)
        else:
            segs.append(("".join(buf), c))
            buf.clear()
    trail = "".join(buf)

    out = []
    c0 = want[0]
    pos = text.find(c0)
    while pos >= 0 and len(out) < limit:
        if not segs:
            # `want` is all digits (`trail == want`), text[pos] == trail[0]
            j = pos + 1
            while j < n and text[j].isdecimal():
                j += 1
            p = pos + 1
            ok = True
            for ch in trail[1:-1]:
                p = text.find(ch, p, j)
                if p < 0:
                    ok = False
                    break
                p += 1
            end = -1
            if ok:
                last = text.rfind(trail[-1], p, j)
                if last < 0:
                    ok = False
                else:
                    end = last + 1
            if not ok:
                pos = text.find(c0, j)
                continue
            out.append((pos, end))
            pos = text.find(c0, end)
            continue

        cur = pos
        ok = True
        jump_to = pos + 1
        for idx, (digs, anchor) in enumerate(segs):
            if idx == 0 and not digs:
                cur += 1
                continue
            p = cur + 1 if idx == 0 else cur
            rem = digs[1:] if idx == 0 else digs
            j = p
            while j < n and text[j].isdecimal():
                j += 1
            if j >= n or text[j] != anchor:
                if idx == 0:
                    jump_to = j
                ok = False
                break
            for ch in rem:
                p = text.find(ch, p, j)
                if p < 0:
                    if idx == 0:
                        jump_to = j
                    ok = False
                    break
                p += 1
            if not ok:
                break
            cur = j + 1

        end = cur
        if ok and trail:
            j = cur
            while j < n and text[j].isdecimal():
                j += 1
            p = cur
            for ch in trail[:-1]:
                p = text.find(ch, p, j)
                if p < 0:
                    ok = False
                    break
                p += 1
            if ok:
                last = text.rfind(trail[-1], p, j)
                if last < 0:
                    ok = False
                else:
                    end = last + 1
        if ok:
            out.append((pos, end))
            pos = text.find(c0, end)
        else:
            pos = text.find(c0, jump_to)
    return out


_UNCLOSED_COMMENT = re.compile(r"<!--(?![\s\S]*?-->)")
EDGE_RULES = frozenset({"word_edges", "window_edges"})


def _script(flat: marks.Marked, start: int, end: int) -> bool:
    """Whether every letter or digit of `flat.text[start:end]` carries a script mark (`sup` or `sub`)."""
    cs = [k for k in range(start, end) if flat.text[k].isalnum()]
    return bool(cs) and all(flat.marks[k] & {"sup", "sub"} for k in cs)


def _past_accents(text: str, end: int) -> int:
    """`end` moved past the combining accents written right after the span's last letter: they are the span's
    (a letter and its accent are one character; the mark of the accent must be the mark of the letter)."""
    while end < len(text) and unicodedata.category(text[end]) in ("Mn", "Me"):
        end += 1
    return end


def _gold_letters(text: str | None) -> str:
    """The letters and digits of a test's text as the chain reads them (maths as the text it renders)."""
    from omni_parse_bench import chain

    if not text:
        return ""
    with chain.slash_bounds(text):
        toks = chain.tokens_of_gold(text)
    return "".join(c for t in toks for c in marks.fold(t.canon if t.cls == "Math" else t.text) if c.isalnum())


def _subsequence(low: list[str], start: int, end: int, want: str) -> list[int] | None:
    """The indices in `low[start:end]` of `want`, letter by letter in order, the letters of the page between
    them skipped (None if some letter of `want` is not found)."""
    out: list[int] = []
    i = start
    for c in want:
        while i < end and low[i] != c:
            i += 1
        if i >= end:
            return None
        out.append(i)
        i += 1
    return out


def _mark_digit(flat: marks.Marked, pp: list[int], at, n: int) -> bool:
    """Whether the page letter `n` of the chain is a digit of a footnote mark (raised, or in brackets)."""
    k = at(n)
    if k is None or k >= len(pp):
        return False
    f = pp[k]
    raised = bool(flat.marks[f] & {"sup", "sub"})
    return flat.text[f].isdigit() and (raised or flat.text[max(0, f - 1)] in "[(")


def _exact_edges(places: list[tuple[int, int, int, int]], p: Format, flat: marks.Marked,
                 ) -> list[tuple[int, int, int, int]]:
    """Of the places the context has by its letters, those that also hold the context's own edge symbols
    (`-distinguishing)` is found where the page writes `-distinguishing)`, not at every `distinguishing`),
    when there are any; else all of them. Present's word edges leave a symbol at the edge free, a test's
    context is there to tell one place from another."""
    context = "".join(x or "" for x in (p.before, p.span, p.after))
    text = "".join(marks.fold(c) for c in context if not c.isspace())
    lead = text[:len(text) - len(text.lstrip("".join(c for c in text if not c.isalnum())))]
    trail = text[len(text.rstrip("".join(c for c in text if not c.isalnum()))):]
    if not (lead or trail):
        return places
    kept = [x for x in places
            if flat.text[max(0, x[0] - len(lead)):x[0]].lower() == lead.lower()
            and flat.text[x[3]:x[3] + len(trail)].lower() == trail.lower()]
    return kept or places


def _letters(text: str) -> str:
    """The letters and digits of `text` as the marks reader holds them (folded)."""
    import html as _html

    return "".join(c for c in marks.read(_html.escape(text)).text if c.isalnum())


MAX_LETTER_PLACES = 1000    # the most places the letter search keeps


def _by_letters(pos: list[int], letters: str, widths: tuple[int, int, int], want: str,
                ) -> dict[tuple[int, int], tuple[int, int, int, int]]:
    """Each place of the context's letters in the page's letters (str.find: linear for one pattern, at most
    MAX_LETTER_PLACES kept): where a span starts or ends inside a word of the page (`l'<i>Histoire`), the
    formatting is then read on exactly the span's letters, a letter of the word outside it is a neighbour."""
    lb, ls, la = widths
    out: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    at = letters.find(want)
    while at >= 0 and len(out) < MAX_LETTER_PLACES:
        end = at + lb + ls + la
        out[at, end] = (pos[at], pos[at + lb] if lb else pos[at], pos[at + lb + ls - 1] + 1, pos[end - 1] + 1)
        at = letters.find(want, at + 1)
    return out


def _area(b: Sequence[float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _intersection(a: Sequence[float], b: Sequence[float]) -> Box:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])

