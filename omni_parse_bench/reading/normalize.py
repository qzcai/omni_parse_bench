# ruff: noqa: E501
"""Folds on plain strings, and the character steps `fold.py` runs. `fold` (lower case, spacing and typography
made plain, leaders and footnote brackets removed), `fold_cased` and `squeeze` (`fold` with every space
removed) are what the gold loader measures lengths and stop strings with, and what `repeat` and a few table
reads compare with. Whether a test's text is found on a page is not decided here: that is the chain's
(`chain/__init__.py`), which reads both sides as tokens and uses these steps (`nfkc`, `typography`, `boxes`,
`leaders_sp`) one by one through `fold.FOLD`. Also here: `continuations` (the line-end hyphen readings)
and `read_math` (a text view's math spans, projected).
"""
from __future__ import annotations

import contextvars
import functools
import re
import sys
import unicodedata

import regex

from omni_parse_bench.math import mathspans, texsymbols
from omni_parse_bench.reading import joiners, leaders, views

# Note: Cf is the whole invisible-formatting category, so a stray one (a zero-width space in "Ac\u200bme")
# never splits a word, except the joiners ZWNJ and ZWJ, which are dropped only where they draw nothing
# (`reading/joiners.py`); but the prepended concatenation marks are Cf and printed (the Arabic number
# sign U+0600 draws under the digits it precedes), so they stay.
_VISIBLE_FORMAT = frozenset("\u0600\u0601\u0602\u0603\u0604\u0605\u06dd\u070f\u0890\u0891\u08e2"
                            "\U000110bd\U000110cd")
# Note: a combining stroke overlay (U+0335, U+0336) or low line (U+0332) draws a strikethrough or an underline
# on the letter before it: the letter is the same letter, so the mark is dropped (`format` reads it first)
_OVERLAYS = "\u0332\u0335\u0336"
# Note: the Arabic tatweel (kashida, U+0640) only stretches a letter; the letter is the same letter
_TATWEEL = "\u0640"
# Note: the rest of Unicode's Default_Ignorable_Code_Point set (not Cf) draws nothing and is dropped
# (M705): the combining grapheme joiner U+034F, the Khmer inherent vowels U+17B4 and U+17B5, the
# standard variation selectors U+FE00 to U+FE0D, the reserved ignorables (U+2065, U+FFF0 to U+FFF8,
# U+E0000 to U+E0FFF). Kept, by the joiner decision: the Mongolian free variation selectors U+180B
# to U+180D and U+180F (they choose a letter's form) and a Hangul filler inside Hangul (part of an
# old syllable; elsewhere it draws nothing, `_FILLERS`).
_DEFAULT_IGNORABLE = "\u034f\u17b4\u17b5\ufe00-\ufe0d\u2065\ufff0-\ufff8\U000e0000-\U000e0fff"
_FILLERS = regex.compile(r"(?<!\p{Script=Hangul})[\u115f\u1160\u3164\uffa0]+(?!\p{Script=Hangul})")
_INVISIBLE = re.compile("[\ue000-\uf8ff" + _OVERLAYS + _TATWEEL + "\ufe0e\ufe0f" + _DEFAULT_IGNORABLE
                         + "".join(
    re.escape(c) for c in map(chr, range(sys.maxunicode + 1))
    if unicodedata.category(c) == "Cf" and c not in _VISIBLE_FORMAT and c not in "\u200c\u200d") + "]")


def invisible(s: str) -> str:
    """`s` without its invisible characters: the Cf formatting characters, private use, variation selectors,
    overlays and the tatweel, and the joiners ZWNJ and ZWJ where they draw nothing (`joiners.drop_inert`)."""
    return _INVISIBLE.sub("", _FILLERS.sub("", joiners.drop_inert(s)))
# Note: in Indic scripts (Malayalam above all) a chillu is one letter however it is encoded: the atomic letter
# (U+0D7A-U+0D7F, U+0D54-U+0D56) or its legacy sequence consonant + virama + ZWJ; both fold to the atomic
# chillu. A ZWJ or ZWNJ is dropped where it draws nothing and kept where it does (`reading/joiners.py`).
_CHILLU = {"\u0d23": "\u0d7a", "\u0d28": "\u0d7b", "\u0d30": "\u0d7c", "\u0d32": "\u0d7d",
           "\u0d33": "\u0d7e", "\u0d15": "\u0d7f", "\u0d2e": "\u0d54", "\u0d2f": "\u0d55",
           "\u0d34": "\u0d56"}
_LEGACY_CHILLU = re.compile("([" + "".join(_CHILLU) + "])\u0d4d\u200d")


# Note: law `arabic_joining`: Arabic yeh (U+064A) and Persian yeh (U+06CC), and Arabic kaf (U+0643) and
# Persian keheh (U+06A9), draw the same glyph at the start and in the middle of a word and differ at its end
# and alone (two dots below, an inner mark); the alef maksura (U+0649) and the Persian yeh draw the same
# dotless glyph at the end and alone. Each pair is one letter exactly there, written as the Arabic code
# point (so a text in Arabic code points is left as it is); every other pair stays two letters. The
# position follows the Arabic joining rules from the neighbouring letters of the word (a mark is transparent, a  # noqa: E501
# ZWNJ breaks the join, a ZWJ joins).
_RIGHT_JOINING = (
    {0x0622, 0x0623, 0x0624, 0x0625, 0x0627, 0x0629, 0x062F, 0x0630, 0x0631, 0x0632, 0x0648, 0x0671, 0x0672,
     0x0673, 0x0675, 0x0676, 0x0677, 0x06C0, 0x06CD, 0x06CF, 0x06D2, 0x06D3, 0x06D5, 0x06EE, 0x06EF}
    | set(range(0x0688, 0x069A)) | set(range(0x06C3, 0x06CC)) | {0x0698}
)
_YEH_KAF = frozenset("\u06cc\u06a9")


def _joining(c: str) -> str:
    """`D` joins both sides (a letter of the Arabic script, a ZWJ, the tatweel), `R` joins the letter before
    it only, `T` is transparent (a mark), a ZWNJ is `N`: it breaks the join,
    `N` joins nothing."""
    cp = ord(c)
    if c == "\u200d" or c == "\u0640":
        return "D"
    if c == "\u200c":
        return "N"  # a ZWNJ breaks the join: the letter before it is at the end of its word
    if unicodedata.category(c) in ("Mn", "Me") and (
        0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0x08D3 <= cp <= 0x08FF
    ):
        return "T"
    if not (0x0620 <= cp <= 0x064A or 0x066E <= cp <= 0x06D3 or 0x06FA <= cp <= 0x06FF
            or 0x0750 <= cp <= 0x077F or 0x08A0 <= cp <= 0x08C9) or unicodedata.category(c)[0] != "L":
        return "N"
    return "R" if cp in _RIGHT_JOINING else "D"


def arabic_joining(s: str) -> str:
    """`s` with the Persian yeh and keheh written as the Arabic yeh and kaf at the start and in the middle of
    a word, and the Persian yeh as the alef maksura at its end and alone, where the glyphs agree; no other
    letter changes (law `arabic_joining`)."""
    if not any(c in _YEH_KAF for c in s):
        return s
    out = list(s)
    for i, c in enumerate(s):
        if c not in _YEH_KAF:
            continue
        after = next((s[k] for k in range(i + 1, len(s)) if _joining(s[k]) != "T"), "")
        if after != "" and _joining(after) in ("D", "R"):
            out[i] = "\u064a" if c == "\u06cc" else "\u0643"    # at the start and in the middle
        elif c == "\u06cc":
            out[i] = "\u0649"    # at the end and alone: the dotless yeh
    return "".join(out)


