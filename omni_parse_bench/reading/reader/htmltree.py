"""The reader's HTML tree: parses a page with html5lib, drops what it hides, walks it into the builder,
and serializes it back (visible_html).
"""

from __future__ import annotations

import copy
import functools
import html as _html
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator

import html5lib

from .wraps import _math_source  # noqa: F401
from .builder import _Builder  # noqa: F401
from .records import CODE_TEXT

_DROP_TAGS = frozenset({"script", "style", "template", "noscript", "head", "title"})


_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "li",
        "ul",
        "ol",
        "dl",
        "dt",
        "dd",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "section",
        "article",
        "header",
        "footer",
        "nav",
        "aside",
        "main",
        "blockquote",
        "pre",
        "figure",
        "form",
        "address",
        "details",
        "summary",
        "fieldset",
        "legend",
        "table",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "caption",
        "hr",
        "body",
        "html",
        "center",
        "menu",
        "dir",
        "option",
        "select",
        "textarea",
    }
)


_KIND = {
    "h1": "heading",
    "h2": "heading",
    "h3": "heading",
    "h4": "heading",
    "h5": "heading",
    "h6": "heading",
    "li": "li",
    "figcaption": "caption",
    "caption": "caption",
    "pre": "pre",
    "dt": "text",
    "dd": "text",
}


_MARKUP = {
    "b": "b",
    "strong": "b",
    "i": "i",
    "em": "i",
    "u": "u",
    "ins": "u",
    "s": "s",
    "strike": "s",
    "del": "s",
    "mark": "mark",
    "sup": "sup",
    "sub": "sub",
    "code": "code",
    "tt": "code",
}


_HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!\s*important\s*)?(?=;|$)", re.I
)


_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")


_HINT = re.compile(r"\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|<template|<noscript", re.I)


_ALT_HINT = re.compile(r"<img\b[^<>]*\balt\s*=|!\[", re.I)


_STRAY_LT = re.compile(r"<(?=[A-Za-z][^<>]*(?:<|\Z))")


_OPEN_TITLE = re.compile(r"<title\b[^>]*>", re.I)


_CLOSE_TITLE = re.compile(r"</title", re.I)


def _parse(h: str, stray_lt: bool = False):
    if len(h) >= 7 and h.startswith("<p>") and h.endswith("</p>"):
        body_text = h[3:-4]
        if (
            "<" not in body_text and "&" not in body_text
            and "\r" not in body_text and "\x00" not in body_text
        ):
            root = ET.Element("html")
            ET.SubElement(root, "head")
            body = ET.SubElement(root, "body")
            p = ET.SubElement(body, "p")
            if body_text:
                p.text = body_text
            return root
    if stray_lt:
        h = _STRAY_LT.sub("&lt;", h)  # `x <y then`: a `<` and a letter that no `>` closes is text, not a tag
    root = html5lib.parse(h, treebuilder="etree", namespaceHTMLElements=False, scripting=True)
    for el in root.iter():  # MathML and SVG elements keep a namespace: read by local name
        if isinstance(el.tag, str) and el.tag.startswith("{"):
            el.tag = el.tag.rsplit("}", 1)[1]
    return root


@functools.lru_cache(maxsize=16)
def _parse_readonly(h: str, stray_lt: bool = False):
    """Cached `_parse` for callers that do not mutate the returned tree."""
    return _parse(h, stray_lt)


def _is_hidden(el) -> bool:
    attrs = el.attrib
    if "hidden" in attrs:
        return True
    if el.tag == "input" and attrs.get("type", "").strip().lower() == "hidden":
        return True
    style = attrs.get("style")
    return bool(style and _HIDDEN_STYLE.search(style))


def _walk(root, drop) -> Iterator[tuple[str, object]]:
    """Events ("start", el), ("text", str), ("end", el) of the tree under `root` in document order; an element
    `drop(el)` is true of is skipped with everything in it."""
    if drop(root):
        return
    yield "start", root
    if root.text:
        yield "text", root.text
    stack = [(root, iter(list(root)))]
    while stack:
        el, it = stack[-1]
        for child in it:
            if not isinstance(child.tag, str) or drop(child):
                if child.tail:
                    yield "text", child.tail
                continue
            yield "start", child
            if child.text:
                yield "text", child.text
            stack.append((child, iter(list(child))))
            break
        else:
            stack.pop()
            yield "end", el
            if stack and el.tail:
                yield "text", el.tail


