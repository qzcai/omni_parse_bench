"""The unit-chain walk as it was before it was made linear (one walk per start): the reference the shared
walk of `quantity.bare_chain` must agree with at every start of every line."""
from omni_parse_bench.math.quantity import (  # noqa: F401
    RESERVED, SUP_OPEN, UNIT_JOIN, _SUP_GLYPHS, exponent_at, unit_at,
)


def reference_bare_chain(u: str, p: int) -> int:
    """Whether a unit chain with no number before it starts at `p` and is a token of its own (section 2.6,
    O6): a chain of two or more units joined by an operator, a space or glued with exponents, one of which has
    an exponent (`W·K-1`, `M-1s-1`, `mM kg-1`), or a single unit with a superscript exponent (`m²`). Then it
    is no Code (`K-1s`
    is one: a single unit with a dash exponent). Returns the end of the chain, or 0 when there is none."""
    n = len(u)
    units, has_exp, sup_exp, end = 0, False, False, 0
    spaced, plain = False, False
    q = p
    while True:
        found = unit_at(u, q)
        if found is None:
            break
        e = found[0]
        units += 1
        plain |= found[1] not in RESERVED
        x = exponent_at(u, e)
        nxt = e
        if x is not None:
            has_exp = True
            sup_exp |= u[e] == SUP_OPEN or u[e] in _SUP_GLYPHS or u[e] == "⁻"
            nxt = x
        end = nxt
        q2 = None
        if nxt < n and u[nxt] in UNIT_JOIN:
            q2 = nxt + 1
        elif nxt + 1 < n and u[nxt] == " ":
            nu = unit_at(u, nxt + 1)
            if nu is not None and (exponent_at(u, nu[0]) is not None or nu[1] not in RESERVED):
                q2 = nxt + 1
                spaced |= x is None
        if q2 is None:
            nu = unit_at(u, nxt)
            if x is not None and nu is not None and exponent_at(u, nu[0]) is not None:
                q = nxt
                continue
            break
        if unit_at(u, q2) is None:
            break
        q = q2
    if units == 0:
        return 0
    if units > 1 and spaced and not plain:
        # a space-joined chain without a number needs a unit that is not reserved (`W K-1` is a
        # Code)
        return 0
    return end if (sup_exp if units == 1 else has_exp) else 0
