# ruff: noqa: E501
"""The verbatim test family: the region between two anchors holds exactly the test's content. The region's
structure (pairing anchors, the failure text, trimming) is `regions`; what a region leaves out and how it is
compared are here."""
from __future__ import annotations

import dataclasses
import itertools
import re
import unicodedata
from typing import Any, NamedTuple

from omni_parse_bench.reading import caps, normalize, reader, views
from omni_parse_bench.chain import policy
from omni_parse_bench.math import quantity
from omni_parse_bench.scorers.unit_tests import blank_fields, empty_page, quantifiers, regions

Mark = tuple[bool, str]


class Verbatim(NamedTuple):
    start: str | None       # the text the region follows, matched exactly; None: the page start
    end: str | None         # the text that ends it, matched exactly; None: the page end
    content: str | None     # everything the page prints between them; None: nothing
    max_diffs: int          # edits allowed over the whole content; 0 when there is none


# Note: where fold joins a hyphen a line broke after ("self-" then "aware"), a region writes this mark
# instead, so that the hyphen can be read either way: kept ("self-aware") or joined ("selfaware"), never as a
# space. A page's own NUL is read as U+FFFD, as an HTML parser reads it, and the loader refuses one in a
# verbatim test's text, so the mark is only ever a joined hyphen.
WRAP = "\x00"


# A hyphen after a letter in a folded anchor: the scorer finds the anchor across a line break
# ("Self-<br>aware"), but an output that joins the word ("Selfaware") or splits it ("Self aware") loses it,
# and the test would fail on the layout rather than on the region. The loader refuses it.
WRAPS = re.compile(r"[^\W\d_]-")
_BLANK_GROUP = re.compile(r"\d[\u00a0\u202f\u2009]\d")  # (as text_claims: a gold that groups digits with a no-break or thin space)


def verbatim(t: Verbatim, v: views.Html) -> Mark:
    """The text between `start` and `end` is `content` as a whole, within `max_diffs` edits, for every copy
    of `start` on the page: a closed world, so anything written there that the page does not print fails.
    See docs/scoring/verbatim.md.

    The page is the text view without image descriptions, nothing for an element that holds nothing (as
    `page_near_empty`), folded as a region reads it (`region_fold`), in the html's order: a table is read
    cell by cell, row by row, and a region runs on across it. An anchor is a copy of its text at a word edge,
    under `region_fold` (`folded_anchors`). Each copy of `start` opens a region that runs to the first copy of
    `end` after it
    (or to the page end); without a `start`, one region opens at the page start.

    Law `script_spellings`: a raised or lowered run of digits is one script however it is spelt,
    `<sup>2</sup>`, `$^{2}$`, `$^2$` or the glyph `²` (and `<sub>`, `$_{2}$`, `$_2$`, `₂`), so the page is
    also read with each script written as its glyph and as its element: a content that writes the script as
    a word of its own (`R 2`) or as the glyph (`R²`) meets every spelling. A raised run is never a
    lowered one."""
    mark = _chain_verbatim(t, v)
    if mark[0] or not _SCRIPTS.search(v.html):
        return mark
    for html in _script_readings(v.html):
        if html != v.html and (alt := _chain_verbatim(t, views.html(html)))[0]:
            return alt
    return mark


_RAISED = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
_LOWERED = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089"
_SCRIPT_FORMS = {
    "sup": (
        re.compile(r"<sup>(\d{1,3})</sup>", re.I), re.compile(r"\$\^(?:\{(\d{1,3})\}|(\d))\$"),
        re.compile(f"[{_RAISED}]+"), _RAISED,
    ),
    "sub": (
        re.compile(r"<sub>(\d{1,3})</sub>", re.I), re.compile(r"\$_(?:\{(\d{1,3})\}|(\d))\$"),
        re.compile(f"[{_LOWERED}]+"), _LOWERED,
    ),
}
_SCRIPTS = re.compile(rf"<su[pb]>\d|\$[\^_]|[{_RAISED}{_LOWERED}]", re.I)


def _script_readings(html: str) -> list[str]:
    """The page with every raised or lowered run of digits written as its glyph, and as its element."""
    glyph, element = html, html
    for kind, (el, math, run, glyphs) in _SCRIPT_FORMS.items():
        table = str.maketrans("0123456789", glyphs)
        digits = {c: str(d) for d, c in enumerate(glyphs)}
        glyph = el.sub(lambda m, table=table: m[1].translate(table), glyph)
        glyph = math.sub(lambda m, table=table: (m[1] or m[2]).translate(table), glyph)
        element = math.sub(lambda m, kind=kind: f"<{kind}>{m[1] or m[2]}</{kind}>", element)
        element = run.sub(
            lambda m, kind=kind, digits=digits: f"<{kind}>{''.join(digits[c] for c in m[0])}</{kind}>",
            element,
        )
    return [glyph, element]


