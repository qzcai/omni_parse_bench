# ruff: noqa: E501
"""The source lint of docs/scoring/principles.md: AST rules over the package (and its tests) that keep the
scorer's principles from slipping. The gold lint (`omni_parse_bench/scorers/unit_tests/lint.py`) checks the gold;
this checks the code. A rule takes sources (`{path: text}`, paths relative to `omni_parse_bench/`) and gives
`Hit`s; `tests/package/test_principles.py` runs each on a planted violation and on the real tree.

Two rules are ratchets: the tree already holds second definitions and normalizers outside their home, and those
are pinned in `DEBT` by count per (rule, concept, file). A count above its pin is a hit; a count below it is a
hit too (the pin must be lowered), so the debt can only shrink.
"""
from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import NamedTuple

PKG = Path(__file__).resolve().parents[2] / "omni_parse_bench"


class Hit(NamedTuple):
    rule: str
    path: str
    line: int
    what: str


# ---------------------------------------------------------------------------------------- the concepts of P2
# concept -> (home: the reader, `reading/` (struck: `reading/reader/htmltree.py`, leader: `reading/normalize.py`,
# mark: `reading/views.py`, wrap: `reading/reader/wraps.py`, comb: `reading/reader/combs.py`, look-alike:
# `reading/fold.py`) - the rule names the package, the docs the module; path prefixes, names that define it, strings that spell it). A definition is a function,
# class or assignment whose name matches; or a string constant that contains one of the spellings.
CONCEPTS: dict[str, tuple[tuple[str, ...], re.Pattern, tuple[str, ...]]] = {
    "struck": (("reading/",), re.compile(r"(?i)struck|strike"),
               ("̵", "̶", "line-through", "s|strike|del")),
    "leader": (("reading/",), re.compile(r"(?i)leader"), ()),
    "mark": (("reading/",), re.compile(r"(?i)footnote"), ("†‡", "‡§")),
    "wrap": (("reading/",), re.compile(r"(?i)wrap|line_?end_?hyphen"), ()),
    "comb": (("reading/",), re.compile(r"(?i)comb(?!ining)"), ()),
    "dash": (("reading/", "chain/"), re.compile(r"(?i)dash|hyphen(?!ated)"), ("\u2010\u2011", "\u2013\u2014", "\u2012", "\u2212")),
    "math-span": (("reading/", "chain/", "math/mathspans.py"), re.compile(r"(?i)math_?span|_MATH\b|math_?delim"), ("$$", "\\(", "\\[")),
    "look-alike": (("reading/",), re.compile(r"(?i)look_?alike|aliases"), ()),
}
# the files the rules read: the scoring code, never the harness (providers) nor the cli
SCORING = ("reading/", "chain/", "math/", "tables/", "scorers/")
# text normalizers belong to the reader and the chain
NORMALIZER_HOMES = ("reading/", "chain/")
NORMALIZER_SCOPE = ("math/", "tables/", "scorers/")
_NORMALIZERS = {"casefold", "lower", "upper", "swapcase", "translate", "maketrans"}
# a name that is the cap of a concept (a threshold), and the constants it may be written as
_CAP_NAME = re.compile(r"(?i)(struck|strike|leader|mark|wrap|comb)\w*(max|min|chars|words|run|len|width|cap)"
                       r"|(max|min|chars|words|run|len|width|cap)\w*(struck|strike|leader|mark|wrap|comb)")


def _in(path: str, prefixes: Iterable[str]) -> bool:
    return any(path.startswith(p) for p in prefixes)


def _names(node: ast.AST) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return [t.id for t in targets if isinstance(t, ast.Name)]
    return []


def _strings(node: ast.AST) -> Iterable[str]:
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            yield n.value


def _tree(path: str, text: str) -> ast.AST | None:
    try:
        return ast.parse(text, filename=path)
    except SyntaxError:
        return None