def _aria_box(el) -> str:
    """The box an element with `role=checkbox` or `role=radio` and an `aria-checked` of true or false draws
   : ☒ or ☐; nothing for any other state."""
    if el.attrib.get("role", "").strip().lower() not in ("checkbox", "radio"):
        return ""
    return {"true": "☒", "false": "☐"}.get(el.attrib.get("aria-checked", "").strip().lower(), "")


def _prepare_tree(h: str, rules: frozenset[str]):
    """Structural prep of `read`: the HTML `h` as the reader sees it (an unclosed `<title>` hides nothing),
    its parsed tree with each math element collapsed to its source, and the predicate of hidden elements.
    Returns `(h, root, maths, hidden)`."""
    if "visibility" in rules and "<" in h:
        # G: an unclosed `<title>` hides nothing
        h = _OPEN_TITLE.sub(lambda m: "<div>" if not _CLOSE_TITLE.search(h, m.end()) else m[0], h)
    root = _parse_readonly(h, "stray_lt" in rules)
    if next(root.iter("math"), None) is not None:
        root = copy.deepcopy(root)
    maths: dict[int, str] = {}
    bare: set[int] = set()  # the <math> elements that hold only TeX text
    for el in list(root.iter("math")):  # a math element is its source: its children are not text
        maths[id(el)] = _math_source(el)
        if (
            "space_charged" in rules and len(el) == 0 and el.attrib.get("display") != "block"
            and maths[id(el)] and "$" not in maths[id(el)]
        ):
            # 1350 (B): bare TeX in a <math> element reads like the `$..$` form, inside its line
            bare.add(id(el))
        el.text = None
        for kid in list(el):
            el.remove(kid)
    hidden = (
        (lambda el: el.tag in _DROP_TAGS or _is_hidden(el))
        if "visibility" in rules
        else (lambda el: el.tag in ("script", "style", "head", "title"))
    )
    return h, root, maths, hidden, bare


# Note: a combining stroke overlay (U+0335, U+0336) or low line (U+0332) draws a strikethrough or underline
# on the letter before it, and is no text: the reader reads the plain letters, however the page draws them
# (one form); `format` reads the page's markup and takes the mark from it
_OVERLAY = re.compile("[\u0332\u0335\u0336]")
_STRIKE_OVERLAY = re.compile("[\u0335\u0336]")
_STRUCK = re.compile("([^\u0332\u0335\u0336][\u0332]*[\u0335\u0336][\u0332\u0335\u0336]*)")


# Note: the page read without its struck text (`strike_free`) drops every struck run, however long: a text
# claim reads the page with its struck text and without it (`chain.unstruck`), and a positive claim passes on
# either. A run is the struck elements that touch (only blanks between them) or the struck letters that touch.


_STRUCK_TAGS = frozenset(t for t, m in _MARKUP.items() if m == "s")
# the one struck predicate: the tags `del`, `s`, `strike`, and an inline style whose `text-decoration` or
# `text-decoration-line` holds `line-through` (the strike overlay U+0336 is read on the text, not the element)
STRUCK_STYLE = re.compile(r"text-decoration(?:-line)?\s*:[^;\"'>]*line-through", re.I)


def is_struck(el) -> bool:
    """Whether the element is struck through: a strike tag, or an inline line-through style."""
    if el.tag in _STRUCK_TAGS:
        return True
    style = el.attrib.get("style") if isinstance(el.tag, str) else None
    return bool(style and STRUCK_STYLE.search(style))


