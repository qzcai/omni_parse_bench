#!/usr/bin/env python3
# ruff: noqa
"""Generate the one-page, hierarchical HTML view of the OPB reading/scoring law, from source, at a given tip.

    uv run python tools/law_page.py --out law.html          # run from the repo root (the tip checked out)

Everything on the page is read from the checkout: principles from docs/scoring/principles.md, fold ops and reader
rules from reading.fold.FOLD and reader.RULES (their one-line law is the function docstring, their class is
tests/package/test_principles.py FOLD_CLASS / RULE_CLASS), relations from tests/metamorphic/CERTIFICATE.md, ledger
findings from tests/regressions/redteam_ledger.yaml, constants from a scan of the home modules, open items from
the register (MISSING/PENDING), the ledger (pending, kind: open) and DEBT in tests/support/principles_lint.py.
The canonical example pairs below are RUN against the tip's reader, so a stale example shows as a mismatch.
Only two things are authored here: EXAMPLES (one gold/page pair per op or rule) and PRINCIPLE_OF (which principles
an op or rule implements). Both are data; a mismatch or a missing entry is printed as a warning, not hidden.
"""
from __future__ import annotations

import argparse
import html
import importlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tests"))

# ----------------------------------------------------------------------------------------------- authored data
# op or rule -> (gold, page, expected verdict of `present`-style matching at Text, budget 0): one canonical pair each.
EXAMPLES: dict[str, tuple[str, str, bool]] = {
    "nfc": ("é", "e\u0301", True), "primes": ("a′b", "a'b", True), "nfkc": ("™", "TM", True),
    "greek": ("NFkB", "NFκB", True), "chillu": ("ൻ", "ന്\u200d", True), "arabic_joining": ("كتاب", "کتاب", True),
    "invisible": ("ab", "a\u200bb", True), "bullets": ("item", "• item", True), "leaders": ("Name 5", "Name ....5", True),
    "typography": ("a-b", "a–b", True), "middot": ("3.5", "3·5", True), "aliases": ("ﬁ", "fi", True),
    "ellipsis_cjk": ("a...b", "a…b", True), "whitespace": ("a b", "a \n\t b", True),
    "sup_exponent": ("10²", "10<sup>2</sup>", True), "caret_exponent": ("10^2", "10²", True),
    "quantity_spec": ("1,000", "1000", False), "wrap_flat": ("exam-ple", "exam-<br>ple", True),
    "comb_runs": ("ABC", "A B C", True), "mark_space": ("word", "word<sup>1</sup>", True),
    "visibility": ("shown", 'shown<span style="display:none">x</span>', True), "alt_text_out": ("cat", '<img alt="cat">', False),
    "bullet_free": ("item", "• item", True), "dash_signs": ("a-b", "a—b", True),
    "text_fold": ("Cafe\u0301", "Café", True), "leading_dot": (".5", "0.5", False), "math_spans": ("x", "$x$", True),
    "qty_spaced_suffix": ("5 kg", "5kg", True), "unit_exponent_dash": ("kg-1", "kg<sup>-1</sup>", True),
    "qty_suffix_across_sup": ("5 m2", "5 m<sup>2</sup>", True), "unit_after_number": ("5 kg", "5 kg", True),
    "stray_lt": ("a < b", "a &lt; b", True), "fullwidth_marks": ("A1", "Ａ１", True),
    "math_across_markup": ("a=b", "$a=<b>b</b>$", True), "separator_dash": ("a b", "a - b", False),
    "space_charged": ("12 500", "12500", False), "window_edges": ("cat", "concat", False),
    "wingdings": ("☐ yes", "\uf0a8 yes", True), "boxes": ("☐ yes", "[ ] yes", True),
    "nfkc_again": ("㎏ due", "kg due", True), "tokens": ("don't stop", "don't  stop", True),
    "row_windows": ("a b", "<table><tr><td>a</td></tr><tr><td>b</td></tr></table>", False),
    "cell_windows": ("a b", "a <table><tr><td>b</td></tr></table>", False),
}
# op or rule -> principles it implements (the register has no such table; one row per line, a missing row warns)
PRINCIPLE_OF: dict[str, list[str]] = {
    "caret_exponent": ["P16"], "sup_exponent": ["P16"], "quantity_spec": ["P11", "P16"], "comb_runs": ["P23"],
    "mark_space": ["P23"], "wrap_flat": ["P16"], "math_spans": ["P9"], "math_across_markup": ["P9"],
    "math_fold": ["P9"], "slash_bounds": ["P9"], "visibility": ["P16"], "alt_text_out": ["P1"], "bullet_free": ["P16"],
    "invisible": ["P16"], "leaders": ["P16"], "whitespace": ["P16"], "boxes": ["P16"], "bullets": ["P16"],
    "leading_dot": ["P22"], "qty_spaced_suffix": ["P22"], "qty_suffix_across_sup": ["P22"], "space_charged": ["P22"],
    "unit_exponent_dash": ["P16"], "unit_after_number": ["P16"], "text_fold": ["P16"], "fullwidth_marks": ["P16"],
    "separator_dash": ["P16"], "dash_signs": ["P16"],
}
TOKENISH = {"cell_windows": "P1", "row_windows": "P1", "tokens": "P1", "window_edges": "P1", "stray_lt": "P1"}