# ------------------------------------------------------------------------------------------ predicate-home
def predicate_home(sources: Mapping[str, str]) -> list[Hit]:
    """A single-concept predicate defined outside its home module: a function, class or name for the concept, or
    a regex or set spelling it, in a scoring module that is not the concept's home."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if not _in(path, SCORING) or (tree := _tree(path, text)) is None:
            continue
        for concept, (homes, name_re, spellings) in CONCEPTS.items():
            if _in(path, homes):
                continue
            for node in ast.walk(tree):
                if not _names(node) and not isinstance(node, (ast.Assign, ast.AnnAssign)):
                    continue
                if any(h.line == getattr(node, "lineno", -1) and h.path == path for h in hits):
                    continue      # one hit per definition, for the first concept it belongs to
                if any(name_re.search(n) for n in _names(node)):
                    hits.append(Hit("predicate-home", path, node.lineno, f"{concept}: {_names(node)[0]}"))
                elif spellings and isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                    if any(s in v for v in _strings(node.value) for s in spellings):
                        hits.append(Hit("predicate-home", path, node.lineno, f"{concept}: {_names(node)[0]}"))
    return hits


# ---------------------------------------------------------------------------------------- normalizer-home
def normalizer_home(sources: Mapping[str, str]) -> list[Hit]:
    """A text normalizer (`casefold`, `lower`, `upper`, `swapcase`, `translate`, `maketrans`,
    `unicodedata.normalize`) in scoring code that is not the reader or the chain."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if not _in(path, NORMALIZER_SCOPE) or _in(path, NORMALIZER_HOMES) or (tree := _tree(path, text)) is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and re.match(r"_?(fold|casefold|normali[sz]e)\w*$", node.name):
                hits.append(Hit("normalizer-home", path, node.lineno, f"def {node.name}"))      # a local fold
                continue
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            if name in _NORMALIZERS or (name == "normalize" and "unicodedata" in ast.unparse(f)) \
                    or (isinstance(f, ast.Name) and f.id == "normalize"):
                hits.append(Hit("normalizer-home", path, node.lineno, name))
    return hits


# ---------------------------------------------------------------------------------------- numeric-normalizer
_SEPARATORS = {",", ".", "\u00a0", "\u202f", "\u2009"}


