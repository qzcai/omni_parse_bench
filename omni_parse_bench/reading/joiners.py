# ruff: noqa: E501
"""The joiners ZWNJ (U+200C) and ZWJ (U+200D): dropped where they are invisible, kept where they draw something.

One predicate for every reader (`drop_inert`, used by the Id -> Text fold and by `normalize.fold`). A joiner
is KEPT when it changes how the text is drawn:

* Arabic script: it sits between a letter that can join the next one (Joining_Type D or L) and a letter that
  can join the previous one (D or R), marks (T) skipped: `می‌خواهم` (ZWNJ) is not `میخواهم`;
* Indic scripts: it follows a virama (Indic_Syllabic_Category Virama) and a consonant follows it
  (`ಕ್‌ಷ` is not `ಕ್ಷ`), or it is a ZWJ right after a virama (the legacy chillu `ന്‍`, which the chillu fold
  turns into the atomic `ൻ` before this runs);
* emoji: a ZWJ between two pictographs (a ZWJ sequence).

Anywhere else (the edge of a text, beside a blank or punctuation, between Latin, Cyrillic, Greek, CJK or
Hebrew letters, between scripts) it is inert and dropped. The Unicode properties are the `regex` module's
own tables (no network); they move with that package's Unicode version.
"""

from __future__ import annotations

import regex

ZWNJ, ZWJ = "‌", "‍"
_JOINERS = frozenset((ZWNJ, ZWJ))

_JOINS_NEXT = regex.compile(r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Left_Joining}\p{Joining_Type=Join_Causing}]")
_JOINS_PREV = regex.compile(r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Right_Joining}\p{Joining_Type=Join_Causing}]")
_TRANSPARENT = regex.compile(r"\p{Joining_Type=Transparent}")
_VIRAMA = regex.compile(r"\p{Indic_Syllabic_Category=Virama}")
_CONSONANT = regex.compile(r"[\p{Indic_Syllabic_Category=Consonant}\p{Indic_Syllabic_Category=Consonant_Dead}"
                           r"\p{Indic_Syllabic_Category=Consonant_With_Stacker}]")
_PICTOGRAPH = regex.compile(r"[\p{Extended_Pictographic}\p{Emoji_Modifier}️]")


def _before(s: str, i: int) -> str:
    """The character before `i`, skipping marks of transparent joining and other joiners ('' at the edge)."""
    k = i - 1
    while k >= 0 and (s[k] in _JOINERS or _TRANSPARENT.match(s[k]) and not _VIRAMA.match(s[k])):
        k -= 1
    return s[k] if k >= 0 else ""


def _after(s: str, i: int) -> str:
    k = i + 1
    while k < len(s) and (s[k] in _JOINERS or _TRANSPARENT.match(s[k]) and not _VIRAMA.match(s[k])):
        k += 1
    return s[k] if k < len(s) else ""


def visible(s: str, i: int) -> bool:
    """Whether the joiner at `s[i]` draws something (see the module's rules)."""
    prev, nxt = _before(s, i), _after(s, i)
    if prev and nxt and _JOINS_NEXT.match(prev) and _JOINS_PREV.match(nxt):
        return True
    # (the character just before: a virama is a transparent mark of Arabic joining at most, never skipped)
    direct = s[i - 1] if i else ""
    if direct and _VIRAMA.match(direct) and (s[i] == ZWJ or (nxt and _CONSONANT.match(nxt))):
        return True
    if s[i] == ZWJ and prev and nxt and _PICTOGRAPH.match(prev) and _PICTOGRAPH.match(nxt):
        return True
    return False


def drop_inert(s: str) -> str:
    """`s` without the joiners that draw nothing."""
    if ZWNJ not in s and ZWJ not in s:
        return s
    return "".join(c for i, c in enumerate(s) if c not in _JOINERS or visible(s, i))