def chillu(s: str) -> str:
    """Legacy chillu sequences -> the atomic chillu letters, before the joiners are dropped."""
    if "\u200c" in s or "\u200d" in s:
        s = _LEGACY_CHILLU.sub(lambda m: _CHILLU[m[1]], s)
    return s


# Checkbox rules. A checked box is one of these glyphs, a tick (read as a yes) or a cross
# (read as a no), or a bracket form; an unchecked box is one of the second set. Every checked box folds to
# the neutral ☒, an unchecked one to ☐; the Text point keeps the tick and the cross apart (`marked`), so a
# gold's yes-mark is not the output's no-mark (✓ and ✗ each equal ☒, and not each other).
_TICKS = "✓✔✅"
_CROSSES = "✗✘✕✖☓❌"
_NEUTRAL = "☑☒🗹■◼⬛▣●◉"
_UNCHECKED_GLYPHS = "☐□▢◻❏❑❒⬜▫◽⬚🔲○◯"
_CHECKED = re.compile(f"[{_TICKS}{_CROSSES}{_NEUTRAL}]")
_TICK_GLYPH = re.compile(f"[{_TICKS}]")
_CROSS_GLYPH = re.compile(f"[{_CROSSES}]")
_UNCHECKED = re.compile(f"[{_UNCHECKED_GLYPHS}]")
# Note: ⊠ (U+22A0) is not here: it is the squared-times operator, and a form that draws a box with it is
# not told from maths typed as text, so it stays as written (deferred; no public test reads it). `\boxtimes`
# and `\boxed{\times}` are boxes: the math reader writes them ☒.
# Note: a √ (U+221A) drawn as a tick is a checked box, but the same glyph is a root: it is a root when an
# operand starts right after it ("√2", "√x", "√(a+b)", "√{x}", "√\alpha", "√-1", "√√2"), or when spaces and
# then a digit, "(", "{" or "\" do ("√ 2"); with nothing, or a word after a space ("√ Distributed ...",
# "（ √ ）"), it is a tick. A block break is no space: "√" alone in a block is a tick.
_TICK = re.compile(r"√(?![\w(\[{\\√.+\-\u2212]|[ \t]+[\d(\[{\\])")
# Note: a bracket box is a bracketed glyph or letter: [x] [X] [v] [V] [*] [ x ] [checked] [✓] [☑] [■];
# [ ] [] [_] [□] [unchecked]. It is code, not a box, when a word character or a closing bracket is glued
# before it (`a[x]`, `f[X]`, `m[i][j]`) or an operator comes before it (`a = []`).
_BRACKET_CHECKED = re.compile(
    rf"\[[ \t\u2029]*(?:[xXvV*]|checked|[{_TICKS}{_CROSSES}{_NEUTRAL}])[ \t\u2029]*\]", re.I)
# (any run of blanks in the brackets: the fold's last step collapses a run to one, which a second fold would
# then read as a box)
_BRACKET_UNCHECKED = re.compile(rf"\[[ \t\u2029]*[_{_UNCHECKED_GLYPHS}]?[ \t\u2029]*\]|\[unchecked\]", re.I)
_CODE_BEFORE = re.compile(r"[\w)\]}]\Z|[=<>+*%&|^~][ \t]*\Z")
# Note: variation selectors (text and emoji presentation, U+FE0E and U+FE0F) are invisible, so ✔️ is ✔.
# Note: Word writes a check box in the Wingdings face as a private-use character (U+F000 + the code):
# the invisible fold would delete it.
_WINGDINGS = str.maketrans({
    "\uf0fe": "☑", "\uf0fd": "☒", "\uf0fc": "✓", "\uf0fb": "✗", "\uf078": "☒",
    "\uf06f": "☐", "\uf0a8": "☐", "\uf071": "☐", "\uf072": "☐",
})
_FOOTNOTE = re.compile(r"\[\^\s*(\w{1,3})\s*\]|\[\s*(\d{1,3})\s*\]")
# a citation Mark may list several numbers or a range (`[12, 13]`, `[3-5]`); read only to
# drop one
_FOOTNOTE_LIST = re.compile(r"\[\^\s*(\w{1,3})\s*\]|\[\s*(\d{1,3}(?:\s*[,;\u2013-]\s*\d{1,3})*)\s*\]")
# Note: ■ and ◼ aren't here; they are checked boxes (_CHECKED).
# Note: a block break (`views.BREAK`) is white space before a bullet, as a space is, but no line start.
_BULLET = re.compile(r"(?m)^([ \t\u2029]*)[•‣◦▪▶∙●](?=\s|$)")
# Note: an ideographic full stop is a dot here (NFKC has made the half-width ｡ one already), though typography
# makes it ASCII only later, so a run of them is a leader as a run of dots is ("目次。。。。5").
# Note: dots and dashes fold as one mixed run ("hospital......-.-"), the other characters each in their
# own run, so a full stop beside a blank stays ("here. ____"). A dash is a leader unless it is a sign:
# before a digit and after a space ("....... -4.8%"); one glued to what precedes it ("-----5") is a leader.
# A dash is any of the dash family that typography later makes "-" (`_DASH`): leaders run before it, so a
# run of ― or − must be named here too, or it would survive as "---" ("Name ――― 5").
_LEADER_DASH = "[-‐-―−]"
# Note: white space may sit inside a run, but not a block break (`views.BREAK`): a run never spans two
# paragraphs, so a text that ends in "_" keeps it beside a paragraph of "__".
_IN_BLOCK_SPACE = r"[^\S\u2029]"
_LEADERS = re.compile(
    rf"(?:(?:[.…·。]|(?<=\S){_LEADER_DASH}|{_LEADER_DASH}(?!\d)){_IN_BLOCK_SPACE}*){{3,}}"
    rf"|(?:_{_IN_BLOCK_SPACE}*){{3,}}|(?:={_IN_BLOCK_SPACE}*){{3,}}|(?:\*{_IN_BLOCK_SPACE}*){{3,}}")
# (space_charged): `...` is content. Dots and dashes are a leader only from 4 units on (`…` counts 3)
# and only at the end of the line or cell, or between text and a following number on that line; mid-text they
# are content. A run of asterisks is a fill line only after a blank or at the start (glued to a word it is
# content: `2.61***`).
# a leader run does not cross a newline: `funny...` and `...` on the next line are two runs of 3,
# content
_IN_LINE_SPACE = r"[^\S\u2029\n]"
_LEADER_RUN = re.compile(rf"(?:(?:[.…·。]|(?<=\S){_LEADER_DASH}|{_LEADER_DASH}(?!\d)){_IN_LINE_SPACE}*)+")
_LEADER_UNDERSCORES = re.compile(rf"(?:_{_IN_BLOCK_SPACE}*){{3,}}")
_LEADER_EQUALS = re.compile(rf"(?:={_IN_BLOCK_SPACE}*){{3,}}")
_STAR_LINE = re.compile(rf"^{_IN_BLOCK_SPACE}*(?:\*{_IN_BLOCK_SPACE}*){{3,}}$")
_NUMBER_AHEAD = re.compile(r"[-+\u2212(]?\s?\d")