_GLUED_SUP = re.compile(r"(?<=[^\W\d_])<sup>(\d{1,3})</sup>", re.I)
_RAISED_AFTER_LETTER = re.compile(r"(?<=[^\W\d_])(?:\^(\d{1,3})(?!\d)|([\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+))")


def _as_digits(m: re.Match) -> str:
    return m.group(1) or m.group(2).translate(_FROM_RAISED)


_RAISED_TABLE = str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")
_FROM_RAISED = {ord(b): a for a, b in zip("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079", strict=True)}


def _chain_verbatim(t: Verbatim, v: views.Html) -> Mark:
    """The closed region on the chain (`chain.py`): anchors are copies of `start` and `end` at Words, at token
    edges, budget 0; each anchor of `start` pairs with the first copy of `end` after it, and is closed only if
    no other anchor comes between; the region between them equals `content` as a whole at Text, within
    `max_diffs` (a region runs across table cells). For all anchors: every one must be closed and right."""
    from omni_parse_bench import chain
    # K: a page's own NUL is read as U+FFFD, as the text path reads it
    out = chain.tokens_of_output(empty_page.NOTHING.sub("", v.html).replace(WRAP, "\ufffd"))
    result = _region_check(t, out)
    if not result[0] and getattr(out, "folded", None) is not None:
        # an anchor may stand inside a math span that renders as text (`$\\text{M-20-06 (section 31.3).}$`):
        # the page read with its math spans as the text they render is the other reading, add-only
        # (law `text_groups_are_prose`, present-text.md "Math spans and their limits")
        rendered = list(out.folded)
        if not any(x.math for x in chain.tokens_of_gold(t.content or "")):
            other = _region_check(t, rendered)
            if other[0]:
                return other
    # a gold with a lowered glyph (`R₂`) is not the raised figure (raised is not lowered): no other reading
    lowered = any(unicodedata.decomposition(c).startswith("<sub>") for c in t.content or "")
    if not result[0] and not lowered and _GLUED_SUP.search(v.html):
        # a raised figure glued after a letter (`R<sup>2</sup>`) is a footnote mark or the digit of `R2`, as
        # `present` reads it (rule `sup_digits`): the page with it written as a digit is the other reading,
        # add-only; `R` alone stays wrong, the raised figure is content here
        other = _region_check(t, chain.tokens_of_output(_GLUED_SUP.sub(r"\1", empty_page.NOTHING.sub(
            "", v.html).replace(WRAP, "\ufffd"))))
        if other[0]:
            return other
    if not result[0] and _GLUED_SUP.search(v.html):
        # the raised figure as its glyph (`Mg<sup>2</sup>` is `Mg²`, as `present` reads it): add-only
        page = empty_page.NOTHING.sub("", v.html).replace(WRAP, "\ufffd")
        glyphs = _GLUED_SUP.sub(lambda m: m.group(1).translate(_RAISED_TABLE), page)
        other = _region_check(t, chain.tokens_of_output(glyphs), at_text=True)
        if other[0]:
            return other
    if not result[0] and not lowered and _RAISED_AFTER_LETTER.search(v.html):
        # a raised figure typed after a letter (`x^2`, `x²`) is the footnote mark or the digit of `x2` too, as
        # `present` reads it (rule `sup_digits`): the page with it written as a digit is the other reading, add-only
        page = empty_page.NOTHING.sub("", v.html).replace(WRAP, "\ufffd")
        digits = _RAISED_AFTER_LETTER.sub(_as_digits, page)
        other = _region_check(t, chain.tokens_of_output(digits))
        if other[0]:
            return other
    if not result[0] and (bare := getattr(out, "bare", None)) is not None:
        # a short struck run is optional (law `struck_is_optional`, as every text claim reads a page): the
        # page without it is the other reading, add-only
        other = _region_check(t, bare)
        if other[0]:
            return other
    return result