def _enumerator(n: int, kind: str) -> str:
    """The number a browser draws for item `n` of an `<ol type=kind>`: `1`, `a`, `A`, `i`, `I`."""
    if kind in ("a", "A") and n > 0:
        out = ""
        while n:
            n, r = divmod(n - 1, 26)
            out = chr(ord(kind) + r) + out
        return out
    if kind in ("i", "I") and 0 < n < 4000:
        out = ""
        for v, sym in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"),
                       (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
            while n >= v:
                out += sym
                n -= v
        return out.upper() if kind == "I" else out
    return str(n)


def _traverse(
    root, hidden, b: _Builder, rules: frozenset[str], maths: dict[int, str], bare: set[int],
) -> None:
    """The visibility traversal of `read`: walks the visible events of `root` in document order and feeds
    the builder `b` text, block/cell/list boundaries, breaks and math, tracking markup, tables and lists."""
    markup: list[frozenset[str]] = [frozenset()]
    cell_stack: list[list[int]] = []  # per open table: [table_id, row, col]
    tables = 0
    lists: list[list] = []  # per open list: [ordered, next number]
    cell_now: list = [None]
    pre = 0
    strike_free = "strike_free" in rules
    overlay_free = "overlay_free" in rules     # only the letters drawn with a strike overlay are dropped
    for event, x in _walk(root, hidden):
        if event == "text":
            # a letter drawn with a strike overlay is struck text (optional in a text claim: `chain.unstruck`)
            pieces = _STRUCK.split(x) if not x.isascii() and _STRIKE_OVERLAY.search(x) else [x]
            for n, piece in enumerate(pieces):
                s = _OVERLAY.sub("", piece) if not piece.isascii() else piece
                if "alt_text_out" not in rules:
                    s = _MD_IMAGE.sub(lambda m: f" {m[1]} ", s)
                elif "![" in s:
                    s = _MD_IMAGE.sub(" ", s)
                struck = bool(n % 2)
                if strike_free and (struck or "s" in markup[-1]) or overlay_free and struck:
                    continue  # the page read without its struck-through text (`chain.unstruck`)
                mark = markup[-1] | {"s"} if struck else markup[-1]
                b.text(s, mark | {CODE_TEXT} if pre else mark, pre=bool(pre))
            continue
        el = x
        tag = el.tag
        if (
            event == "start" and strike_free and "s" in markup[-1]
            and tag in ("img", "input", "math", "checked", "unchecked")
        ):
            # a box, image or formula inside a dropped struck run draws nothing; its end event still pops
            markup.append(markup[-1])
            continue
        if event == "start":
            m = "s" if is_struck(el) else _MARKUP.get(tag)
            markup.append(markup[-1] | {m} if m else markup[-1])
            if tag == "table":
                tables += 1
                cell_stack.append([tables, -1, -1, set()])
                b.begin("text", None)
            elif tag == "tr":
                if cell_stack:
                    cell_stack[-1][1] += 1
                    cell_stack[-1][2] = -1
                b.begin("text", None)
            elif tag in ("td", "th"):
                if cell_stack:
                    st = cell_stack[-1]
                    st[2] += 1
                    while (st[1], st[2]) in st[3]:      # a slot an earlier rowspan holds
                        st[2] += 1
                    cell_now.append((st[0], st[1], st[2]))
                    b.begin("cell", cell_now[-1])
                    cs, rs = (_span(el, k) for k in ("colspan", "rowspan"))
                    if cs > 1 and "row_windows" in rules:
                        # B: a spanning cell is ONE cell: the seam after it is one blank (chain._seams)
                        markup[-1] = markup[-1] | {f"colspan{cs}"}
                    st[3].update((st[1] + dr, st[2] + dc) for dr in range(rs) for dc in range(cs))
                    st[2] += cs - 1
                else:
                    b.begin("text", cell_now[-1])
            elif tag == "br":
                b.line_break()
            elif tag == "wbr":
                pass
            elif tag in ("ol", "ul"):
                lists.append(
                    [
                        tag == "ol",
                        int(el.attrib["start"]) if el.attrib.get("start", "").lstrip("-").isdigit() else 1,
                        el.attrib.get("type", "1"),
                    ]
                )
                b.begin("text", cell_now[-1])
            elif tag == "li":
                b.begin("li", cell_now[-1])
                if lists and lists[-1][0]:
                    if (value := el.attrib.get("value", "").strip()).lstrip("-").isdigit():
                        lists[-1][1] = int(value)
                    # Note: law `ol_enumerators`: the number a browser draws is printed text, read as a
                    # footnote mark is: a gold that writes it must find it, a gold that does not is free of it
                    b.text(f"{_enumerator(lists[-1][1], lists[-1][2])}. ", markup[-1] | {"enumerator"})
                    lists[-1][1] += 1
            elif tag in _BLOCK_TAGS or tag in ("figcaption",):
                b.begin(_KIND.get(tag, "text"), cell_now[-1])
                if tag == "pre":
                    pre += 1
            elif tag == "img":
                if "alt_text_out" not in rules and (alt := el.attrib.get("alt")):
                    # the alt text is read as page text is: a letter drawn with a strike overlay is struck
                    # optional (`strike_free` drops it, the overlays are no text)
                    text = f" {alt} "
                    drawn = not text.isascii() and _STRIKE_OVERLAY.search(text)
                    pieces = _STRUCK.split(text) if drawn else [text]
                    for n, piece in enumerate(pieces):
                        struck = bool(n % 2)
                        if strike_free and (struck or "s" in markup[-1]):
                            continue
                        plain = _OVERLAY.sub("", piece) if not piece.isascii() else piece
                        b.text(plain, markup[-1] | {"s"} if struck else markup[-1])
                else:
                    b.text(" ", markup[-1])
            elif tag == "input":
                typ = el.attrib.get("type", "").strip().lower()
                if typ in ("checkbox", "radio"):
                    b.text(f" {'☒' if 'checked' in el.attrib else '☐'} ", markup[-1])
                elif (v := el.attrib.get("value")) is not None and typ not in ("hidden",):
                    b.text(f" {v} ", markup[-1])
            elif tag in ("checked", "unchecked"):
                b.text(f" {'☒' if tag == 'checked' else '☐'} ", markup[-1])
            elif tag == "math" and id(el) in bare:
                b.text(f"${maths[id(el)]}$", markup[-1])
            elif tag == "math":
                b.math(maths[id(el)], el.attrib.get("display") == "block", markup[-1])
            if tag != "input" and (box := _aria_box(el)):
                b.text(f" {box} ", markup[-1])
            continue
        # end
        markup.pop()
        if tag in ("td", "th"):
            if cell_stack:
                cell_now.pop() if len(cell_now) > 1 else None
            b.begin("text", cell_now[-1])
        elif tag == "table":
            if cell_stack:
                cell_stack.pop()
            b.begin("text", cell_now[-1])
        elif tag in ("ol", "ul"):
            if lists:
                lists.pop()
            b.begin("text", cell_now[-1])
        elif tag in _BLOCK_TAGS or tag in ("figcaption", "li", "tr"):
            if tag == "pre" and pre:
                pre -= 1
            b.begin("text", cell_now[-1])


def _span(el, name: str) -> int:
    v = el.attrib.get(name, "1").strip()
    return min(int(v), 1000) if v.isdigit() and int(v) > 0 else 1


# Note: a CDATA section, like any other `<![`, is a bogus comment in an HTML body, which ends at the first ">"
# and is hidden; in svg or math a CDATA section is a section, and its text is text.
_CDATA = re.compile(r"<!\[")


_FOREIGN = re.compile(r"<(svg|math)\b.*?</\1\s*>", re.I | re.S)


_CDATA_SECTION = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)