def _leader_run_sp(m: re.Match, *, token_before: bool = False) -> str:
    """`token_before`: the stretch follows a token (it does not begin a line), so a dot that opens it is glued
    to that token."""
    run, s = m[0], m.string
    glued = (
        m.start() == 0 and token_before
        or m.start() > 0 and not s[m.start() - 1].isspace() and s[m.start() - 1] != "\u2029"
    )
    if run[0] == "." and len(run) > 1 and run[1].isspace() and glued:
        # law `leader_after_period`: a full stop glued to the word before, then a blank, is the text's own;
        # a leader run only starts after it (`Alpha. ......` is `Alpha.` and a leader, as `Alpha 7. ... 5`)
        return ". " if _leader_run_sp_at(m, run[1:].lstrip(), m.end()) == " " else run
    return _leader_run_sp_at(m, run, m.end())


# ONE leader length (`reading/leaders.py`): a run of leader glyphs (dots, the middle dot, dashes) is a leader
# from this weight on (`…` weighs 3), so `...` and `---` are content and `....` and `----` are layout, in the
# fold, in a cell's content and in a relation's text alike
LEADER_MIN_WEIGHT = leaders.MIN_WEIGHT
leader_weight = leaders.weight


def _leader_run_sp_at(m: re.Match, run: str, end: int) -> str:
    """`run`, a leader candidate ending at `end` in the match's string: a space when it is a leader there."""
    s = m.string
    weight = leader_weight(run)
    rest = s[end:]
    ends = not rest or rest[0] in "\u2029\n" or _NUMBER_AHEAD.match(rest)
    if weight >= LEADER_MIN_WEIGHT and ends:
        return " "
    return run


def _underscore_run_sp(m: re.Match) -> str:
    """A run of 3+ underscores (: never a leader): an identifier's keeps its form, any other is left to
    the reader as bare underscores (a spaced run `_ _ _` closes up), which `chain` reads as ONE token."""
    out = _leader_in_word(m)
    if out != " ":
        return out
    run = m[0].rstrip()
    return "".join(run.split()) + " " * (m.end() > m.start() + len(run))


def leaders_sp(s: str, *, at_start: bool = True) -> str:
    """`_LEADERS` read by the rule above. A stretch that does not begin a line
    (`at_start`
    False: what follows a number the scan took) has no fill run of asterisks at its edge: `2.61***` keeps
    them."""
    s = _LEADER_RUN.sub(lambda m: _leader_run_sp(m, token_before=not at_start), s)
    s = _LEADER_UNDERSCORES.sub(_underscore_run_sp, s)
    s = _LEADER_EQUALS.sub(_leader_in_word, s)
    # a run of three or more asterisks sharing a line with text is content; only a line of nothing
    # but such runs is a thematic break
    return _STAR_LINE.sub(" ", s) if at_start else s


_DASH = re.compile("[‐-―−]")
# Note: ꞌ (saltillo, a glottal stop in Amarasi) and ˈ (IPA primary stress) are typed as an ASCII apostrophe.
_SQUOTE = re.compile("[‘’‚‛ʼ`´′ꞌꞋˈ]")
_DQUOTE = re.compile("[“”„‟«»]")
# Note: TeX writes a double quote as two single quotes (`` and ''), and a page may mix the family's members
# ('’); so the pair is read after the family is one character, and a fold never leaves two in a row.
_TEX_QUOTE = "''"   # a run of three single quotes reads its first two as the double quote
# A spacing accent typed after its letter, as a text layer copies it from TeX ("Cuo´"), which NFKC would split
# into a space and a loose accent.
# Note: ´ between two letters is an apostrophe typed as an accent ("it´s"), not one.
_ACUTE_APOSTROPHE = re.compile("(?<=[^\\W\\d_])´(?=[^\\W\\d_])")
_SPACING_ACCENT = re.compile("(?<=[^\\W\\d_])([´¨˜ˆ˚¸˘ˇ˙˝])")
_COMBINING = {"´": "\u0301", "¨": "\u0308", "˜": "\u0303", "ˆ": "\u0302", "˚": "\u030a", "¸": "\u0327",
              "˘": "\u0306", "ˇ": "\u030c", "˙": "\u0307", "˝": "\u030b"}
_SPACE = re.compile("[\u00a0\u2000-\u200a\u202f\u205f\u3000]")
# Each family of arrow glyphs (double, white, heavy, long, ...) folds to its plain arrow.
_ARROWS = (
    (re.compile("[\u21a0\u21a3\u21a6\u21aa\u21ac\u21b3\u21c0\u21c1\u21c9\u21d2"
                "\u21db\u21dd\u21e2\u21e5\u21e8\u21f0\u21fe\u27a1\u2794\u2798-\u27af"
                "\u27b1-\u27be\u27f6\u27f9\u27fc\u27fe\u2b95\u2b62\u2b6c\u2b72\u2b8a"
                "\u2ba9]"), "\u2192"),
    (re.compile("[\u219e\u21a2\u21a4\u21a9\u21ab\u21b2\u21bc\u21bd\u21c7\u21d0"
                "\u21da\u21dc\u21e0\u21e4\u21e6\u21fd\u27f5\u27f8\u27fb\u27fd"
                "\u2b05\u2b60\u2b6a\u2b70\u2b88]"), "\u2190"),
    (re.compile("[\u219f\u21a5\u21be\u21bf\u21c8\u21d1\u21de\u21e1\u21e7\u21ea"
                "\u2b06\u2b61\u2b6b\u2b71\u2b89]"), "\u2191"),
    (re.compile("[\u21a1\u21a7\u21c2\u21c3\u21ca\u21d3\u21df\u21e3\u21e9\u2b07"
                "\u2b63\u2b6d\u2b73\u2b8b]"), "\u2193"),
)
_WHITESPACE = re.compile(r"\s+")
_SUPERSCRIPT_DIGITS = re.compile("(?<=\\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)")
_VULGAR_FRACTION = re.compile("(?<=\\d)([\u00bc-\u00be\u2150-\u215e\u2189])")
# Note: the full-width forms (，．：；！？（）％＝) are compatibility glyphs of their ASCII marks, as NFKC
# says; the
# the CJK full stop 。 and comma 、 are marks of their own: 。 folds to `.` between two digits, 、 or ､ to `,`
# between two digits when exactly three follow; elsewhere each is its own mark (principle P16).
_CJK_PUNCT = str.maketrans({
    "，": ",", "．": ".", "：": ":", "；": ";", "！": "!", "？": "?", "（": "(", "）": ")",
    "％": "%", "＝": "=",
})
_CJK_DIGIT_PUNCT = re.compile(r"(?<=\d)(?:(。)(?=\d)|[、､﹑](?=\d{3}(?!\d)))")


def cjk_punct(s: str) -> str:
    """`…` as `...`, the full-width compatibility marks as ASCII, and 。 、 as `.` `,` between two digits."""
    s = s.replace("…", "...").translate(_CJK_PUNCT)
    return _CJK_DIGIT_PUNCT.sub(lambda m: "." if m[1] else ",", s)