def numeric_normalizer(sources: Mapping[str, str]) -> list[Hit]:
    """A numeric normalizer in scoring code outside the reader and the chain: `float(`, `Decimal(`, or a
    `.replace` that strips a digit separator, which would make `1,000` equal `1000` (P22)."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if not _in(path, NORMALIZER_SCOPE) or _in(path, NORMALIZER_HOMES) or (tree := _tree(path, text)) is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if isinstance(f, ast.Name) and f.id in ("float", "Decimal") or (
                    isinstance(f, ast.Attribute) and f.attr == "Decimal"):
                hits.append(Hit("numeric-normalizer", path, node.lineno, ast.unparse(f)))
            elif isinstance(f, ast.Attribute) and f.attr == "replace" and node.args and isinstance(
                    node.args[0], ast.Constant) and node.args[0].value in _SEPARATORS:
                hits.append(Hit("numeric-normalizer", path, node.lineno, "replace of a separator"))
    return hits


# ---------------------------------------------------------------------------------------- named-threshold
def _bare_int(n: ast.AST) -> bool:
    return isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool) and n.value > 1


def named_threshold(sources: Mapping[str, str]) -> list[Hit]:
    """A cap of a concept of P2 that is not a named constant in the concept's home module: a constant named for
    the cap (`_MARK_CHARS`) assigned outside the home, or a comparison of something named for the concept with a
    bare integer outside the home."""
    hits: list[Hit] = []
    homes = ["reading/"]      # the caps live in the reader
    for path, text in sources.items():
        if not _in(path, SCORING) or _in(path, homes) or (tree := _tree(path, text)) is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and _bare_int(node.value):
                for n in _names(node):
                    if _CAP_NAME.search(n):
                        hits.append(Hit("named-threshold", path, node.lineno, f"{n} defined outside its home"))
            if isinstance(node, ast.Compare):
                sides = [node.left, *node.comparators]
                if any(_bare_int(s) for s in sides) and any(
                        _CAP_NAME.search(n.id if isinstance(n, ast.Name) else n.attr)
                        for s in sides for n in ast.walk(s) if isinstance(n, (ast.Name, ast.Attribute))):
                    hits.append(Hit("named-threshold", path, node.lineno, "a bare integer against a concept cap"))
    return hits


# ------------------------------------------------------------------------------------------ the ratchets
def counts(hits: Iterable[Hit]) -> Counter:
    return Counter((h.rule, h.path, h.what.split(":")[0] if h.rule == "predicate-home" else "") for h in hits)


def ratchet(hits: Iterable[Hit], debt: Mapping[tuple[str, str, str], int]) -> list[str]:
    """The ways the tree differs from the pinned debt: a count above its pin (a new violation), or below it
    (the pin must be lowered: the debt only shrinks)."""
    now = counts(hits)
    out = []
    for key in sorted(set(now) | set(debt)):
        if now.get(key, 0) > debt.get(key, 0):
            out.append(f"{key}: {now[key]} found, {debt.get(key, 0)} pinned: a new violation")
        elif now.get(key, 0) < debt.get(key, 0):
            out.append(f"{key}: {now.get(key, 0)} found, {debt[key]} pinned: lower the pin in DEBT")
    return out


# ----------------------------------------------------------------------------- off-chain-without-reason
CHAIN_POINTS = ("Id", "Text", "Cased", "Words")


def off_chain_without_reason(rows: Iterable, off_chain: Mapping[str, str], reasons: Iterable[str]) -> list[Hit]:
    """A schema row whose point is off the chain and has no reason from the fixed list, or one that has a
    reason and is on the chain, or a reason for a row that does not exist."""
    reasons, hits, names = set(reasons), [], set()
    for r in rows:
        names.add(r.name)
        on_chain = r.point.startswith(CHAIN_POINTS)
        if not on_chain and off_chain.get(r.name) not in reasons:
            hits.append(Hit("off-chain-without-reason", "schema.py", 0, f"{r.name}: off the chain, no listed reason"))
        if on_chain and r.name in off_chain:
            hits.append(Hit("off-chain-without-reason", "schema.py", 0, f"{r.name}: on the chain, has a reason"))
    hits += [Hit("off-chain-without-reason", "schema.py", 0, f"{n}: no such row") for n in set(off_chain) - names]
    return hits


# ----------------------------------------------------------------------------------- case-without-relation
def case_without_relation(labels: Iterable[str], baseline: Iterable[str], cross: Mapping[str, Iterable[str]]) -> list[Hit]:
    """A case row written after the pinned baseline that no relation of `relation_cases.json` covers: a
    behaviour change needs a case and a relation."""
    covered = {c for v in cross.values() for c in v}
    known = set(baseline)
    return [Hit("case-without-relation", "docs/scoring", 0, c) for c in sorted(set(labels))
            if c not in known and c not in covered]


# --------------------------------------------------------------------------------- monotone-relations-hold
MONOTONE = ("M3", "M25b", "M313")


def monotone_relations_hold(deviations: Mapping[str, object], certificate: str) -> list[Hit]:
    """A monotonicity relation that is a known deviation, or is not stated in the certificate."""
    hits = [Hit("monotone-relations-hold", "known_deviations.json", 0, f"{m}: listed as a deviation")
            for m in MONOTONE if m in deviations]
    hits += [Hit("monotone-relations-hold", "CERTIFICATE.md", 0, f"{m}: not in the certificate")
             for m in MONOTONE if not re.search(rf"^\| {m} \|", certificate, re.M)]
    return hits


# ------------------------------------------------------------------------------------- skip-without-reason
def skip_without_reason(sources: Mapping[str, str]) -> list[Hit]:
    """`pytest.mark.skip`, `skipif`, `xfail` with no reason, or `pytest.skip()` with no message, in a test."""
    hits: list[Hit] = []
    for path, text in sources.items():
        if (tree := _tree(path, text)) is None:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for d in node.decorator_list:      # a bare `@pytest.mark.skip` has no reason either
                    if not isinstance(d, ast.Call) and ast.unparse(d).endswith(("mark.skip", "mark.xfail")):
                        hits.append(Hit("skip-without-reason", path, d.lineno, ast.unparse(d)))
            if not isinstance(node, ast.Call):
                continue
            f = ast.unparse(node.func)
            has_reason = any(k.arg == "reason" for k in node.keywords)
            if f.endswith("mark.skip") or f.endswith("mark.xfail"):
                if not has_reason:
                    hits.append(Hit("skip-without-reason", path, node.lineno, f))
            elif f.endswith("mark.skipif"):
                if not has_reason and len(node.args) < 2:
                    hits.append(Hit("skip-without-reason", path, node.lineno, f))
            elif f in ("pytest.skip", "pytest.xfail") and not node.args and not node.keywords:
                hits.append(Hit("skip-without-reason", path, node.lineno, f))
    return hits


# The debt the tree holds on 2026-12-12 (887fb330), pinned by (rule, file, concept). It can only shrink: a count
# above its pin is a new violation, a count below it must be lowered here. Owners of the struck and leader
# predicates: 1212-sonnet-strike; the `#` mark and all-caps case: 1212-sonnet-unif.
DEBT: dict[tuple[str, str, str], int] = {
    ('named-threshold', 'chain/cell_build/spacing.py', ''): 1,
    ('named-threshold', 'scorers/unit_tests/headings.py', ''): 1,
    ('named-threshold', 'scorers/unit_tests/verbatim.py', ''): 1,
    ('normalizer-home', 'math/equations.py', ''): 18,
    ('normalizer-home', 'math/marks.py', ''): 10,
    ('normalizer-home', 'math/mathread.py', ''): 4,
    ('normalizer-home', 'math/quantity.py', ''): 6,
    ('normalizer-home', 'scorers/unit_tests/blank_fields.py', ''): 4,
    ('normalizer-home', 'scorers/unit_tests/degenerate.py', ''): 1,
    ('normalizer-home', 'scorers/unit_tests/lint.py', ''): 2,
    ('normalizer-home', 'scorers/unit_tests/no_invented.py', ''): 1,
    ('normalizer-home', 'scorers/unit_tests/repeat.py', ''): 3,
    ('normalizer-home', 'scorers/unit_tests/table_cells.py', ''): 4,
    ('normalizer-home', 'scorers/unit_tests/tests.py', ''): 2,
    ('normalizer-home', 'scorers/unit_tests/verbatim.py', ''): 5,
    ('normalizer-home', 'tables/__init__.py', ''): 1,
    ('numeric-normalizer', 'math/equations.py', ''): 1,
    ('numeric-normalizer', 'scorers/unit_tests/numbers.py', ''): 1,
    ('numeric-normalizer', 'scorers/unit_tests/table_cells.py', ''): 2,
    ('numeric-normalizer', 'scorers/unit_tests/tests.py', ''): 2,
    ('numeric-normalizer', 'scorers/unit_tests/unit_tests.py', ''): 1,
    ('predicate-home', 'chain/__init__.py', 'leader'): 6,
    ('predicate-home', 'chain/__init__.py', 'struck'): 5,
    ('predicate-home', 'chain/cell_build/spacing.py', 'mark'): 1,
    ('predicate-home', 'chain/cell_build/spacing.py', 'wrap'): 5,
    ('predicate-home', 'chain/cell_build/words.py', 'wrap'): 1,
    ('predicate-home', 'chain/equiv.py', 'mark'): 1,
    ('predicate-home', 'math/equations.py', 'dash'): 2,
    ('predicate-home', 'math/equations.py', 'look-alike'): 1,
    ('predicate-home', 'math/equations.py', 'math-span'): 12,
    ('predicate-home', 'math/equations.py', 'wrap'): 2,
    ('predicate-home', 'math/marks.py', 'mark'): 1,
    ('predicate-home', 'math/marks.py', 'math-span'): 3,
    ('predicate-home', 'math/marks.py', 'struck'): 1,
    ('predicate-home', 'math/marks.py', 'wrap'): 1,
    ('predicate-home', 'math/mathread.py', 'math-span'): 8,
    ('predicate-home', 'math/quantity.py', 'dash'): 1,
    ('predicate-home', 'math/quantity.py', 'wrap'): 1,
    ('predicate-home', 'scorers/unit_tests/blank_fields.py', 'math-span'): 1,
    ('predicate-home', 'scorers/unit_tests/figure.py', 'math-span'): 1,
    ('predicate-home', 'scorers/unit_tests/format_structure.py', 'math-span'): 3,
    ('predicate-home', 'scorers/unit_tests/headings.py', 'comb'): 1,
    ('predicate-home', 'scorers/unit_tests/lint.py', 'math-span'): 3,
    ('predicate-home', 'scorers/unit_tests/no_excess.py', 'math-span'): 1,
    ('predicate-home', 'scorers/unit_tests/no_invented.py', 'math-span'): 1,
    ('predicate-home', 'scorers/unit_tests/numbers.py', 'dash'): 1,
    ('predicate-home', 'scorers/unit_tests/repeat.py', 'dash'): 1,
    ('predicate-home', 'scorers/unit_tests/repeat.py', 'math-span'): 1,
    ('predicate-home', 'scorers/unit_tests/repeat.py', 'struck'): 1,
    ('predicate-home', 'scorers/unit_tests/table_cells.py', 'leader'): 2,
    ('predicate-home', 'scorers/unit_tests/table_cells.py', 'mark'): 1,
    ('predicate-home', 'scorers/unit_tests/table_cells.py', 'math-span'): 2,
    ('predicate-home', 'scorers/unit_tests/table_cells.py', 'struck'): 5,
    ('predicate-home', 'scorers/unit_tests/text_claims.py', 'dash'): 1,
    ('predicate-home', 'scorers/unit_tests/text_claims.py', 'math-span'): 2,
    ('predicate-home', 'scorers/unit_tests/verbatim.py', 'wrap'): 5,
    ('predicate-home', 'tables/__init__.py', 'dash'): 1,
    ('predicate-home', 'tables/__init__.py', 'wrap'): 3,
}


def read_tree(root: Path, *globs: str) -> dict[str, str]:
    """{path relative to root: source} of the python files under it."""
    return {str(p.relative_to(root)): p.read_text(encoding="utf-8") for g in globs for p in sorted(root.glob(g))
            if "vendor" not in p.parts}
