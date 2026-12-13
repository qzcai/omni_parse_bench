# v1.2: the equation term-boundary rule (Neon #56), moved out of 1.10.0

The rule: an equation of a `present` latex test is found at a term boundary, never as a factor of a longer product
(`x=1` is not in `$2x=1$`, `$\sin x=1$`, `$\frac{1}{2}x=1$`, `$x=1y$`; `a=b` not in `$a=b!$`), with its follow-ups
(full stop after a bracket, `\text`/`\quad` boundaries, array cells, equation-number labels, word spaces of text lines).
Implemented on `hunter/opb-w-pykatex` (58947b08, 166788eb, fd75e9c8, ce6293f4, a7556b58, 3f9709f5, 118afa2c, 4e1a3302);
reverted for 1.10.0 because three rounds of real samples each found 5 bugs of 30 in new families (below). The 6 ledger
entries `latex-product-*` / `latex-letter-beside` are strict xfails naming that branch: they error the moment the rule lands.

Impact on real fin7pre runs (5 runs x 664 math pages, gold p1, against tip c0aaae5e), p2f / f2p:
58947b08 188 / 0; + 166788eb 199 / 0; series to fd75e9c8 99 / 12; series to a7556b58 87 / 17.

## The 90 classified samples (30 + 30 + 30)

Round 1 (the 12 flip samples of regrade, and 18 of impact 1/2): correct tightenings: phi~(k;v,th) after `\partial_{k_2}`,
K_{k\Delta t,..} before `\lambda_{N+1}`, R_{i,j}(m) after `\sum_{(i,j)}`, `\lambda_1(k)` continuing a sum, G_m before `\times`,
`-\frac12 qu` after `u/r`, `a_{min}=..` continued by `- ..`, `|m_1+m_2|` before `+ \text{..}`.
Bugs found (5): prose beside an equation read as letters (`\text{ and }`), `(4)\qquad x_i` equation number, a `.` spaced by
`\,` read as a full stop, a `)` closing a script read as a bracket before a `.`, a gold ending in a full stop vs a page `\cdot`.

Round 2 (impact3, 30): correct: Upsilon after a sum, `K_{..}` before lambda, sqrt(2 pi r)T_{22} after `\lim`, det A_{n;3}(x,..),
g^{ab} after delta, U^{otimes k} before D_k[..], R_{ij}(m), [v.h] after frac{1}{c}, (x_h,a_h) after phi_h, d^{m-1}y after a fraction.
Bugs (5): equation number `(3) \ H^i..` and `(i-2)` as a label, array cells (`a_{n-2}` in a row), `[a].cos.` gold vs `\cdot\cos`,
`(F1)`; the matrix-cell row P -> I decision.

Round 3 (impact4, 30): correct: Psi_{alpha_1 h}^{[2]} continued by `\,Psi`, frac{Delta r}{Delta t} after `c -`, phi in L^1(A) after
spaced letters `F o r`, f^{-1}(..), (x_1,x_2,1) after Delta(x_1,x_2), Lambda(S_{n+p}-S_n) after lim, L^infty before (K), `+lambda_i(j-1)`.
Bugs (5): `\underline{\text{Claim:}}` before an equation, `(\text{F1}) \ F:..`, a gold ending in `{\rm and}` with the page continuing,
`x^{-1} ~ t^{-2} to as (t^2 ln K)` read as one TeX line (2-letter words), a space of a text line skipped as math spacing.
The CJK character before or after an equation counted as a factor (the M482/M484 reds at release tip 6cb4dd9a) is a fifth family.