# \[..\] and \(..\) are the same math as $$..$$ and $..$, written the other LaTeX way.
_BRACKET_MATH = re.compile(r"\\\[([^\u2029]+?)\\\]")    # not across a block
_PAREN_MATH = re.compile(r"\\\(([^\u2029]+?)\\\)")
_OWN_DOLLAR = re.compile(r"(?<!\\)\$")    # an unescaped dollar
_DIGIT = re.compile(r"[0-9]")   # ASCII only; `c in "0123456789"` is also true for ""
_LATEX_RESIDUE = re.compile(r"[_^{}\\]")
# A word broken at a line end: a hyphen (any of its forms), then the line break, or the space a
# writer joined lines with. Not a dash, which can end a line before a lowercase word. A block break
# (`views.BREAK`) is a line break here too: an output that writes one paragraph per printed line
# ("<p>Head-</p><p>quarters</p>") breaks its words there.
_LINE_HYPHEN = re.compile(r"(?<=[^\W\d_])[-\u2010\u2011]\s+([^\W\d_])")
# Note: a leading raised decimal ("·79", "p<·05", "≈·5") folds unless the character before it is a letter,
# a digit or a closing bracket ("A·1", "(a)·1", "x)·2", "太原·2020": there the dot separates or multiplies).
# (a combining mark is part of the letter it ends: `เย้·5`)
_DECIMAL_MIDDOT = regex.compile(r"(?<=\d)[·∙](?=\d)")
# Note: the CJK and half-width middle dots are the same dot as "·" (NFKC would turn ㆍ into a Hangul jamo and
# ･ into ・). Between two digits they are left as they were: in Japanese "3・11" is a separator, not a
# decimal.
# ⋅, the multiplication dot, is left out: "2⋅3" is a product, not 2.3.
_MIDDLE_DOT = re.compile(r"[ㆍ・･‧]")


# Note: U+1FBF (psili) is the elision mark of Ancient Greek (`ὑπ᾿ αὐτὸ`). NFKC would turn it into a blank and
# a loose combining mark, so the blank after a word would be charged as a seam between two letters; it keeps
# its glyph, as a mark of its own beside the word, as an apostrophe is.
_PSILI, _KORONIS = "\u1fbf", "\u1fbd"


# Note: an enclosed numeral is NOT its number (`①` is not `1`, `⑪` is not `11`): the glyph is the page's own
# symbol, and `enclosed` keeps NFKC from folding it. The table is empty on purpose; the
# parenthesized and full-stop forms (`⑴`, `⒈`), which NFKC folds to what they print, still fold.
_NUMERALS: dict[int, str] = {}


def fold_numerals_mapped(s: str, signs: bool = True, forms: bool = False) -> tuple[str, list[int], list[int]]:
    """Each enclosed numeral as its plain number, a number of its own: `Page⑪` is `Page 11`. The blank that
    sets it apart is added only where it touches a letter, a digit, another numeral or a sign (`-①` is not
    a negative number); beside other punctuation or a blank nothing is added
    (`①,` is `1,`), so the fold adds no text. Also, for each character of the result, the index in `s` it
    comes from (a number and its blanks all come from the numeral), and whether it is a blank added
    before (-1) or after (1) the number, or none of these (0). With `signs` false a sign sets nothing
    apart: the reader that takes the number as it stands decides whether the sign is its own (`-①`
    reads as `-1` does). With `forms` the parenthesized and full-stop forms (`⑴`, `⒏`) are
    folded as NFKC folds them, with no blank added (`(1)`, `8.`)."""
    out: list[str] = []
    src: list[int] = []
    pad: list[int] = []
    for i, c in enumerate(s):
        n = _NUMERALS.get(ord(c))
        if n is None and forms and _FORMS[0] <= ord(c) <= _FORMS[1]:
            n = unicodedata.normalize("NFKC", c)
            out.append(n)
            src.extend([i] * len(n))
            seen = False
            for ch in n:
                seen = seen or ch.isdigit()
                pad.append(0 if ch.isdigit() else 1 if seen else -1)
            continue
        if n is None:
            out.append(c)
            src.append(i)
            pad.append(0)
            continue
        before = s[i - 1] if i else ""
        after = s[i + 1] if i + 1 < len(s) else ""
        pad_l = (before.isalnum() and ord(before) not in _NUMERALS) or (
            signs and before != "" and before in "-−+"
        )
        pad_r = after != "" and (after.isalnum() or ord(after) in _NUMERALS)
        piece = (" " if pad_l else "") + n + (" " if pad_r else "")
        out.append(piece)
        src.extend([i] * len(piece))
        pad.extend([-1] * pad_l + [0] * len(n) + [1] * pad_r)
    return "".join(out), src, pad


_FORMS = (0x2474, 0x249B)  # the parenthesized and full-stop numerals, which NFKC folds
_FORMS_RE = re.compile(r"[\u2474-\u249b]")


def has_numeral(s: str, forms: bool = False) -> bool:
    if not _NUMERALS:
        return bool(forms and not s.isascii() and _FORMS_RE.search(s))
    return any(ord(c) in _NUMERALS or (forms and _FORMS[0] <= ord(c) <= _FORMS[1]) for c in s)


def _fold_numerals(s: str) -> str:
    """`fold_numerals_mapped` without the map."""
    if not has_numeral(s):
        return s
    return fold_numerals_mapped(s)[0]


# Note: a Roman numeral glyph (U+2160 to U+217F: `Ⅻ`, `ⅷ`) reads as its letters (`XII`, `viii`) by NFKC,
# by rule (`num-roman`, M700): it draws what the letters draw, unlike a circled numeral; `enclosed` leaves it.
def enclosed(c: str) -> bool:
    """The enclosed alphanumerics NFKC leaves alone U+2460-24FF, U+2776-2793 and U+3251-32BF, the circled
    numerals among them (`①` is not `1`), less the parenthesized and full-stop forms, which fold. The rest of
    the U+3200 block folds (`㋀` is `1月`, `㈀` is `(ᄀ)`)."""
    o = ord(c)
    if o in _NUMERALS or 0x2474 <= o <= 0x249B:
        return False
    return 0x2460 <= o <= 0x24FF or 0x2776 <= o <= 0x2793 or 0x3251 <= o <= 0x32BF


def _capital_ligatures(s: str) -> str:
    """A Latin ligature (ﬀ ﬁ ﬂ ﬃ ﬄ ﬅ ﬆ) inside a word of capitals is its letters in capitals (`OﬃCE` is `OFFICE`,
    not `OffiCE`): a ligature has no case of its own, so it takes the case of the word it is set in."""
    import re
    def word(m):
        w = m.group(0)
        rest = [c for c in w if c.isalpha() and not "\ufb00" <= c <= "\ufb06"]
        if rest and all(c.isupper() for c in rest):
            return "".join(unicodedata.normalize("NFKC", c).upper() if "\ufb00" <= c <= "\ufb06" else c for c in w)
        return w
    return re.sub(r"[^\W\d_]+", word, s)


_ENCLOSED_OR_PSILI_RE = re.compile(
    r"[\u2460-\u2473\u249c-\u24ff\u2776-\u2793\u3251-\u32bf" + re.escape(_PSILI) + "]"
)