def _region_check(t: Verbatim, out: list, at_text: bool = False) -> Mark:
    from omni_parse_bench import chain
    free = policy.locator_rules(policy.CONTENT)  # no seam rule; a footnote mark in the region is content
    if not _BLANK_GROUP.search(t.content or ""):
        # as every text claim reads a page (`text_claims.claim_rules`): an ASCII space never groups digits, so the
        # seam of two cells is the blank of `123 456` and `372 221` (a row of a table is read as its cells)
        free = free - {"group_seam"}
    # anchors are LOCATED, not scored: a gold space deleted in one stays free; the content between
    # them is scored
    located = policy.locator_rules(policy.LOCATED)
    literal, folded = getattr(out, "literal", None), getattr(out, "folded", None)
    blanked = getattr(out, "folded_blanks", None)
    out = _cut_quantities_at_anchors(out, [a for a in (t.start, t.end) if a])
    if literal is not None:
        out = chain.with_literal(out, literal, folded, blanked)

    if t.start is None:
        opens = [(-1, -1)]
    elif not (anchors := _anchor_copies(out, located, t.start, t.end)):
        return False, f"start {t.start[:60]!r} not found whole, at a word edge"
    else:
        opens = [(a.first, a.last) for a in anchors]
    ends = None
    if t.end is not None:
        ends = _anchor_copies(out, located, t.end)
        if not ends:
            return False, f"end {t.end[:60]!r} not found whole, at a word edge"
    anchored = t.start is not None or t.end is not None
    # Note: dots are blank on the gold's side as on the page's (`_dots_blank`): a gold of only dots is blank
    readings = _content_readings(t.content or "")
    golds = [_dots_blank(_uncompared(g), anchored) for g in readings]
    gold = golds[0]
    # the content's other readings (a comb of single characters apart, `≤6 9`, as written: law `comb joining`,
    # a positive claim passes on either): add-only
    golds += [_dots_blank(_uncompared(alt), anchored) for g in readings for alt in (getattr(g, "galts", None) or {}).values()]
    reasons = []
    for k, c in enumerate(regions.pair(t.start, t.end, opens, ends, len(out))):
        if c.stop is None:
            reasons.append(regions.label(k, len(opens), c.why))
            continue
        region = regions.trim(_dots_blank(_uncompared(out[c.last + 1:c.stop]), anchored))
        # the page's other reading of its math: add-only
        has_math = any(x.cls == chain.MATH for x in out[c.last + 1:c.stop])    # no math, no other reading
        lit = chain.literal_slice(out, c.last + 1, c.stop, gold) if has_math else None
        lit = None if lit is None else regions.trim(_dots_blank(_uncompared(lit), anchored))
        # and its math spans read as the text they render (`($p = 0.068$)` is `(p = 0.068)`): add-only
        rendered = [regions.trim(_dots_blank(_uncompared(r), anchored))
                    for r in (chain.rendered_slices(out, c.last + 1, c.stop, gold) if has_math else [])]
        # Note: the region is read at present's level (Cased: case and marks kept, a wrap or struck run free,
        # a raised run the page writes as an element free as present reads it); the chain keeps a Cased
        # claim's budget at 0, so a test with edits to spend is read at Text
        point, rules = (chain.CASED if not (t.max_diffs or at_text) else chain.TEXT), free

        def held(x, point=point, rules=rules) -> bool:
            return any(chain.equal(g, x, point, t.max_diffs, rules=rules) for g in golds)

        if not held(region) and not (lit is not None and held(lit)) and not any(held(r) for r in rendered):
            have = re.sub(r"\s+", " ", "".join(x.text for x in region)).strip()
            want = re.sub(r"\s+", " ", "".join(x.text for x in gold)).strip()
            shown, wanted = _difference(have, want)
            why = f"{_where(t)} holds {shown} where the gold has {wanted} (max_diffs {t.max_diffs})"
            reasons.append(regions.label(k, len(opens), why))
    return regions.summary(reasons)


def _inside(spans: list[tuple[int, int]]):
    """A test `inside(a, b)`: whether some span (first, last) holds [a, b], in log time per query: the
    spans sorted by start, with the furthest end among those starting at or before each."""
    from bisect import bisect_right
    from itertools import accumulate

    spans = sorted(spans)
    starts = [a for a, _ in spans]
    reach = list(accumulate((b for _, b in spans), max))

    def inside(a: int, b: int) -> bool:
        k = bisect_right(starts, a)
        return k > 0 and b <= reach[k - 1]

    return inside