def sh(*a: str) -> str:
    return subprocess.run(a, capture_output=True, text=True, cwd=ROOT).stdout.strip()


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def md_inline(s: str) -> str:
    s = esc(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)


# ------------------------------------------------------------------------------------------------- sources
def principles() -> list[dict]:
    txt = (ROOT / "docs/scoring/principles.md").read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"### (P\d+)\. (.*?)\n(.*?)(?=\n### |\n## )", txt, re.S):
        body = m.group(3)
        f: dict[str, str] = {}
        for k in ("Statement", "Scope", "Why", "Source", "Enforcement"):
            mm = re.search(rf"- \*\*{k}\.\*\*(.*?)(?=\n- \*\*|\Z)", body, re.S)
            f[k] = re.sub(r"\s+", " ", mm.group(1)).strip() if mm else ""
        enf = f["Enforcement"]
        status = "pending" if ("MISSING" in enf or "PENDING" in enf) else "implemented"
        out.append(dict(n=m.group(1), title=m.group(2), f=f, status=status, ms=sorted(set(re.findall(r"\bM\d+[a-z]?\b", enf)))))
    return out


def certificate() -> dict[str, dict]:
    rows = {}
    for l in (ROOT / "tests/metamorphic/CERTIFICATE.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| (M\d+\w*) \| (.*?) \| (HOLDS|DEVIATES[^|]*?|XFAIL[^|]*?) \| (.*)$", l)
        if not m:
            continue
        label, promise, status, rest = m.groups()
        rest = rest.rstrip().rstrip("|").rstrip()
        k = rest.rfind(" | ")
        ev = rest[:k] if k >= 0 else rest
        mode = "dataset" if re.search(r"all [\d,]{5,}|every (real|released|loaded)|OPB_DATASET", ev, re.I) else (
            "sampled" if re.search(r"at most \d+ examples", ev) else "fixed")
        both = bool(re.search(r"both directions|in both|and the reverse|either side|each way|both orders|symmetr", promise + ev, re.I))
        rows[label] = dict(promise=promise, status=status, ev=ev, mode=mode, direction="both" if both else "one", txt=promise + " " + ev)
    return rows


def ledger() -> list[dict]:
    import yaml
    d = yaml.safe_load((ROOT / "tests/regressions/redteam_ledger.yaml").read_text(encoding="utf-8"))
    return d["entries"]