def nfkc(s: str) -> str:
    """NFKC, except the enclosed alphanumerics U+2460-24FF, U+2776-2793 and
    U+3251-32BF, which keep their glyph: `⑴` is not `(1)` and `⒈` is not `1.` (the one reading
    everywhere, the reader's own `_enclosed` set)."""
    if s.isascii():
        return s  # NFKC leaves ASCII alone, and no ASCII character is an enclosed alphanumeric
    s = s.replace(_KORONIS, _PSILI)  # one glyph, two code points: the elision mark of Ancient Greek
    if not s.isascii() and any("\ufb00" <= c <= "\ufb06" for c in s):
        s = _capital_ligatures(s)
    if not _ENCLOSED_OR_PSILI_RE.search(s):
        return unicodedata.normalize("NFKC", s)
    out: list[str] = []
    run: list[str] = []
    for c in s:
        if enclosed(c) or c == _PSILI:
            out.append(unicodedata.normalize("NFKC", "".join(run)))
            run = []
            out.append(c)
        else:
            run.append(c)
    out.append(unicodedata.normalize("NFKC", "".join(run)))
    return "".join(out)


def _digit_at(s: str, i: int, step: int) -> bool:
    """Whether the first character from `i` going `step`, skipping invisible format characters (which
    `fold` strips later), is a digit once NFKC has folded it (², ₂, ②, ０)."""
    while 0 <= i < len(s):
        if unicodedata.category(s[i]) != "Cf":
            return unicodedata.normalize("NFKC", s[i]).isdecimal()
        i += step
    return False


def _fold_middle_dot(m: re.Match) -> str:
    s = m.string
    if _digit_at(s, m.start() - 1, -1) and _digit_at(s, m.end(), 1):
        return m[0]
    return "·"
# Note: the wave dash 〜 is kept (R4: it is no tilde). The asterisk operator ∗ is the asterisk: one glyph, both ways (Hunter 12-12:
# the golds taken from PDFs write ∗ where every page prints *), so "∗∗∗" is a leader like "***".
_PRE_NFKC = str.maketrans({"∗": "*"})
# Note: Romanian writes ș and ț with a comma below, but a keyboard or font often gives the cedilla forms ş and
# ţ. The Hebrew gershayim ״ is a mark of its own, not a double quote: it stays as printed (principle P16: the
# fold merges one mark drawn in two forms, never a different character).
_POST_NFKC = str.maketrans({"ş": "ș", "ţ": "ț", "Ş": "Ș", "Ţ": "Ț"})
_WRAP_HYPHEN = re.compile("[-‐‑](?=\\s)")
# Note: one relation or operator, two glyphs: the slanted ≤ ≥ and their double-line forms are ≤ ≥ (so
# `\leqslant` reads as ≤), an n-ary operator is its binary one, and the set relations and triangles fold
# as `equations` folds them. A tilde is one symbol however it is typed: the tilde operator `∼` (U+223C, what
# `\sim` reads as) is the ASCII `~` (the full-width `～` already is, by NFKC); `≈` and `-` are other symbols.
_SYMBOL_ALIASES = str.maketrans({"∼": "~", "♢": "◊", "≦": "≤", "≧": "≥", "⩽": "≤", "⩾": "≥",
                                 "⨀": "⊙", "⨁": "⊕", "⨂": "⊗", "⨄": "⊎", "⨆": "⊔",
                                 "⫅": "⊆", "⫆": "⊇", "⫋": "⊊", "⫌": "⊋", "⊲": "◃", "⊳": "▹",
                                 "⟺": "⇔", "⟷": "↔", "⌅": "⊼"})


# Note: the one Greek letter that is read as a Latin one is the kappa of a biochemical name, inside a word where  # noqa: E501
# ASCII Latin letters are at least half of the letters (`NFκB` is `NFkB`); a mostly Greek word keeps its letters.  # noqa: E501
# Every other Greek letter is Greek, whatever it looks like (`ρ` is not `p`, a Greek capital Nu is not `N`):
# a page that writes one in a Latin word has changed the word.
_GREEK_LOOKALIKE = str.maketrans({"κ": "k"})
_LATIN_WORD = re.compile(r"[^\W\d_]+")


def greek_in_latin(s: str) -> str:
    """The Greek look-alikes of every word whose letters are at least half ASCII Latin read as that letter."""
    if s.isascii():
        return s
    return _LATIN_WORD.sub(lambda m: m[0].translate(_GREEK_LOOKALIKE) if _mostly_latin(m[0]) else m[0], s)


def _mostly_latin(word: str) -> bool:
    """Whether the ASCII Latin letters are at least half of the word's letters: a Latin acronym or code with a
    stray Greek letter (`NFκB`, `κB`), never a Greek word with one Latin letter in it (`Qιοικητικού`)."""
    latin = sum(c.isascii() for c in word)
    return latin > 0 and 2 * latin >= len(word)


def fold(s: str) -> str:
    r"""The canonical form of `s` for comparison.

    It applies these steps, roughly in this order:

        LaTeX spans      $..$ carrying LaTeX markup, one to three letters, or digits -> its text, without
                         the spaces math mode doesn't render ("$c_{\text{MC}}$" -> "cMC", "$U$" -> "U",
                         "$$2 . 5 5$$" -> "2.55")
        line-end hyphens a word broken by a hyphen at a line end -> joined ("develop-\ners" and "develop- ers"
                         -> "developers"), when a lowercase letter follows, or when the letters before the
                         hyphen and the letters after the break are all capitals ("DEVELOP- ERS"); a capital
                         after a word in lower or mixed case keeps it ("Anglo- Saxon"); a block break is a
                         line end
        superscripts     superscript digits after a digit set apart ("1,240¹" -> "1,240 1"), as views.text
                         sets apart a <sup>, so a footnote marker never joins the number it follows
        fractions        a vulgar fraction after a digit set apart ("1½" -> "1 1/2", not "11/2")
        NFKC             compatibility forms -> canonical ("ﬁ" -> "fi"); just before it, ″ ‴ -> ", ∗ -> *, CJK middle dots (not between digits) -> "·", spacing accents
                         after a letter -> combining ones
        invisibles       private-use characters and format characters (Unicode category Cf: zero-width,
                         bidi controls, soft hyphen, word joiner, ...) removed, except the visible
                         number signs that are Cf (Arabic, Syriac, Kaithi: `_VISIBLE_FORMAT`)
        checkboxes       every checked glyph -> ☒, every unchecked glyph -> ☐; so are [x], [checked],
                         [ ] and [unchecked]; so is a "√" with no operand after it ("√ Done", "（ √ ）":
                         a tick), while "√2", "√x", "√(a+b)" and "√ 2" stay roots
        markers          a footnote marker [1] or [^1] -> " 1"; a bullet glyph starting a line -> a space
        leaders          runs of 3+ dots (ideographic full stops too), dashes or underscores -> a space;
                         white space may sit inside a run, but not a block break
        typography       dash, quote (with primes, ꞌ, ˈ), space and arrow families unified, then two single
                         quotes in a row (TeX's `` and '', or a mixed pair '’) -> "; the fraction slash
                         -> "/"; "…" -> "..."; full-width compatibility punctuation -> ASCII; 。 、 -> . ,
                         between two digits; ş ţ -> ș ț
        symbols          a raised dot between digits -> "."; ♢ -> ◊; ≦ ⩽ -> ≤; ≧ ⩾ -> ≥;
                         ⨀ ⨁ ⨂ ⨄ ⨆ -> ⊙ ⊕ ⊗ ⊎ ⊔;
                         ⫅ ⫆ ⫋ ⫌ -> ⊆ ⊇ ⊊ ⊋; ⊲ ⊳ -> ◃ ▹; ⟺ ⟷ -> ⇔ ↔; ⌅ -> ⊼
        case, spacing    lowercased (case kept for an arg with exact_case: `fold_cased`); whitespace
                         collapsed and trimmed

    Case is folded because it isn't what a parse is paid for; digits, letters and their order are.
    """
    return _cased(s).lower()