_CDATA_BODY = re.compile(r"<!\[[^>]*>")


def has_cdata(h: str) -> bool:
    """Whether `h` holds a `<![`: a CDATA section, or a conditional comment such as `<![if !IE]>`."""
    return bool(_CDATA.search(h))


def hide_cdata(h: str) -> str:
    """`h` with each `<![` bogus comment of an HTML body (CDATA among them) taken out, and each CDATA section
    in svg or math written as its text, as the HTML5 parser reads them; the rest of the page as it was."""
    h = _FOREIGN.sub(lambda m: _CDATA_SECTION.sub(lambda c: _html.escape(c[1], quote=False), m[0]), h)
    return _CDATA_BODY.sub("", h)


@functools.lru_cache(maxsize=256)
def visible_html(h: str, *, hidden: bool = True, alt: bool = True) -> str:
    """`h` as HTML with the text a page hides taken out (`hidden`) and image alt text taken out (`alt`);
    unchanged when it holds none. `views.html` calls it with both on: CDATA, a `hidden` attribute,
    `display:none` or `visibility:hidden` styles, `<template>` and `<noscript>`, and every image's alt text
    (an `alt` attribute or a markdown image), are gone before any text view is read."""
    if hidden and has_cdata(h):
        h = hide_cdata(h)
    wants_hidden = hidden and _HINT.search(h)
    wants_alt = alt and _ALT_HINT.search(h)
    if not (wants_hidden or wants_alt):
        return h
    root = _parse(h)
    changed = False
    if wants_hidden:
        for parent in list(root.iter()):
            for child in list(parent):
                if (
                    isinstance(child.tag, str)
                    and child.tag in ("template", "noscript")
                    or (isinstance(child.tag, str) and _is_hidden(child))
                ):
                    _remove(parent, child)
                    changed = True
    if wants_alt:
        for el in root.iter("img"):
            if "alt" in el.attrib:
                del el.attrib["alt"]
                changed = True
    out = h
    if changed or ("![" in h):
        body = root.find("body")
        out = _serialize(body if body is not None else root)
    if alt and "![" in out:
        out = _MD_IMAGE.sub(" ", out)
    return out