def _anchor_copies(out: list, located: Any, text: str, longer: str | None = None) -> list:
    """The copies of the anchor `text` in the output's tokens: windows at Words, token edges, budget 0, under
    the LOCATED rules; not those spaced across a wrapped word, nor (with `longer`) those inside a copy of the
    longer text."""
    from omni_parse_bench import chain
    if not _BLANK_GROUP.search(text):
        located = located - {"group_seam"}  # (an ASCII space never groups: the anchor `30.42 118` meets two cells)
    gold_tokens = chain.tokens_of_gold(text)
    ws = _anchor_windows(gold_tokens, out, located, text)
    ws = [_with_written_tail(w, gold_tokens, out, text) for w in ws]
    ws = [w for w in ws if not _spaced_across_wrap(gold_tokens, out[w.first : w.last + 1])]
    if longer is not None and len(longer) > len(text):
        outer = _anchor_windows(chain.tokens_of_gold(longer), out, located, longer)
        inside = _inside([(o.first, o.last) for o in outer])
        ws = [w for w in ws if not inside(w.first, w.last)]
    return quantifiers.select(ws)


def _anchor_windows(gold, out, located, text):
    """Reuse raw anchor windows only for an identical page reading and matching rules."""
    found = _anchor_windows_under(gold, out, located, text)
    if not found and "marks_free" in located:
        # an anchor that writes a mark itself (`b* c`, `Mean (SD)*`) is also read with the page's marks kept,
        # as the region's content is (add-only: a mark the gold writes is the page's)
        found = [_with_own_marks(w, gold, out) for w in
                 _anchor_windows_under(gold, out, policy.locator_rules(policy.CONTENT), text)]
    return found


def _with_written_tail(w, gold, out, text=""):
    """The window, ended on the page's own tokens that the anchor writes after the last token the chain's
    match took (a unit after its number: `add 1/2 cup`, a footnote mark or a leader the gold writes:
    `Smith [1]`, `Regulation ....`): the match leaves what is free to leave out, but the anchor's own text
    is the anchor's, not the region's. Extended only while the page's text from the window's start, without
    blanks, is still a prefix of the anchor's (case folded), so it never takes a token the anchor does not
    write."""
    start = "".join("".join(t.text.split()) for t in out[w.first : w.last + 1]).casefold()
    # (the anchor's tokens, then its text as written: the reader drops a leader from the tokens of a gold)
    for want in ("".join("".join(t.text.split()) for t in gold).casefold(), "".join(text.split()).casefold()):
        have, last = start, w.last
        if len(have) >= len(want) or not want.startswith(have):
            continue
        while last + 1 < len(out) and len(have) < len(want):
            piece = "".join(out[last + 1].text.split()).casefold()
            if piece and not want.startswith(have + piece):
                break
            have += piece
            last += 1
        if have == want:
            return w._replace(last=last)
    return w


def _with_own_marks(w, gold, out):
    """The window, ended on the page's marks that the gold's own last symbol writes (`b*`: the star after
    the `b` is the anchor's, not the region's)."""
    last = w.last
    while (gold and gold[-1].cls == reader.SYM and last + 1 < len(out) and out[last + 1].cls == reader.MARK
           and out[last + 1].text == gold[-1].text):
        last += 1
    return w if last == w.last else w._replace(last=last)


def _anchor_windows_under(gold, out, located, text):
    from omni_parse_bench import chain
    from omni_parse_bench.chain import equiv

    page = chain._PAGE_RUN.get()
    if page is None:
        return chain.windows(gold, out, chain.WORDS, 0, rules=located)

    tail = (text, frozenset(located), chain.reader_rules(), equiv.key(), chain._SPANNING.get())
    key = ("verbatim_anchor_windows", id(out), *tail)
    cached = page.get(key)
    if cached is not None and cached[0] is out:
        return cached[1]
    sig = (
        tuple(out), getattr(out, "text", ""), getattr(out, "in_cell", False),
        getattr(out, "_src", None),
        *(None if (v := getattr(out, f"_{n}_val", chain._UNSET)) is chain._UNSET or v is None
          else (tuple(v), getattr(v, "text", ""), getattr(v, "in_cell", False))
          for n in ("literal", "folded", "folded_blanks", "bare")),
    )
    ckey = ("verbatim_anchor_windows_content", sig, *tail)
    if ckey in page:
        res = page[ckey]
        page[key] = (out, res)
        return res
    res = tuple(chain.windows(gold, out, chain.WORDS, 0, rules=located))
    page[key] = (out, res)
    page[ckey] = res
    return res