def unmarked(s: str) -> str:
    """`fold` with each bracketed footnote marker removed rather than read as a spaced number, for a page:
    "Smith[1] and Jones" -> "smith and jones". A marker between two digits stays " 1", so removing it never
    joins two numbers ("12[3] 4")."""
    return _cased(s, drop_footnotes=True).lower()


def unmarked_cased(s: str) -> str:
    """`unmarked` with case kept, as `fold_cased` is to `fold`."""
    return _cased(s, drop_footnotes=True)


def _footnote(m: re.Match, *, drop: bool) -> str:
    s, i, j = m.string, m.start() - 1, m.end()
    while i >= 0 and s[i].isspace():
        i -= 1
    while j < len(s) and s[j].isspace():
        j += 1
    if drop and not (i >= 0 and _DIGIT.match(s, i) and _DIGIT.match(s, j)):
        return " "
    return f" {m[1] or m[2]}"


@functools.lru_cache(maxsize=65536)
def _fold_memo(s: str, keep_blanks: bool) -> str:
    return fold(s)


def fold_cached(s: str) -> str:
    """`fold(s)`, read once per distinct text (it depends on the text and the math blank mode): the fold every
    claim that holds many texts reads (a table's cells, a form's labels)."""
    return _fold_memo(s, KEEP_BLANKS.get())


def fold_cased(s: str) -> str:
    """`fold` without its lowercasing: the same unification of glyphs, spacing, hyphens and markup, with
    case kept, for a test that says its text must come out in the case it was printed (`present`'s
    `exact_case`)."""
    return _cased(s)


def _cased(s: str, *, preserve_dashes: bool = False, preserve_line_hyphens: bool = False,
           drop_footnotes: bool = False, line_mark: str = "", keep_word_underscores: bool = False) -> str:
    """The fold before lowercasing, for inspecting a continuation's original case. `line_mark` is written
    where a line-end hyphen is joined (a `verbatim` reads it either way); `keep_word_underscores` keeps a run
    of underscores between two letters or digits (`foo___bar`) rather than folding it as a leader."""
    # Note: composed first, so a letter written as a base and a combining accent ("e" + U+0301, as a macOS
    # text layer gives it) is one letter to the hyphen rule below, as "é" is.
    # Note: the block breaks `views.text` leaves stay until the leaders are folded, so a leader run never
    # joins two paragraphs; then they are the spaces they were. A line-end hyphen joins across one.
    s = unicodedata.normalize("NFC", _math_to_text(s))
    # Note: only before a lowercase letter, or between two words in capitals, so a line ending "-" before a
    # capital after a word in lower or mixed case ("Anglo- Saxon"), or before a digit, stays.
    if not preserve_line_hyphens:
        s = _LINE_HYPHEN.sub(
            lambda m: line_mark + m[1] if _joins(m.string, m.start(), m.start(1)) else m[0], s)
    s = _SUPERSCRIPT_DIGITS.sub(r" \1", s)
    # Note: NFKC writes "½" as "1⁄2", so "1½" would read "11/2"; a space keeps the whole number apart, as
    # "1 1/2" is written.
    s = _VULGAR_FRACTION.sub(r" \1", s)
    s = invisible(arabic_joining(chillu(nfkc(_primes(s)).translate(_WINGDINGS))))
    s = greek_in_latin(s)
    s = boxes(s)
    # Note: a space before the marker, so "12.3%[1]" isn't read as "12.3%1"; `squeeze` still
    # matches a text layer's "Probiotic1".
    mark = _FOOTNOTE_LIST if drop_footnotes else _FOOTNOTE
    s = mark.sub(functools.partial(_footnote, drop=drop_footnotes), s)
    s = _BULLET.sub(r"\1 ", s)
    s = _LEADERS.sub(_leader_in_word if keep_word_underscores else " ", s).replace(views.BREAK, " ")
    s = typography(s, preserve_dashes=preserve_dashes)
    s = cjk_punct(s)
    s = _DECIMAL_MIDDOT.sub(".", s).translate(_SYMBOL_ALIASES)
    return _WHITESPACE.sub(" ", s).strip()


def _leader_in_word(m: re.Match) -> str:
    """A leader run folds to a space, unless it is underscores alone touching a letter or a digit on either
    side: part of an identifier ("foo___bar", "token____", "____init"), not a line to write on."""
    # Note: a leader run takes the white space after it; the run is the underscores before it, and the white
    # space stays one space.
    run = m[0].rstrip()
    s, i, j = m.string, m.start(), m.start() + len(run)
    touches = (i and _LETTER_OR_DIGIT.match(s, i - 1)) or (j < len(s) and _LETTER_OR_DIGIT.match(s, j))
    return run + " " * (j < m.end()) if touches and set(run) == {"_"} else " "


_LETTER_OR_DIGIT = re.compile(r"[^\W_]")


def _joins(s: str, i: int, j: int) -> bool:
    """Whether a line-end hyphen at `s[i]`, its line broken before the letter at `s[j]`, joins the word: when
    that letter is lowercase, or when the letters before the hyphen and those from `j` are each all capitals
    (a heading in capitals broken across a line, "DEVELOP- ERS"), so a word folds the same in upper case as in
    lower case. A capital after a word in lower or mixed case keeps the hyphen ("Anglo- Saxon")."""
    if s[j].islower():
        return True
    start, end = i, j
    while start > 0 and _in_word(s[start - 1]):
        start -= 1
    while end < len(s) and _in_word(s[end]):
        end += 1
    return s[start:i].isupper() and s[j:end].isupper()


def _in_word(c: str) -> bool:
    """A letter, or a mark that stays on its letter (an accent a precomposed letter does not have)."""
    return c.isalpha() or unicodedata.category(c).startswith("M")


_PLAIN_BOXES = str.maketrans({
    **dict.fromkeys(map(ord, _TICKS + _CROSSES + _NEUTRAL), views.CHECKED),
    **dict.fromkeys(map(ord, _UNCHECKED_GLYPHS), views.UNCHECKED),
})
# the Text reading: a tick glyph stays ✓ and a cross glyph stays ✗, so the chain can tell a yes-mark from a
# no-mark; each is still a checked box, equal to ☒ and to the other forms
TICK, CROSS = "✓", "✗"
_MARKED_BOXES = str.maketrans({
    **_PLAIN_BOXES,
    **dict.fromkeys(map(ord, _TICKS), TICK),
    **dict.fromkeys(map(ord, _CROSSES), CROSS),
})
_ANY_BOX = re.compile(
    rf"[{_TICKS}{_CROSSES}{_NEUTRAL}{_UNCHECKED_GLYPHS}]|{_BRACKET_CHECKED.pattern}|{_BRACKET_UNCHECKED.pattern}",
    re.I)
_LINE_BULLET = re.compile(r"[ \t]*([■◼●])(?=[ \t]*\S)")


def _bullet_boxes(s: str, line_start: bool) -> str:
    """`s` with each ■ ◼ ● that opens a line and has text after it, spaced or glued (`■Measurement`), written
    as •: a bullet, not a box, unless the line holds another box (a form line, `■ Yes ☐ No`). A glyph alone on
    its line stays a box."""
    if not any(c in s for c in "■◼●"):
        return s
    parts = re.split("([\n\u2029])", s)
    for k in range(0, len(parts), 2):
        if k == 0 and not line_start:
            continue
        line = parts[k]
        m = _LINE_BULLET.match(line)
        if m and not _ANY_BOX.search(line, m.end()):
            parts[k] = line[:m.start(1)] + "•" + line[m.end(1):]
    return "".join(parts)