def _remove(parent, child) -> None:
    """Takes `child` out of `parent`, keeping the text that follows it."""
    tail = child.tail or ""
    kids = list(parent)
    i = kids.index(child)
    if i:
        kids[i - 1].tail = (kids[i - 1].tail or "") + tail
    else:
        parent.text = (parent.text or "") + tail
    parent.remove(child)


@functools.lru_cache(maxsize=1)
def _walker_class():
    """html5lib's etree tree walker, with the step up to a parent read from the keys the walk already holds:
    its own `getParentNode` looks the parent up in its parent's children twice (`count`, `index`), which costs
    the number of siblings at every step, so an element with n children costs n squared."""
    from html5lib.treewalkers import etree as etree_walker
    from xml.etree import ElementTree

    tree_walker = etree_walker.getETreeModule(ElementTree).TreeWalker

    class Walker(tree_walker):
        def __init__(self, tree):
            super().__init__(tree)
            self._keys: dict[int, int] = {}

        def _note(self, node):
            if isinstance(node, tuple) and node[3] is None:
                self._keys[id(node[0])] = node[1]
            return node

        def getFirstChild(self, node):
            return self._note(super().getFirstChild(node))

        def getNextSibling(self, node):
            return self._note(super().getNextSibling(node))

        def getParentNode(self, node):
            if isinstance(node, tuple) and node[3] != "text":
                parents = node[2]
                parent = parents[-1]
                if len(parents) > 1:
                    parents.pop()
                    return parent, self._keys[id(parent)], parents, None
            return super().getParentNode(node)

    return Walker


_FORMULA_OPERATOR = re.compile(r"\s*[+\-\u2212\u00b1=<>]\s*$"), re.compile(r"^\s*[+\-\u2212\u00b1=<>]\s*")


def _drop_operator(parent, el, side: str) -> None:
    """The operator right before (`before`) or after (`after`) the struck `el` of `parent`, removed."""
    kids = list(parent)
    n = kids.index(el)
    if side == "before":
        if n == 0:
            parent.text = _FORMULA_OPERATOR[0].sub("", parent.text or "") or None
        else:
            kids[n - 1].tail = _FORMULA_OPERATOR[0].sub("", kids[n - 1].tail or "") or None
    else:
        el.tail = _FORMULA_OPERATOR[1].sub("", el.tail or "") or None


def strike_free_html(h: str, beside: str | None = None) -> str | None:
    """The page's HTML without its struck text, removed on the parsed tree: the content of every struck
    element (`<s>`, `<strike>`, `<del>`, a `line-through` style, however deep it nests) and every letter
    drawn with a strike overlay. The elements stay, so a table keeps every cell (a struck one is empty).
    None when nothing is struck. `beside` is `"before"` or `"after"`: the operator of a formula written right
    before (or after) a struck element goes with it (`a+<del>b</del>+c` is `a+c`)."""
    root = _parse(h)
    changed = False

    struck = is_struck

    def bare(text: str | None) -> str | None:
        nonlocal changed
        if text and not text.isascii() and _STRIKE_OVERLAY.search(text):
            changed = True
            return "".join(p for n, p in enumerate(_STRUCK.split(text)) if not n % 2)
        return text

    stack = [(root, None)]
    while stack:     # (a loop, not a recursion: a page may nest thousands deep)
        el, parent = stack.pop()
        if struck(el):
            if len(el) or el.text:
                changed = True
            if beside and parent is not None:
                _drop_operator(parent, el, beside)
            for child in list(el):
                el.remove(child)
            el.text = None
            continue
        el.text = bare(el.text)
        for child in el:
            child.tail = bare(child.tail)
            stack.append((child, el))

    return _serialize(root) if changed else None


def _serialize(el) -> str:
    from html5lib.serializer import HTMLSerializer

    walker = _walker_class()(el)
    ser = HTMLSerializer(
        omit_optional_tags=False,
        quote_attr_values="always",
        minimize_boolean_attributes=False,
        use_trailing_solidus=False,
        escape_lt_in_attrs=True,
        resolve_entities=False,
        strip_whitespace=False,
    )
    s = "".join(ser.serialize(walker))
    return re.sub(r"^<body[^>]*>|</body>$", "", s)