_LINE_END_HYPHEN = re.compile(r"([^\W\d_])([-\u2010\u2011])[ \t]*\n[ \t]*")




def _content_readings(content: str) -> list[list]:
    """The tokens of the test's content, in each reading it admits. A line break the content holds after a
    hyphen that follows a letter (a text layer's line end) is a wrapped word, as on a page: the hyphen is free
    to be kept or dropped (docs/scoring/verbatim.md, Comparison), each one on its own, so a content with two
    of them reads four ways. The first reading keeps every hyphen. Past `caps.MAX_WRAP_CHOICES` of them it reads
    all kept or all joined."""
    from omni_parse_bench import chain
    found = list(_LINE_END_HYPHEN.finditer(content))
    if not found:
        return [chain.tokens_of_gold(content)]
    if len(found) > caps.MAX_WRAP_CHOICES:
        return [chain.tokens_of_gold(_LINE_END_HYPHEN.sub(repl, content)) for repl in (r"\1\2", r"\1")]
    readings = []
    for choice in itertools.product((False, True), repeat=len(found)):
        parts, at = [], 0
        for m, joined in zip(found, choice, strict=True):
            parts += [content[at:m.start()], m[1] if joined else m[1] + m[2]]
            at = m.end()
        readings.append(chain.tokens_of_gold("".join(parts) + content[at:]))
    return readings


def _cut_quantities_at_anchors(out: list, anchors: list[str]) -> list:
    """ an anchor may cut between a number and its unit (`nm)` after `795 nm`). A quantity
    with a unit is cut into its number, the blank and the unit word where an anchor starts with the unit's
    letters or ends with the number's digits; the content between then reads the number alone."""
    from omni_parse_bench import chain
    if not any(x.cls == chain.QTY for x in out):
        return out
    folded = [chain.tokens_of_gold(a) for a in anchors]
    texts = ["".join(x.text for x in f) for f in folded]
    res: list = []
    for tok in out:
        if tok.cls != chain.QTY:
            res.append(tok)
            continue
        head, blank, unit = quantity.split_unit(tok.canon)
        if not unit or not tok.text.startswith(head) or len(tok.text) != len(head) + len(blank) + len(unit):
            res.append(tok)
            continue
        if not any(a.startswith(unit) or a.rstrip().endswith(head) for a in texts):
            res.append(tok)
            continue
        e = tok.start + len(head)
        res.append(dataclasses.replace(tok, cls=chain.QTY, text=head, canon=head, end=e))
        if blank:
            res.append(
                dataclasses.replace(
                    tok, cls=chain.SPACE, text=blank, canon=blank, start=e, end=e + len(blank),
                )
            )
        res.append(
            dataclasses.replace(
                tok, cls=chain.WORD, text=unit, canon=unit, start=e + len(blank), end=tok.end, script="",
            )
        )
    # a page nothing was cut in is the page as read, with its other readings (a leading raised mark read away,
    # a struck run, a comb as written): a new list would lose them
    return res if len(res) != len(out) else out


def _where(t: Verbatim) -> str:
    return (f"between {t.start[:40]!r} and {t.end[:40]!r}" if t.start is not None and t.end is not None
            else f"after {t.start[:40]!r} to the page end" if t.start is not None
            else f"from the page start to {t.end[:40]!r}" if t.end is not None else "the page")


_BULLETS = frozenset("•‣◦▪▶∙●")


def _dots_blank(tokens: list, anchored: bool = True) -> list:
    """ (space_charged): a stretch whose whole content is dots or ellipses (`…`, `...`, `...`, any
    count) is blank: the blank-field rule, apart from the leader law."""
    from omni_parse_bench import chain
    # a region with no anchor is the whole page, and a page of only dots is no blank field
    if anchored and tokens and all(
            x.cls in (chain.SPACE, chain.BREAK)
            or (x.cls == chain.SYM and x.text in ".\u2026\u00b7") for x in tokens):
        return []
    return tokens