def fold_and_rules(principles_source: str | None = None):
    from omni_parse_bench.reading import fold, reader
    import ast
    tree = ast.parse(principles_source if principles_source is not None else (ROOT / "tests/package/test_principles.py").read_text(encoding="utf-8"))
    consts = {n.targets[0].id: n.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
    cls = {k: ast.literal_eval(consts[k]) if not isinstance(consts[k], ast.Dict) else None for k in ("SAME", "LAYOUT", "TOKEN") if k in consts}

    def table(name):
        return {ast.literal_eval(k): cls[v.id] for k, v in zip(consts[name].keys, consts[name].values)}

    class tp:  # the two class tables, read from the test file without importing pytest
        FOLD_CLASS, RULE_CLASS = table("FOLD_CLASS"), table("RULE_CLASS")
    ops = [dict(name=o.name, step=o.step, doc=(o.fn.__doc__ or "").strip().split("\n")[0], what=o.case, cls=tp.FOLD_CLASS.get(o.name, "?")) for o in fold.FOLD]
    rules = [dict(name=r, cls=tp.RULE_CLASS.get(r, "?")) for r in reader.RULES]
    return ops, rules


def run_example(gold: str, page: str) -> bool:
    from omni_parse_bench.reading import views
    from omni_parse_bench.scorers.unit_tests.text_claims import Text, found
    body = page if page.lstrip().startswith("<") else f"<p>{page}</p>"
    return bool(found(Text(gold, 0), views.html(body))[0])


def constants() -> list[dict]:
    out = []
    for f in sorted((ROOT / "omni_parse_bench").glob("**/*.py")):
        rel = str(f.relative_to(ROOT))
        if not re.search(r"/(reading|chain|math)/", rel):
            continue
        lines = f.read_text(encoding="utf-8").splitlines()
        for i, l in enumerate(lines):
            m = re.match(r"^_?([A-Z][A-Z0-9_]{3,}) *(?::[^=]+)?= *(\d[\d_]*(?: *[<*] *\d+)?|0\.\d+)\s*(#\s*(.*))?$", l)
            if not m:
                continue
            why = (m.group(4) or "").strip()
            if not why and i and lines[i - 1].lstrip().startswith("#"):
                why = lines[i - 1].lstrip("# ").strip()
            out.append(dict(name=m.group(1), value=m.group(2), why=why, where=rel))
    return out


def debt() -> list[tuple[str, int]]:
    src = (ROOT / "tests/support/principles_lint.py").read_text(encoding="utf-8")
    i = src.index("DEBT:")
    blk = src[i:src.index("\n}", i)]
    return [(f"{m.group(1)}: {m.group(2)}", int(m.group(3))) for m in re.finditer(r"\('([\w-]+)', '([^']*)', '[^']*'\): (\d+)", blk)]


def test_types() -> list[dict]:
    txt = (ROOT / "docs/scoring/schema.md").read_text(encoding="utf-8")
    t = txt.split("<!-- schema -->", 1)[1]
    rows = []
    for l in t.splitlines():
        if l.startswith("| ") and not l.startswith("| row") and not l.startswith("|---"):
            c = [x.strip() for x in l.strip("|").split("|")]
            if len(c) >= 8:
                rows.append(dict(row=c[0], reads=c[1], point=c[3], quant=c[5], gate=c[7]))
    return rows


# ------------------------------------------------------------------------------------------------- render
def chip(kind: str, text: str | None = None) -> str:
    return f'<span class="chip {kind}">{esc(text or kind)}</span>'


def problems(principles_source: str | None = None) -> list[str]:
    """What stops the page from being true at this tip: an op or rule with no class, with no example, or an example the reader no
    longer holds. The test `tests/package/test_law_page.py` runs this at the tip (it must be empty) and on a doctored class table."""
    ops, rules = fold_and_rules(principles_source)
    out = []
    for o in ops + rules:
        if o["cls"] == "?":
            out.append(f"no class for {o['name']}")
        if o["name"] not in EXAMPLES:
            out.append(f"no example for {o['name']}")
    for name, (g, p, want) in EXAMPLES.items():
        if name in {o["name"] for o in ops + rules} and run_example(g, p) != want:
            out.append(f"stale example for {name}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="law.html")
    ap.add_argument("--check", action="store_true", help="print the problems and exit 1 if there is one; write nothing")
    a = ap.parse_args()
    if a.check:
        found = problems()
        print("\n".join(found) or "law page: 0 problems")
        raise SystemExit(1 if found else 0)
    tip = sh("git", "rev-parse", "--short", "HEAD") or "unknown"
    P, cert, led = principles(), certificate(), ledger()
    ops, rules = fold_and_rules()
    warn: list[str] = []
    for o in ops + rules:
        if o["name"] not in EXAMPLES:
            warn.append(f"no example for {o['name']}")
        if o["cls"] == "?":
            warn.append(f"no class for {o['name']}")
    prin_of: dict[str, list[str]] = {}
    for o in ops:
        prin_of[o["name"]] = PRINCIPLE_OF.get(o["name"], ["P16"])
    for r in rules:
        prin_of[r["name"]] = PRINCIPLE_OF.get(r["name"], [TOKENISH.get(r["name"], "P1" if r["cls"] == "TOKEN" else "P16")])
        if r["name"] not in PRINCIPLE_OF and r["name"] not in TOKENISH:
            warn.append(f"principle of rule {r['name']} defaulted to {prin_of[r['name']][0]}")
    by_p: dict[str, list[dict]] = {p["n"]: [] for p in P}
    for item in ops + rules:
        for pn in prin_of[item["name"]]:
            by_p.setdefault(pn, []).append(item)
    led_by_p: dict[str, list[dict]] = {}
    for e in led:
        led_by_p.setdefault(e.get("principle", "?"), []).append(e)

    def example(name: str) -> str:
        if name not in EXAMPLES:
            return ""
        g, p, want = EXAMPLES[name]
        got = run_example(g, p)
        flag = "" if got == want else " <b class=\"bad\">(example no longer holds: the reader says %s)</b>" % ("pass" if got else "fail")
        return f'<div class="ex">gold <code>{esc(g)}</code>, page <code>{esc(p)}</code> &rarr; {chip("pass" if want else "fail")}{flag}</div>'

    def rel_chips(ms: list[str]) -> str:
        out = []
        for m in ms:
            c = cert.get(m)
            if not c:
                continue
            out.append(f'<details class="rel"><summary><code>{m}</code> {chip(c["mode"])} {chip(c["direction"])} {chip(c["status"].lower())}</summary>'
                       f'<p>{md_inline(c["promise"])}</p><p class="small">{md_inline(c["ev"][:400])}</p></details>')
        return "".join(out)

    def led_html(es: list[dict]) -> str:
        out = []
        for e in es:
            if e.get("kind") == "open":
                st = chip("trade-off")
            elif "pending" in e:
                st = chip("pending")
            else:
                st = chip("implemented")
            foot = f'{e["id"]} &middot; {esc(e.get("relation",""))} &middot; ' + (
                f'fixed in {esc(e["fixed_in"])}' if "fixed_in" in e else f'pending: {esc(e.get("pending"))}')
            out.append(f'<div class="led">{st} {md_inline(e["finding"])}<div class="foot">{foot}</div></div>')
        return "".join(out)

    sections = []
    nav = []
    for p in P:
        impl = by_p.get(p["n"], [])
        rel = p["ms"]
        inferred = []
        items = "".join(
            f'<div class="item" data-s="{esc(i["name"])}"><b>{esc(i["name"])}</b> {chip(i["cls"].lower(), i["cls"])} '
            f'<span class="law">{esc(i.get("doc") or i.get("what") or "")}</span>{example(i["name"])}</div>' for i in impl)
        sections.append(
            f'<details class="p" id="{p["n"]}"><summary><b>{p["n"]}</b> {esc(p["title"])} {chip(p["status"])}</summary>'
            f'<div class="body"><p class="stmt">{md_inline(p["f"]["Statement"])}</p>'
            f'<p class="ruling"><b>Ruling / source.</b> {md_inline(p["f"]["Source"])}</p>'
            f'<p class="small"><b>Scope.</b> {md_inline(p["f"]["Scope"])} <b>Why.</b> {md_inline(p["f"]["Why"])}</p>'
            + (f'<h4>Implemented by</h4>{items}' if items else '')
            + (f'<h4>Proved by</h4>{rel_chips(rel)}' if rel else '')
            + (f'<h4>Ledger findings</h4>{led_html(led_by_p[p["n"]])}' if p["n"] in led_by_p else '')
            + (f'<h4>Enforcement not merged</h4><p>{md_inline(p["f"]["Enforcement"][:600])}</p>' if p["status"] == "pending" else '')
            + '</div></details>')
        nav.append(f'<a href="#{p["n"]}">{p["n"]} {esc(p["title"][:34])}</a>')

    # ops and rules view
    def itemlist(L, kind):
        return "".join(f'<details class="item" id="{kind}-{i["name"]}" data-s="{esc(i["name"])}"><summary><b>{esc(i["name"])}</b> {chip(i["cls"].lower(), i["cls"])} '
                       f'<span class="small">{", ".join(prin_of[i["name"]])}</span></summary><div class="body"><p class="law">{esc(i.get("doc") or i.get("what") or "")}</p>{example(i["name"])}</div></details>' for i in L)
    # test types
    tt = "".join(f'<tr><td>{esc(t["row"])}</td><td>{esc(t["reads"])}</td><td>{esc(t["point"])}</td><td>{esc(t["quant"])}</td><td>{esc(t["gate"])}</td></tr>' for t in test_types())
    # open items
    miss = [p for p in P if p["status"] == "pending"]
    pend = [e for e in led if "pending" in e]
    tradeoff = [e for e in led if e.get("kind") == "open"]
    d = debt()
    opens = ("<h4>Principles whose enforcement is not merged</h4><ul>" + "".join(f'<li><a href="#{p["n"]}">{p["n"]}</a> {esc(p["title"])}</li>' for p in miss) + "</ul>"
             "<h4>Ledger findings pending</h4>" + led_html(pend) +
             "<h4>Ruled trade-offs (kept for the record)</h4>" + led_html(tradeoff) +
             f"<h4>Pinned lint debt (a ratchet, only shrinks)</h4><p class=small>{sum(n for _, n in d)} pinned hits in {len(d)} entries.</p><ul>" +
             "".join(f"<li>{esc(k)} &times; {n}</li>" for k, n in d) + "</ul>")
    # constants
    cs = "".join(f'<tr data-s="{esc(c["name"])}"><td><code>{esc(c["name"])}</code></td><td>{esc(c["value"])}</td><td>{esc(c["why"])}</td><td class="foot">{esc(c["where"])}</td></tr>' for c in constants())
    # change log: the register's sources dated 12-12
    log = "".join(f'<li><b>{p["n"]}</b> {md_inline(p["f"]["Source"])}</li>' for p in P if re.search(r"12-1\d", p["f"]["Source"]))
    nav2 = ('<a href="#types">By test type</a><a href="#ops">Fold ops</a><a href="#rules">Reader rules</a>'
            '<a href="#consts">Named constants</a><a href="#open">Open items</a><a href="#log">Change log</a>')
    css = """body{font:15px/1.5 system-ui,sans-serif;margin:0;display:flex;color:#1d1d1f}nav{position:sticky;top:0;align-self:flex-start;height:100vh;overflow:auto;width:270px;padding:12px;border-right:1px solid #ddd;background:#fafafa;font-size:13px}
nav a{display:block;color:#333;text-decoration:none;padding:2px 4px}nav a:hover{background:#eee}main{flex:1;max-width:980px;padding:16px 28px}h1{margin:.2em 0}h2{margin-top:1.6em;border-bottom:1px solid #ddd}h4{margin:1em 0 .3em}
details{margin:.3em 0}details.p>summary{font-size:16px;cursor:pointer;padding:4px 0}.body{margin-left:14px;border-left:2px solid #eee;padding-left:12px}code{background:#f3f3f3;padding:0 3px;border-radius:3px}
.chip{font-size:11px;padding:1px 7px;border-radius:9px;background:#eee;margin-left:4px}.implemented,.pass,.holds,.dataset,.same-mark{background:#d7f0dc}.pending,.fail,.sampled{background:#fde4cf}.by-design,.layout,.token,.both{background:#dde6fa}.trade-off,.fixed,.one{background:#f1e3f7}
.foot{font-size:11px;color:#888}.small{font-size:13px;color:#555}.ex{margin:.2em 0 .4em 0;font-size:13px}.led{margin:.3em 0}.item{margin:.4em 0}.bad{color:#b00020}.ruling{background:#fffbe6;padding:4px 8px;border-radius:4px}
table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #ddd;padding:3px 8px}#q{width:92%;padding:5px;margin-bottom:8px}.hide{display:none!important}"""
    js = """const q=document.getElementById('q');q.addEventListener('input',()=>{const v=q.value.toLowerCase();document.querySelectorAll('main details, main tr, main .item').forEach(e=>{e.classList.toggle('hide',v&&!e.textContent.toLowerCase().includes(v))});if(v)document.querySelectorAll('main details').forEach(d=>{if(!d.classList.contains('hide'))d.open=true})});"""
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>The OPB reading and scoring law</title><style>{css}</style>
<nav><input id="q" placeholder="search the law" autocomplete="off"><div class="small">Principles</div>{''.join(nav)}<div class="small" style="margin-top:8px">Views</div>{nav2}</nav>
<main><h1>The OPB reading and scoring law</h1><p class="small">Generated from source at tip <code>{esc(tip)}</code> by <code>tools/law_page.py</code>. Status:
{chip("implemented")} in the code and enforced &middot; {chip("pending")} ruled, not merged or not enforced &middot; {chip("by-design")} a reader exception with a stated reason &middot; {chip("trade-off")} a ruled open edge.</p>
<h2>Principles</h2>{''.join(sections)}
<h2 id="types">By test type</h2><p class="small">The claim contract, one row per type (from the schema table).</p><table><tr><th>type</th><th>reads</th><th>point</th><th>quantifier</th><th>gate on an empty output</th></tr>{tt}</table>
<h2 id="ops">Fold operations</h2>{itemlist(ops,'op')}
<h2 id="rules">Reader rules</h2>{itemlist(rules,'rule')}
<h2 id="consts">Named constants</h2><table><tr><th>name</th><th>value</th><th>rationale (from the source comment)</th><th>home</th></tr>{cs}</table>
<h2 id="open">Open items</h2>{opens}
<h2 id="log">Change log: the rulings of the register</h2><ul>{log}</ul>
<p class="foot">tip {esc(tip)} &middot; {len(P)} principles &middot; {len(ops)} fold ops &middot; {len(rules)} reader rules &middot; {len(cert)} relations &middot; {len(led)} ledger entries</p></main><script>{js}</script></html>"""
    Path(a.out).write_text(page, encoding="utf-8")
    for w in warn:
        print("warning:", w, file=sys.stderr)
    print(f"wrote {a.out}: {len(P)} principles, {len(ops)} ops, {len(rules)} rules, {len(cert)} relations, {len(led)} ledger entries")


if __name__ == "__main__":
    main()