def _bracket_box(m: re.Match, box: str, marked: bool) -> str:
    """A bracket box: code (`a[x]`, `m[i][j]`, `a = []`) when a word character, a closing bracket or an
    operator comes before it."""
    if _CODE_BEFORE.search(m.string[max(0, m.start() - 8):m.start()]):
        return m[0]
    inner = m[0].strip("[] \u2029")
    if marked and len(inner) == 1 and inner in _TICKS:
        return TICK
    if marked and len(inner) == 1 and inner in _CROSSES:
        return CROSS
    return box


def boxes(s: str, *, line_start: bool = True, marked: bool = False) -> str:
    """`s` with every checked box, a glyph or a bracket, as ☒ and every unchecked one as ☐. With `marked`
    (the Text reading of a gold or an output) a tick glyph (✓ ✔ ✅) is ✓ and a cross glyph
    (✗ ✘ ✕ ✖ ☓ ❌) is ✗, each still a checked box. A ■ ◼ ● that opens a line as a bullet is a bullet
    (`line_start`: whether `s` starts a line)."""
    s = _bullet_boxes(s, line_start)
    s = _BRACKET_UNCHECKED.sub(lambda m: _bracket_box(m, views.UNCHECKED, marked), s)
    s = _BRACKET_CHECKED.sub(lambda m: _bracket_box(m, views.CHECKED, marked), s)
    s = _TICK.sub(views.CHECKED, s)
    return s.translate(_MARKED_BOXES if marked else _PLAIN_BOXES)


def _primes(s: str) -> str:
    """The folds that must run before NFKC, which would split ″ ‴ and a spacing accent, turn ㆍ into a
    jamo and ･ into ・, and leave ∗ alone: ″ ‴ as ", ∗ as *, CJK middle dots as "·"."""
    s = s.replace("″", '"').replace("‴", '"').translate(_PRE_NFKC)
    s = _fold_numerals(s)
    s = _MIDDLE_DOT.sub(_fold_middle_dot, s)
    return _SPACING_ACCENT.sub(lambda m: _COMBINING[m[1]], _ACUTE_APOSTROPHE.sub("'", s))


# U+2044 FRACTION SLASH is the `/` of a fraction: the one definition the text fold and the math reader share
FRACTION_SLASH = str.maketrans({"\u2044": "/"})


def typography(s: str, *, preserve_dashes: bool = False) -> str:
    """`s` with its character forms unified (compatibility forms, invisibles, dashes, quotes,
    spaces, arrows) and nothing else: markup such as `**` and case are left alone."""
    s = _INVISIBLE.sub("", _FILLERS.sub("", nfkc(_primes(s)))).translate(FRACTION_SLASH)
    s = invisible(nfkc(_primes(s))).replace("⁄", "/")
    if not preserve_dashes:
        s = _DASH.sub("-", s)
    s = s.translate(_POST_NFKC)
    s = _SQUOTE.sub("'", s).replace(_TEX_QUOTE, '"')
    s = _DQUOTE.sub('"', s)
    s = _SPACE.sub(" ", s)
    for pattern, arrow in _ARROWS:
        s = pattern.sub(arrow, s)
    return s


def squeeze(s: str) -> str:
    """`fold` with every space removed, for text layers that glue a footnote marker to its word
    ("Probiotic1")."""
    return _WHITESPACE.sub("", fold(s))


@functools.lru_cache(maxsize=128)
def continuations(s: str, spaced: bool = False, cased: bool = False) -> tuple[str, frozenset[int]]:
    """Folded, space-free text and positions of optional wrapping hyphens. With `spaced`, the text keeps
    each run of whitespace as one space; the positions still count without them. With `cased` the text
    keeps its case (for `present`'s `exact_case`).

    Inspect original case and hyphen forms before folding them; retain wrapping hyphens so
    the presence matcher can choose either reading, including for Latin compounds.
    """
    keep_case = cased
    text = _cased(s, preserve_dashes=True, preserve_line_hyphens=True)
    optional = set()
    offset, previous = 0, 0
    for match in _WRAP_HYPHEN.finditer(text):
        i = match.start()
        if not _word_end(text, i - 1):
            continue
        j = i + 1
        while j < len(text) and text[j].isspace():
            j += 1
        # Note: optional where fold would join the word (`_joins`), and before an uncased letter too.
        if (j < len(text) and unicodedata.category(text[j]).startswith("L")
                and (not text[j].isupper() and not text[j].istitle() or _joins(text, i, j))):
            # Lowercasing can expand characters. Count intervening segments, not every
            # character in Python or the whole prefix again for each wrapping hyphen.
            offset += len(_WHITESPACE.sub("", text[previous:i] if keep_case else text[previous:i].lower()))
            previous = i
            optional.add(offset)
    folded = _WHITESPACE.sub(" " if spaced else "", _DASH.sub("-", text if keep_case else text.lower()))
    return folded, frozenset(optional)


def _word_end(s: str, i: int) -> bool:
    # A combining mark qualifies only when its cluster has a preceding letter.
    while i >= 0 and unicodedata.category(s[i]).startswith("M"):
        i -= 1
    return i >= 0 and unicodedata.category(s[i]).startswith("L")


_HELD_DOLLAR = "\ue002"    # a dollar that is not a delimiter, for `find`


def read_math(q: views.Seq) -> tuple[views.Seq, list[mathspans.Span], list[mathspans.Span]]:
    """The math of a text view (`views.reading`), read once for the text path and the equation path: the text
    with its `\\(..\\)` replaced by what they read as and `\\[..\\]` written as `$$..$$`; the `\\(..\\)` spans
    in that text (`read` is False for one too long to read, which stays as written); and the
    dollar-delimited spans `mathspans` finds in it. A span of the second list may lie inside one of the
    third."""
    parens: list[mathspans.Span] = []
    held: list[tuple[int, int]] = []
    placed: list[tuple[int, int]] = []    # where each \(..\) is in the text
    apart: list[tuple[int, int]] = []     # where each \(..\) whose body holds no dollar is
    if "\\[" in q.s or "\\(" in q.s:
        # \(..\) and \[..\] are unambiguous math: no price rule; one we can't read stays as $..$.
        q = q.sub(_BRACKET_MATH, lambda m: f"$${m[1]}$$")
        kept: list[tuple[str, str | None, bool]] = []    # each \(..\): body, what it reads as, whether read

        def paren(m: re.Match[str]) -> str:
            t = _display_or_paren(m[0], m[1], inline=True)
            kept.append((m[1], t, t != m[0]))
            return f"${m[1]}$" if t is None else t

        q = q.sub(_PAREN_MATH, paren, placed)
        for (a, b), (body, t, read) in zip(placed, kept, strict=True):
            if not _OWN_DOLLAR.search(body): apart.append((a, b))
            if t is None: held += [(a, b - 1)]
            # Note: a \(..\) the text path leaves as `$..$` (padded plain text) (or prose: that rule is
            # the text path's) is still math to a reader of equations, who is told so by its delimiters.
            if t is not None or body.strip():
                parens.append(mathspans.Span(a, b, body, read, False))
    # Note: the dollars of a \(..\) that is not read are no delimiters of the text around it ("$$..$$" beside
    # "\( x \)" is a display): `find` reads the text with them held.
    chars = list(q.s)
    for a, b in held:
        chars[a] = chars[b] = _HELD_DOLLAR
    fed = "".join(chars) if held else q.s
    # Note: no dollar span holds a \(..\) or part of one (`mathspans`, rule 7), so both paths read it. A
    # "\(" whose "\)" comes only after dollars of the text ("$a$ \( b $c$ d \)") is a stray: the dollars
    # pair as if it were not there.
    found = [x._replace(body=q.s[x.start + (d := 2 if x.display else 1):x.end - d])
             for x in mathspans.find(fed, apart=tuple(apart))]
    if held:
        # Note: each of them is a pair of dollars of its own, read as the page reads its math.
        pads = mathspans.pads_math(q.s)
        for a, b in held:
            found += [x._replace(start=x.start + a, end=x.end + a) for x in mathspans.find(q.s[a:b + 1], pads)
                      if (x.start, x.end) == (0, b + 1 - a)]
        found.sort(key=lambda x: x.start)
    return q, parens, found    # the dollar spans: where they are is `mathspans`' to say