def _uncompared(tokens: list) -> list:
    """What the region relation leaves out of both the region and the content, as `verbatim` always has: a run
    of underscores that touches no word or number (a line printed to write on) and a bullet glyph before a
    space or opening a line (a list's mark). A parameter of the relation (`schema.py`, row `verbatim`),
    applied to the tokens of both sides. A footnote mark is not touched: it is a kept `Mark` at Text, never
    equal to a quantity."""
    from omni_parse_bench import chain
    keep: list = []
    n = len(tokens)
    for i, tok in enumerate(tokens):
        if tok.cls == chain.SYM and tok.text == "_":
            j, k = i, i
            while j > 0 and tokens[j - 1].cls == chain.SYM and tokens[j - 1].text == "_":
                j -= 1
            while k + 1 < n and tokens[k + 1].cls == chain.SYM and tokens[k + 1].text == "_":
                k += 1
            before = tokens[j - 1].cls if j > 0 else None
            after = tokens[k + 1].cls if k + 1 < n else None
            if before not in (chain.WORD, chain.QTY) and after not in (chain.WORD, chain.QTY):
                continue
        if tok.cls == chain.SYM and tok.text in _BULLETS and (
                i + 1 == n or tokens[i + 1].cls in (chain.SPACE, chain.BREAK)
                or not keep or keep[-1].cls == chain.BREAK):
            # a bullet opening a line is one spaced or glued (`•Measurement`, normalize `_bullet_boxes`)
            continue
        if tok.cls in (chain.SPACE, chain.BREAK) and keep and keep[-1].cls in (chain.SPACE, chain.BREAK):
            continue    # a dropped glyph leaves one space, as a run of white space is one
        keep.append(tok)
    return keep


def _spaced_across_wrap(gold: list, window: list) -> bool:
    """Whether an anchor reads a space where the page breaks a word at a line end: the halves of a wrapped
    word are one word (`selfaware`), so a gold with a space at the very place of the wrap (`self aware`) is no
    copy. The place is the count of letters before it, which a copy shares with the gold whatever spaces the
    gold deletes elsewhere; the same halves elsewhere in the text do not matter."""

    def letters(tokens: list) -> int:
        return sum(len(t.canon) for t in tokens if t.cls in (reader.WORD, reader.QTY))

    places = {letters(window[:x]) for x, t in enumerate(window) if t.cls == reader.WRAP}
    if not places:
        return False
    seen = 0
    for t in gold:
        if t.cls == reader.SPACE and seen in places:
            return True
        seen += letters([t])
    return False


def verbatim_anchor_copies(page_text: str, anchor: str) -> int:
    """How many copies of `anchor` the scorer finds in `page_text` (a page's full text, as a gold author holds
    it): a `verbatim` anchor must have exactly one. See docs/scoring/verbatim.md, Building a verbatim test."""
    return len(folded_anchors(anchor, region_fold(page_text)))


def region_fold(s: str) -> str:
    """`normalize.fold`, with two things kept that it would lose: `WRAP` where it joins a hyphen a line broke
    after, and a run of underscores that touches a letter or a digit on either side ("foo___bar", "token____",
    "____init"), which it would fold as a leader."""
    return normalize._cased(s, line_mark=WRAP, keep_word_underscores=True).lower()


def folded_anchors(text: str, page: str, inside: str | None = None) -> list[tuple[int, int]]:
    """The copies of `text` in the region-folded `page` at a word edge (not inside a longer word, not cut out
    of a longer number), as spans of `page`. They are found with every `WRAP` removed from both, so a hyphen
    a line broke after is joined as fold joins it: one equivalence, with no retry without spaces. A copy
    inside a copy of the longer text `inside` (the start `Table 3` inside the end `Table 3 (continued)`) is
    that text's, not a copy."""
    want = region_fold(text).replace(WRAP, "")
    kept = [k for k, c in enumerate(page) if c != WRAP]
    flat = page.replace(WRAP, "")
    spans = [(kept[i], kept[j - 1] + 1) for i, j in blank_fields.folded_copies(want, flat, False)]
    if inside and len(region_fold(inside).replace(WRAP, "")) > len(want):
        outer = folded_anchors(inside, page)
        inside = _inside(outer)
        spans = [(i, j) for i, j in spans if not inside(i, j)]
    return spans


def _difference(got: str, want: str, n: int = 60) -> tuple[str, str]:
    """The two texts as a failure shows them: whole when short, else from a little before where they first
    differ; "nothing" for an empty one."""
    i = next((k for k, (x, y) in enumerate(zip(got, want, strict=False)) if x != y), min(len(got), len(want)))
    a = max(0, i - 20) if max(len(got), len(want)) > n else 0
    def show(s: str) -> str:
        part = s[a:a + n]
        return "nothing" if not s else repr(("…" if a else "") + part + ("…" if a + n < len(s) else ""))
    return show(got), show(want)
