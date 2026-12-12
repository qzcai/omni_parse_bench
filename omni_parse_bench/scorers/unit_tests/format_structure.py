"""Structure tests of the format family: a numbered list keeps its numbers."""
from __future__ import annotations

import re
import unicodedata
from typing import NamedTuple

from bs4 import Comment, Declaration, Doctype, NavigableString, ProcessingInstruction

import html as _html

from omni_parse_bench import chain, tables
from omni_parse_bench.reading import reader

Mark = tuple[bool, str]

# How far into a line an item's text may begin: room for a marker such as `(iii) ` or `[12] `.
MARKER_ROOM = 12
_SKIP = (Comment, Doctype, ProcessingInstruction, Declaration)
LINE_BREAKING = frozenset({"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd",
                           "table", "tr", "td", "th", "pre", "blockquote", "section", "article", "hr",
                           "figure", "figcaption", "caption", "header", "footer"})
_LABEL = r"(?:\d{1,3}|[A-Za-z]|[ivxlcdm]{2,6}|[IVXLCDM]{2,6})"
# A written marker: `1.`, `1)`, `(1)`, `[1]`, `a)`, `a.`, `(a)`, `iv.`; its value is never read.
MARKER = re.compile(rf"\({_LABEL}\)|{_LABEL}[.)]|\[\d{{1,3}}\]")
# A line break inside a block, before a written marker or a bullet: markdown writes a numbered list as one
# paragraph with a newline between the items, and the page draws it as a list of lines.
_ITEM_BREAK = re.compile(rf"\n(?=[ \t]*(?:{MARKER.pattern}|[-*+\u2022\u25cf\u25aa])[ \t])")


class ListMarkers(NamedTuple):
    items: tuple[str, ...]     # the texts of the list's items, without their markers, in reading order


def _soup(html: str):
    return tables._fresh_soup(reader.visible_html(html, hidden=True, alt=False))


def reading(fragment: str, *, gold: bool = False) -> tuple[str, ...]:
    """What a heading or a list item says, read as every text claim reads (the chain's reader and Text fold):
    a word broken at a line end is joined, a footnote mark inside the text is dropped (one that opens it is
    kept: it is a written marker, `[12] `) or, the other reading, kept as text (the gold may write the mark
    as a digit), a short struck run is read both ways. White space is squeezed.
    `fragment` is html, or the gold's plain text with `gold`."""
    tokens = chain.tokens_of_gold(fragment) if gold else chain.tokens_of_output(fragment)
    readings = [tokens]
    if (bare := getattr(tokens, "bare", None)) is not None:
        readings.append(bare)
    out = []
    for toks, keep in [(r, k) for r in readings for k in (False, True)]:
        # the other reading keeps the marks as text, add-only: the gold may write a mark as a digit (`ends 1`)
        parts: list[str] = []
        written = False
        for t in toks:
            if t.cls == "Wrap":
                continue
            if t.cls == "Mark" and written and not keep:
                continue
            if t.cls in ("Space", "Break"):
                parts.append(" ")
                continue
            written = written or t.cls != "Mark"
            # a superscript figure is the digit it stands for, in the reading that keeps the marks as text
            figure = keep and unicodedata.category(t.canon[:1]) == "No"
            parts.append(unicodedata.normalize("NFKC", t.canon) if figure else t.canon)
        out.append(" ".join("".join(parts).split()))
    return tuple(dict.fromkeys(out))


def wants(gold_text: str) -> tuple[str, ...]:
    """The readings of a gold heading or item as `squash`ed strings: any may open the page's line."""
    return tuple(dict.fromkeys(squash(r) for r in reading(gold_text, gold=True)))


def squash(text: str) -> str:
    """A reading as a heading or an item is compared: case folded, no white space."""
    return "".join(text.casefold().split())


def _lines(html: str) -> list[tuple[str | None, str]]:
    """The output's lines in reading order, each with the kind of list (`ol`, `ul`) when it is the first line
    of a list item, else None. A block element or `<br>` ends a line; white space is squeezed."""
    return [(kind, text) for kind, text, _ in _lines_html(html)]


def _lines_html(html: str) -> list[tuple[str | None, str, str]]:
    """`_lines`, each line also with its html (the inline markup it holds), for reading it as a claim does."""
    out: list[tuple[str | None, str, str]] = []
    cur: list[str] = []
    cur_h: list[str] = []
    pending: list[str | None] = [None]

    def flush() -> None:
        s = " ".join("".join(cur).split())
        h = "".join(cur_h) or _html.escape(s, quote=False)
        cur.clear()
        cur_h.clear()
        if s:
            out.append((pending[0], s, h))
            pending[0] = None

    def walk(node, track: bool) -> None:
        for ch in node.children:
            if isinstance(ch, NavigableString):
                if not isinstance(ch, _SKIP):
                    for k, piece in enumerate(_ITEM_BREAK.split(str(ch))):
                        if k:
                            flush()
                        cur.append(piece)
                        if track:
                            cur_h.append(_html.escape(piece, quote=False))
            elif ch.name == "br":
                flush()
            elif ch.name not in ("script", "style"):
                block = ch.name in LINE_BREAKING
                if block:
                    flush()
                if ch.name == "li":
                    parent = ch.find_parent(["ol", "ul"])
                    pending[0] = parent.name if parent else "ul"
                inline = not block and ch.name not in ("html", "body", "head")
                if inline and track:
                    cur_h.append(str(ch))      # an inline element: its markup, once, whole
                walk(ch, track and not inline)
                if block:
                    flush()
                if ch.name == "li":
                    pending[0] = None

    walk(_soup(html), True)
    flush()
    return out


def _opens(prefix: str) -> bool:
    """Whether `prefix`, what stands before an item's text on its line, is no text: nothing, a bullet or other
    symbols, or a written marker."""
    return not any(c.isalnum() for c in prefix) or bool(MARKER.fullmatch(prefix.strip()))


def list_markers(t: ListMarkers, v) -> Mark:
    """Each item is found as a line, in order, and is numbered: the line is an `<li>` of an `<ol>`, or the
    text before the item's own text (within `MARKER_ROOM` characters) is a written marker (`MARKER`). An item
    in a `<ul>` or after a bullet or no marker fails. A marker's value is not read. See
    docs/scoring/list_markers.md."""
    lines = _lines_html(v.html)
    at = 0
    for n, item in enumerate(t.items, 1):
        want = wants(item)
        for k in range(at, len(lines)):
            kind, _, line = lines[k]
            hit, text = next(((i, r) for r in reading(line) for i in range(min(MARKER_ROOM, len(r)) + 1)
                              if _opens(r[:i]) and squash(r[i:]).startswith(want)), (None, ""))
            if hit is not None:
                break
        else:
            return False, f"item {n} {item[:40]!r} is not on a line after the previous item's"
        at = k + 1
        prefix = text[:hit].strip()
        if not (kind == "ol" or (prefix and MARKER.fullmatch(prefix))):
            how = "a bullet list item" if kind == "ul" else f"marked {prefix!r}" if prefix else "unmarked"
            return False, f"item {n} {item[:40]!r} is {how}, not numbered"
    return True, ""