def _math_to_text(s: str) -> str:
    q, _, found = read_math(views.Seq(s))
    s = q.s
    out, i = [], 0
    for span in found:
        if span.display:
            t = _display_or_paren(s[span.start:span.end], span.body, inline=False)
            if t is None or t == s[span.start:span.end]:
                continue
        elif span.read:
            t = _read(span.body)
        else:
            continue
        out += [s[i:span.start], t]
        i = span.end
    return "".join(out) + s[i:]


def _display_or_paren(whole: str, body: str, *, inline: bool) -> str | None:
    """What a `$$..$$`, `\\[..\\]` or `\\(..\\)` becomes: its text; None when it is not math (a form's
    blank, or prose in `\\(..\\)`); or the whole, when it is math too long or too spaced to read. Their
    delimiters say they are math, so there is no currency to tell apart and no pairing to decide."""
    if "__" in body: return None   # a form's blank; LaTeX never writes two underscores in a row
    if mathspans.LETTERS.fullmatch(body.strip()): return body.strip()
    if mathspans.SPACED_DIGITS.fullmatch(body): return mathspans.dense(body)
    # Note: too long or too spaced is still math, just not ours to read; the whole stays text.
    if mathspans.too_long(body):
        return whole
    if inline and mathspans.prose(body):
        return None
    if not mathspans.has_markup(body): return body if body == body.strip() else _padded_plain(body)
    return _read(body)


def _padded_plain(body: str) -> str | None:
    """A `\\(..\\)` span padded with blanks around plain words reads as the words (`\\( abcd \\)` as `abcd`,
    as `\\(abcd\\)` does); a body with a dollar in it is not read."""
    return None if "$" in body else body.strip() or None


_BARE_PERCENT = re.compile(r"(?<!\\)%")
# a crossed box drawn as `\boxed{\times}` is the box `\boxtimes`
_BOXED_CROSS = re.compile(r"\\boxed\s*\{\s*\\times\s*\}")


# a root or a bar over one letter or digit is its glyph: `\\sqrt{x}` `√x`, `\\sqrt[3]{x}` `∛x`, `\\bar{x}` `x̄`
# (U+0304), as a gold writes it; a root of more than one symbol
# keeps its brackets (`√(x+1)`), a bar over more is a bar
_ROOT_OR_BAR = re.compile(
    r"\\sqrt\s*(?:\[\s*([34])\s*\])?\s*(?:\{\s*([^\W_])\s*\}|([^\W_]))(?![^\W_])"
    r"|\\(?:bar|overline)\s*(?:\{\s*([^\W_\d])\s*\}|([^\W_\d]))(?![^\W_])"
)
_ROOTS = {None: "√", "3": "∛", "4": "∜"}


def _root_or_bar(m) -> str:
    if m.group(4) or m.group(5):
        return (m.group(4) or m.group(5)) + "\u0304"
    return _ROOTS[m.group(1)] + (m.group(2) or m.group(3))


# the blanks a span's author wrote are kept: a reading of plain text written as math
KEEP_BLANKS: contextvars.ContextVar[bool] = contextvars.ContextVar("math_keep_blanks", default=False)


def _read(body: str) -> str:
    """A math span's body as the text it renders: letters and plain symbols as written, LaTeX converted."""
    inner = body.strip()
    if mathspans.LETTERS.fullmatch(inner): return inner
    dense = re.sub(r"\s+", " ", inner) if KEEP_BLANKS.get() else mathspans.dense(body)
    if mathspans.SPACED_DIGITS.fullmatch(body): return dense
    if not mathspans.has_markup(body): return inner
    # a percent sign in a span is a percent sign (the page's `\%` was read plain before the span was found),
    # not the start of a TeX comment that would drop the rest of the span
    dense = _BARE_PERCENT.sub(r"\\%", dense)
    dense = _BOXED_CROSS.sub(r"\\boxtimes ", dense)
    dense = _ROOT_OR_BAR.sub(_root_or_bar, dense)
    try:
        t = _latex_converter().latex_to_text(dense, latex_context=_walker_context())
    except Exception:
        # Note: pylatexenc raises on arbitrary malformed LaTeX; the span then compares as written.
        t = body
    return _LATEX_RESIDUE.sub("", t.replace("∘", "°").replace("\\circ", "°"))


@functools.cache
def _latex_converter():
    from pylatexenc import latex2text

    return latex2text.LatexNodes2Text(latex_context=_text_context())


# Note: pylatexenc knows \frac but not \dfrac or \tfrac, so their arguments ran together
# ("\dfrac{1}{2}" read as "12"). In a cell they render as \frac, so they fold as \frac does.
_FRACTION_STYLES = ("dfrac", "tfrac")
_CFRAC_STYLE = "cfrac"


@functools.cache
def _text_context():
    from pylatexenc import latex2text

    db = latex2text.get_default_latex_context_db()
    macros = [latex2text.MacroTextSpec(name, simplify_repl="%s/%s") for name in _FRACTION_STYLES]
    # The optional alignment argument shifts cfrac's numerator and denominator to args 2 and 3.
    macros.append(latex2text.MacroTextSpec(_CFRAC_STYLE, simplify_repl="%(2)s/%(3)s"))
    macros += [latex2text.MacroTextSpec(name, simplify_repl=ch) for name, ch in texsymbols.SYMBOLS.items()]
    macros += [latex2text.MacroTextSpec(name, simplify_repl="%s") for name in texsymbols.TEXT]
    db.add_context_category("opb-fraction-styles", macros=macros, prepend=True)
    return db


@functools.cache
def _walker_context():
    # Note: the walker reads a macro's arguments from its own context, not the text one.
    from pylatexenc import latexwalker
    from pylatexenc.macrospec import MacroSpec

    db = latexwalker.get_default_latex_context_db()
    macros = [MacroSpec(name, "{{") for name in _FRACTION_STYLES]
    # cfrac takes an optional [l] or [r] argument before its numerator and denominator.
    macros.append(MacroSpec(_CFRAC_STYLE, "[{{"))
    macros += [MacroSpec(name, "{") for name in texsymbols.TEXT]
    db.add_context_category("opb-fraction-styles", macros=macros, prepend=True)
    return db
