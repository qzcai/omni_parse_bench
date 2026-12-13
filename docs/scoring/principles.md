# Scorer and gold principles

The rules the scorer and the gold must keep whatever else changes, each stated once, with where it comes from and what
makes it fail when it is broken. This page is the register: `tests/package/test_principles.py` reads it, and fails when
a principle has no enforcement entry, when a test or relation an entry names does not exist or is not collected, or
when a lint rule an entry names has no planted-violation test.

How to read an entry:

- **Statement**: the rule, exactly. **Scope**: what it covers. **Why**: one line.
- **Source**: a Hunter decision (with its date) or the document that states it. A rule with no decision says "doc only";
  nothing here is a decision Hunter did not give.
- **Enforcement**: one item per backtick. `path::test_name` is a test (a file under `tests/`); `M123` is a relation of
  the certificate ([CERTIFICATE.md](../../tests/metamorphic/CERTIFICATE.md)); `lint:rule` is a rule of the source lint
  (`tests/support/principles_lint.py`, each with a planted violation in `tests/package/test_principles.py`); `MISSING`
  says what is not enforced yet and who owns it; `PENDING` is a principle Hunter has not yet ruled on.

Docs that state these rules in full: [reader.md](reader.md) (the reader), [chain.md](chain.md) (the chain and the
distance), [schema.md](schema.md) (the claim contract), [README.md](README.md) (the terms and what is blind), the type
pages, and [tests/metamorphic/README.md](../../tests/metamorphic/README.md) (the relations).

## Reading and matching

### P1. Reader uniformity

- **Statement.** Every test type that reads text reads it on the chain (Id, Text, Cased or Words), or has a row in
  `schema.OFF_CHAIN` with a reason from the fixed list `schema.REASONS` (`math-semantics`, `reverse-direction`,
  `structure-only`; `pending` is empty). A type that locates text (`heading_levels`, `list_markers`, `format`,
  `verbatim`) locates it through chain matching, at the point `present` reads.
- **Scope.** All rows of `schema.ROWS`; every reader of page text.
- **Why.** A fold one type reads and another does not makes one page pass in one test and fail in another.
- **Source.** Hunter 12-12 (commit 6b9f71a9, "reader-uniformity law"); [reader.md](reader.md) "Who reads how";
  [schema.md](schema.md).
- **Enforcement.**
  `tests/package/test_schema.py::test_every_row_reads_on_the_chain_or_says_why_not`,
  `tests/package/test_schema.py::test_the_pending_bucket_is_empty`,
  `tests/package/test_schema.py::test_the_reasons_are_the_agreed_exceptions`,
  `M526` (the text-reading types read a page as `present` does), `M531` (`format`), `M532` (`verbatim`),
  `lint:off-chain-without-reason`.

### P2. One predicate per concept

- **Statement.** Each single-concept predicate is defined once, in its home module, and every type uses that definition:
  *struck* (a struck run and its cap, `STRUCK_MAX_WORDS`, `STRUCK_MAX_CHARS`, home `reading/reader/htmltree.py`),
  *leader* (a run of dots, middle dots, ideographic stops or dashes, home `reading/normalize.py`; four units or more,
  `…` counts three; a run of underscores or equals signs is a fill line, a separate concept), *footnote mark* (a raised run of one to three digits or
  `* † ‡ § ¶ #`, `[n]`; home `reading/views.py` and the reader), *wrap* (a hyphen at a line end or flat,
  `reading/reader/wraps.py`), *comb* (`reading/reader/combs.py`), *look-alike* (`reading/fold.py`, the `aliases`
  and `greek` operations), *dash family* and *math span* delimiters (any class of dashes, hyphens or math delimiters is
  defined in `reading/`, `chain/` or the math reader `math/`).
- **Scope.** `omni_parse_bench/` outside the home modules.
- **Why.** Two definitions of one concept drift, and then two types give two verdicts on one page.
- **Source.** Hunter 12-12 (the challenge to formalize every principle); [reader.md](reader.md) "Who reads how" ("Struck
  text is read by one rule, everywhere"); [chain.md](chain.md).
- **Enforcement.** `lint:predicate-home` (a definition for the concept outside `reading/` is a hit, except the
  pinned debt in `tests/support/principles_lint.py` (`DEBT`, by count per file), which can only shrink: a count above
  its pin and a count below it both fail), `lint:named-threshold`. The lint names the package (`reading/`); the
  modules above are where each predicate lives today.
  Known debt, pinned and not fixed here: struck has three more definitions (`chain/__init__.py` `_STRIKE_HTML` and
  `_struck`, `scorers/unit_tests/table_cells.py` `_STRUCK_*`, `scorers/unit_tests/repeat.py`), the leader has a second
  one in `chain/__init__.py` (`_LEADER_RUN`), and the footnote mark is written in four places (`views.py`,
  `reader/qtyscan.py`, `reader/linescan.py`, `table_cells.py`). Worker 1212-sonnet-strike owns the struck and leader
  predicate; 1212-sonnet-unif owns the `#` mark.

### P3. Text claims never fork

- **Statement.** `present`, `order`, `number` (a `present` with a number arg), `repeat`, `table_cell` and `verbatim`
  read the same text the same way: a claim that one finds, the others find in the same place; a `number` claim is a
  `present` claim with a zero budget on the same chain.
- **Scope.** The text types on the chain.
- **Why.** The verdict on one string must not depend on which type asked.
- **Source.** [reader.md](reader.md) "One reading of a number claim"; [chain.md](chain.md) intro.
- **Enforcement.**
  `tests/metamorphic/test_cross_type.py::test_a_repeat_of_one_is_a_present_that_finds_one_copy`,
  `tests/metamorphic/test_cross_type.py::test_a_verbatim_pass_is_an_order_pass_on_each_side_of_its_content`,
  `tests/tables/test_table_cell_chain.py::test_n1_table_cell_agrees_with_present_on_the_same_text`,
  `tests/reading/test_leader_content.py::test_present_and_cell_agree_on_an_asterisk_run`,
  `tests/reading/test_comb_fields.py::test_repeat_reads_a_comb_either_way`,
  `tests/reading/test_comb_fields.py::test_order_reads_a_comb_either_way`,
  `tests/package/test_principles.py::test_present_repeat_and_order_agree_on_one_text` (a fold, a wrap, a mark, a struck
  run, a comb, a leader, a case and a quantity, each read by `present`, `repeat` and `order`), `M526`.
  Not covered: `number` is not in that test (it is `present`'s, with a zero budget: `M12c`, `tests/chain/test_number_guard.py`).

### P4. Gold and output read by the same reader

- **Statement.** The gold string and the output html are read by the same rules at the same scoring point; an
  asymmetry is a named rule, written in the docs (a mark that only the page carries is free; a `Wrap` exists only in an
  output).
- **Scope.** Every chain test.
- **Why.** A claim copied from the page must pass that page.
- **Source.** [chain.md](chain.md) "The scoring points"; [README.md](README.md) Terms ("the chain");
  [reader.md](reader.md) "Tokens".
- **Enforcement.**
  `tests/package/test_invariants.py::test_each_tests_own_answer_passes_it`,
  `tests/metamorphic/test_chain.py::test_the_whole_relation_is_symmetric_at_text`,
  `tests/chain/test_equiv.py::test_present_equivalence_is_symmetric_at_words_and_cased`,
  `tests/package/test_properties.py::test_each_new_equation_fold_is_symmetric`.

### P5. Monotonicity laws are never weakened

- **Statement.** A test that passes with k edits passes with k + 1 (budget monotonicity); a test that passes on a page
  passes on it with struck text or a footnote mark added; leaving text out costs the negative tests nothing. A
  monotonicity relation holds on every example: none may be moved to DEVIATES, given an xfail, or have its examples
  cut.
- **Scope.** `present`, `order`, `table_cell` budgets; the relations M3, M25b.
- **Why.** A scorer that fails a page for a more generous budget cannot be tuned or trusted.
- **Source.** [CERTIFICATE.md](../../tests/metamorphic/CERTIFICATE.md) M3, M25b; doc only for "never weakened".
- **Enforcement.**
  `M3`, `M25b`, `tests/metamorphic/test_cross_type.py::test_leaving_text_out_costs_the_negative_text_tests_nothing`,
  `tests/metamorphic/test_certificate.py::test_each_status_matches_the_tests_xfail_marker`,
  `lint:monotone-relations-hold` (M3 and M25b are never in `known_deviations.json`).

### P6. Bounded cost

- **Statement.** Grading a page costs a bounded amount whatever the output holds: no input hangs, recurses without
  bound, or is quadratic; an output over the caps (`degenerate.py`) fails every test of its page with a reason; KaTeX
  input is capped (`equations.MAX_NESTING` 64, stack) so a deep span renders as no math and never kills the process.
- **Scope.** Every output and every gold; the reader, the chain, the math reader.
- **Why.** One loop output must not cost a grading run minutes, or take down the process.
- **Source.** [README.md](README.md) "Degenerate output" (law `bounded_pages`); [present-latex.md](present-latex.md)
  ("Math nested more than 64 groups deep is not read").
- **Enforcement.**
  `tests/scorers/test_never_raises.py::test_no_test_type_raises_or_stalls_on_an_odd_page`,
  `tests/scorers/test_never_raises.py::test_no_test_type_raises_on_any_text`,
  `tests/chain/test_long_page_work.py::test_the_work_is_linear_in_the_words`,
  `tests/reading/test_reader.py::test_long_inputs_are_linear_and_do_not_recurse`,
  `tests/metamorphic/test_tex_symbols.py::test_math_too_deeply_nested_to_read_fails_that_span_and_nothing_else`,
  `M479`, `M480`, `M481`, `M489`, `M490`.

### P7. Determinism

- **Statement.** A score is a function of the gold and the output: the same inputs give the same verdict and the same
  reason, in one process or across processes, whatever the order of tests or pages.
- **Scope.** The scorer and the summary.
- **Why.** A leaderboard that moves between runs cannot be compared.
- **Source.** Doc only ([API.md](../API.md), the summary digest).
- **Enforcement.**
  `tests/package/test_invariants.py::test_scoring_is_deterministic`,
  `tests/package/test_summary_slices.py::test_the_digest_does_not_depend_on_the_order_of_tests_or_pages_and_is_stable`,
  `tests/package/test_uncertainty.py::test_the_interval_holds_the_score_and_is_deterministic`.
  Not covered: a test across two processes (hash seed).

### P8. Pages are never dropped, and a silent output is not a wrong one

- **Statement.** A page the system failed, refused or answered in the wrong shape counts with every test failed; it is
  never left out of a mean, and a page that cannot be graded is not silently skipped. A missing output (no `html` or
  `blocks`) fails every test. A silent output (supplied but holding nothing a reader sees) passes the negative tests
  (`absent`, `no_excess_repeats`, `no_block_in_cell`, `max_tables`, `empty_cell_ratio`, `no_invented_text`,
  `layout_absent`) on any page: nothing written is nothing wrong written.
- **Scope.** The runner, the gate of an empty output (`schema.py`), and the summary.
- **Why.** Dropping the pages a system fails inflates its score; failing a silent output for what it did not write
  charges it twice.
- **Source.** [README.md](README.md) "A failed page costs its tests" and "Empty output"; Hunter 12-12 (option A, via
  the OPB overseer); case `score-failed-page`.
- **Enforcement.**
  `tests/package/test_flow.py::test_every_page_failing_has_headline_0`,
  `tests/scorers/test_never_raises.py::test_every_test_type_has_a_record`,
  `tests/metamorphic/test_outputs_and_scores.py::test_an_empty_output_fails_with_its_documented_reason_and_markup_noise_never_raises`,
  `tests/package/test_schema.py::test_the_gate_of_an_empty_output_is_the_tables`,
  `M196`, `M197`, `M198`, `M522`. The gate test of 1212-sonnet-proofs (M542 in its series) is not merged here.

## Particular rules

### P9. `present.latex` matches whole expressions, never across a span border

- **Statement.** An equation claim is found only where it is a whole expression: the match is not continued at either
  edge by an arithmetic operator and an operand (`a=b` is not in `a=b+c`; `-a=b` is not in `x-a=b`), and only a space
  inside a span lies between the match and its operator or operand, so a neighbouring span never continues it
  (`$x$ $-a=b$` holds `-a=b`). A comma, a full stop or a second span after it is still a whole expression.
- **Scope.** `present` with a latex arg, both edges.
- **Why.** An equation found inside a longer one is a different equation.
- **Source.** [present-latex.md](present-latex.md) and `equations.appears`; commits fb8c3250, 36f7f83a, 2b77feec
  (no Hunter decision on the edge rule: doc and commits only).
- **Enforcement.** `M530` (both edges; mutants killed), case rows listed in `tests/metamorphic/relation_cases.json`.

### P10. Struck text is optional on either reading, text and math alike

- **Statement.** A struck run (`<s>`, `<strike>`, `<del>`, letters with a strike overlay `U+0335`/`U+0336`, a
  `line-through` style) is optional for a positive claim, whatever its length: a gold finds the page read with the
  struck text and read without it, in text and in math. An `absent` test of gold text holds as printed (the struck
  text is on the page, so a forbidden reading in it is found), and `no_invented_text` accepts either reading of the
  output's struck text. A positive claim passes on the printed reading, so a claim written only in struck text holds there (`<s>Ann Lee</s>` holds
  `Ann Lee`); an `absent` test still sees it (decision on the Gemini finding 5, 12-12, replacing the earlier
  sentence that such a claim is no place of the claim unless the gold strikes it).
- **Scope.** Every type that reads page text.
- **Why.** A crossed-out correction may be read or skipped; the scorer must not choose for the model.
- **Source.** Hunter 12-12 (D6, via the OPB overseer); replaces the earlier cap of two words and 20 characters
  (law `struck_is_optional`, [reader.md](reader.md)).
- **Enforcement.**
  `tests/chain/test_struck_optional.py::test_a_gold_passes_the_page_with_the_struck_text_and_without_it`,
  `tests/chain/test_struck_optional.py::test_a_gold_that_holds_the_struck_text_passes_the_page_with_it`,
  `tests/metamorphic/test_struck_text.py::test_inserting_struck_text_anywhere_never_turns_a_text_pass_into_a_fail`,
  `lint:predicate-home`.
  Positive claims: `M601` (the either-reading law: a struck run, a comb or a footnote mark gives two readings, and a
  positive claim of every type that reads page text passes on either, at every length), `M641` (a repeat count of
  either reading), `M534` (`no_invented_text`). `M660` (an `absent` text is found in either reading of a struck page, so struck text is no way out of it), `M661` (an equation claim passes on either reading of a page with a struck term, and on a struck equation). 1212-sonnet-strike
  owns the predicate. `M265` (struck text at any place changes no verdict; its two-word cap is the replaced rule).

### P11. No digit-script equivalence

- **Statement.** Digits of one script are never equal to digits of another: Arabic-Indic digits are not Western digits,
  and a raised run is not a lowered one; a number is equal by its spelling.
- **Scope.** Quantities and digit runs, every type.
- **Why.** The reader does not guess a locale or a script, and a changed digit is a different number.
- **Source.** [reader.md](reader.md) "What a quantity is" ("digits of one script ... equality is by spelling"); law
  `script_spellings` (M438, M439).
- **Enforcement.**
  `tests/metamorphic/test_script_spellings.py::test_another_digit_or_the_other_script_still_fails`,
  `tests/reading/test_spec_scanner_regressions.py::test_am3_a_script_group_is_not_a_flat_digit_or_the_other_script`,
  `M438`, `M439`.

### P12. Case is exact where the gold sets `exact_case`, and only there

- **Statement.** Case at Words is folded for every word, a word of capitals included (`US` meets `us`): the scorer never
  decides that a case matters. A gold that wants its case read sets `exact_case` (Cased, no budget, exact everywhere
  the claim reads); a short claim (three words or fewer) may set it only if its
  `derivation` verifies the case: by construction (`text_layer`, `publisher_markup`, JATS, `source_transcription`,
  `authored`), by agreement (`model_panel`, `extractor_agreement`) or by a human (`human_review`); the gold lint
  refuses `exact_case` on a short claim of any other derivation.
  Whether an all-caps word (a heading, an acronym, a small-caps run the source printed in capitals) should be exact
  is a decision about the gold, made there.
- **Scope.** `present`, `order`, `repeat`, `table_cell`, `verbatim` text claims; the setting of the flag is a rule of the gold.
- **Why.** An all-caps word of a gold may be a deliberate form or only the source's typography (small caps): a scorer
  rule would score the second as the first; the flag lets the gold say which, per claim.
- **Source.** Hunter 12-12 (all-caps exact in the scorer, option A), changed by Hunter 12-12 17:42 (an option of the gold, via the OPB overseer).
- **Enforcement.** `M580` (`tests/metamorphic/test_reader_uniform.py::test_a_gold_word_of_capitals_folds_its_case_and_is_exact_with_exact_case`:
  a word of capitals folds by default in `present`, `heading_levels`, `list_markers`, `blank_field`, `table_cell` and is exact with `exact_case`), `M587` (a `blank_field` label agrees with
  `present`), `exact_case` is Cased with no budget
  (`tests/metamorphic/test_fold_and_case.py::test_swapping_the_case_of_one_letter_fails_exact_case_and_passes_without_it`).
  Registry relations that set or read `exact_case`: `M29`, `M30`, `M31`, `M33`, `M334`,
  `M342`, `M343`, `M344`, `M532`; case-reading relations that are candidates to re-state: `M307` (an upper-case edge
  of an inner dash or colon), `M561`, `M573` and `M577` (a unit keeps its case), `M603` (the final sigma at Cased),
  `M605` and `M606` (the identity and container laws read the case), `M607` (Cased is a stricter Words), `M611` (a capital sigma and a ligature at Cased) and
  `M800` (`format` finds an all-caps span in another case). Enforced as well by the strict gold lint rule `exact-case` (a short claim sets `exact_case` only with a
  derivation that verifies case, and an exact-by-construction short claim sets it), planted rows in
  `tests/package/test_lint.py`.

### P13. `verbatim` reads at `present`'s level, with case and marks kept

- **Statement.** A `verbatim` region is read at the level `present` reads at (Cased when the test has no edits to
  spend, Text otherwise): a wrap, a short struck run and white space are free where they are free in `present`; case
  and footnote marks still count.
- **Scope.** `verbatim`.
- **Why.** The region and the claim are the same text; two readings of it would fork.
- **Source.** [verbatim.md](verbatim.md) "The comparison"; commit 887fb330; [schema.md](schema.md).
- **Enforcement.** `M532`, `M601`,
  `tests/metamorphic/test_cross_type.py::test_a_verbatim_pass_is_an_order_pass_on_each_side_of_its_content`.
  Documented difference (not a fork): a flat wrap and a footnote mark in the region are text (`vb-wrap-flat-is-text`,
  `vb-struck-glued` in [reader.md](reader.md)).

## Gold

### P14. Exact-by-construction gold only

- **Statement.** A gold claim is taken from a source exact by construction (a text layer, JATS, an authored page, a
  human review), never from a model panel alone, and carries its `derivation`; a source that is not exact for a type
  is barred from it (`no_excess_repeats` from a text layer that loses words).
- **Scope.** The gold of the published dataset and any new test.
- **Why.** A gold that is itself an estimate turns the benchmark into agreement with the estimator.
- **Source.** [building-tests.md](../contributors/building-tests.md) ("take the content from a source that is exact by
  construction"), `vocab.DERIVATIONS`.
- **Enforcement.** `tests/package/test_lint.py::test_no_excess_repeats_from_a_barred_source_is_a_hit`,
  `tests/package/test_lint.py::test_a_test_that_breaks_a_rule_is_a_hit_of_that_rule_alone`,
  `tests/package/test_lint.py::test_the_published_gold_has_no_lint_hit` (needs `OPB_DATASET`).
  Not covered: that a stated `derivation` is true.

### P15. The edit budget

- **Statement.** A text claim's budget is `k = min(stored, rule)`, where `stored` is the test's `max_diffs` and
  `rule` is from the page's conditions and the claim's length `G` in graphemes (CJK counted at half): `min(3, G // 25)`
  for a handwriting page, `min(2, G // 40)` for a degraded page, and 0 otherwise; a claim under 12 graphemes has
  budget 0.
- **Scope.** The gold of `present`, `order`, `table_cell` text claims (the types with a `max_diffs`).
  Math gets no edit budget: an equation claim (`present.latex`) is read at budget 0 as a whole expression (Hunter 12-12,
  via the OPB overseer; `M530`: a term added or a term before it fails; P9), so no `max_diffs` loosens it.
- **Why.** A budget forgives the noise of a source, never the content: it grows only where the page is hard to read,
  and with the claim's length.
- **Source.** Hunter 12-04, enforced 12-12 (stated by the OPB overseer; the gate is gatefix's work).
- **Enforcement.** Where a math claim starts and ends on the page is read by fixed boundaries, each a relation: primes written four ways (`M625`) and a claim quoted up to a point inside an open `$..$` span (`M627`); the term-boundary rule (an equation found only at a term boundary: a sentence-ending point, a `\text{}` or an em space that sets it apart, an array cell) is v1.2. Enforced as well by the strict gold lint rule `budget-rule` (a text claim's `max_diffs` above the rule `min(3, G // 25)` for a
  handwriting page, `min(2, G // 40)` for a degraded or rotated one, else 0, is a hit; a math claim is 0), planted rows in
  `tests/package/test_lint.py`. Today's related behaviour: a budget counts exact edits
  (M23a); a budget that reaches the cost of the whole claim is a load error
  (`tests/package/test_degenerate_claims.py::test_a_budget_that_reaches_the_cost_of_the_whole_claim_is_a_load_error`).

### P16. The fold

- **Statement.** The fold merges only one letter or mark drawn in two forms (encoding, width, ligature, regional
  form, a compatibility glyph that is its own decomposition: `™` is `TM`, `¼` is `1/4`, `½` is `\frac{1}{2}` is `1/2`),
  and layout that is not text (invisible characters, a wrap, footnote marks, leaders). It never folds which letter,
  script, case, notation, number format or value is written: `①` is not `1`, Greek folds only as `κ` in a Latin word,
  case is exact where the gold sets `exact_case`, `1,000` is not `1000`.
  Two kinds of equivalence are named and allowed. The dash family (hyphen, en dash, em dash, figure dash, minus) stays
  folded to `-`: one typesetting substitution across marks (Hunter 12-12, R2; its case rows are
  `text-dash`, `text-dash-sign-fold`). And a syntax equivalence, not a notation change: a typed caret exponent is a
  superscript (`10^2` is `10²` is `10<sup>2</sup>`), and a fraction written stacked, with a slash or as a glyph is one
  fraction (P22).
  Leaders are layout on both sides, in the gold and in the output, in a relation text and in cell content alike. The
  leader glyphs are the dots (`…` counts three; the middle dot `·` and the ideographic stop `。` are dots here) and the
  dash family: four or more dots (or dash glyphs) are layout, three or fewer are text (Hunter 12-12, via the OPB overseer; D6). In a locator
  (P24) a trailing leader run at the end of a locator cell is layout at any length (Hunter 12-12, option A); the
  claims keep four and three. Runs of
  underscores or equals signs of three or more are not leaders but fill lines, a separate concept folded
  symmetrically at weight three (`normalize._underscore_run_sp`, `M132`). Dots are the rule at the tip
  (`tests/reading/test_leader_content.py::test_a_mid_text_run_of_four_dots_is_the_gold_blank_but_three_are_content`,
  `tests/reading/test_leader_content.py::test_three_dots_ending_the_gold_stay_content`); the dash threshold
  (`chain.md` reads three dashes as a leader) and four ideographic stops between words (a strict xfail in
  `test_fold_and_case.py`) are listed under *Not yet principles*. Three stops are text of their own, not `...`,
  because `。` folds to `.` only between two digits (R3).
- **Scope.** The Id to Text fold (`reading/fold.py`) and every claim read through it.
- **Why.** The fold forgives how a thing is drawn, never what is written (P22).
- **Source.** Hunter 12-12 (the decisions of P11, P12, P22 and the fraction and enclosed-numeral decisions, gathered by
  the OPB overseer).
- **Status.** Signed: Hunter approved this wording 12-12.
- **Enforcement.**
  `tests/package/test_principles.py::test_every_fold_op_and_reader_rule_carries_a_principle_class` (every op of
  `fold.FOLD` is `same-mark` or `layout`, every reader rule also may be `token`; an op with no class fails),
  `tests/package/test_principles.py::test_an_op_with_no_class_fails_the_registry`, `lint:normalizer-home`, `M1a`, `M1b`.
  Idempotence proofs (folding twice is folding once) are owned by 1212-sonnet-proofs.
  The typed caret exponent is one syntax with `<sup>` and a Unicode superscript (rule `caret_exponent`, law
  `caret-is-superscript`): `M591` (a caret, a `<sup>` and a glyph power never flip a verdict), `M594` (the exponent
  boundary: `x²y` is not found as `x²`), its registry class (`caret_exponent` is `same-mark` in the
  fold-registry test above), and the ledger entries `caret-sup-glyph-equal` and
  `caret-exponent-boundary` (the regression ledger in `tests/regressions/`). The fold cuts are `M550`, `M551`, `M552`
  (gershayim, raised dot, ideographic marks), the joiner rule `M442`, the Turkish letters `M585`, and R3 for
  `。` and `、` (`M130`, `tests/metamorphic/test_gate1_B13.py`: `12。34` = `12.34` and `1、000` = `1,000` in `present`, `number`, `order`
  and `table_cell`, `a。b` is not `a.b`).

## Process

### P17. No test is skipped or xfailed without a written law

- **Statement.** A test is skipped, expected to fail, or collected out only for a reason written next to it and, for a
  scorer behaviour, a row of `known_deviations.json` (status, description, files). A skip is allowed only for a missing
  input (the dataset, saved outputs, git history, an optional package) and says which.
- **Scope.** `tests/`.
- **Why.** A skipped test is a promise the suite no longer keeps, and nobody sees it break.
- **Source.** Hunter 12-12 (the challenge, "no test skips without a written law"); [CERTIFICATE.md](../../tests/metamorphic/CERTIFICATE.md)
  (a deviation is a strict xfail, with its entry).
- **Enforcement.**
  `tests/metamorphic/test_certificate.py::test_each_status_matches_the_tests_xfail_marker`,
  `tests/metamorphic/test_certificate.py::test_every_deviation_cites_files_that_exist`,
  `lint:skip-without-reason` (a `skip`, `skipif` or `xfail` with no `reason=`; a runtime `pytest.skip` with no message).

### P18. Every behaviour change has a case row and a relation with a killed mutant

- **Statement.** A change to what the scorer reads gets a case row in the doc table (an I, B or P row), a relation in
  the certificate that states it, and a mutant of the scorer that the relation kills (`mutation_check.py`).
- **Scope.** `omni_parse_bench/` reading, chain and type code.
- **Why.** A rule with no case is undocumented; a case with no relation is not defended against a later edit.
- **Source.** Hunter 12-12 (the challenge); [tests/metamorphic/README.md](../../tests/metamorphic/README.md)
  ("Each of M126 ... was shown to fail when the scorer rule it pins is removed").
- **Enforcement.**
  `tests/package/test_scoring_reference.py::test_every_cited_case_exists`,
  `tests/package/test_scoring_reference.py::test_every_relation_and_case_the_cross_reference_names_exists`,
  `tests/metamorphic/test_certificate.py::test_every_mutation_names_a_relation_and_a_scorer_text_that_exists`,
  `lint:case-without-relation` (a case label added after the pinned baseline must be listed in
  `relation_cases.json`).
  Not covered: `mutation_check.py` is not run by CI (killed mutants are shown by hand); the baseline
  exempts the 1,327 cases written before this rule.

### P19. The docs agree with the code

- **Statement.** The case tables, counts and the schema table in `docs/scoring` are generated and equal what the code
  gives; a page cites only cases that exist.
- **Scope.** `docs/scoring`, `docs/counts.json`, the certificate.
- **Why.** A doc that disagrees with the scorer is read as the scorer's rule.
- **Source.** [style.md](../contributors/style.md) (the case tables, counts and columns are generated).
- **Enforcement.**
  `tests/package/test_scoring_reference.py::test_every_case_still_gives_what_it_claims`,
  `tests/package/test_scoring_reference.py::test_the_record_is_up_to_date`,
  `tests/package/test_scoring_reference.py::test_the_pages_show_the_record`,
  `tests/package/test_schema.py::test_the_page_shows_the_table`,
  `tests/package/test_doc_counts.py::test_the_markers_show_the_recorded_counts`,
  `tests/metamorphic/test_certificate.py::test_the_certificate_is_current`.

### P20. Normalization lives in `reading/`, `chain/` and `math/`

- **Statement.** A function that normalizes claim text (`casefold`, `lower`, `unicodedata.normalize`, `str.translate`)
  is written in `reading/`, `chain/` or the math reader `math/` (its own symbols) only; other modules call the reader's fold, so no type folds text its own way.
- **Scope.** `omni_parse_bench/` but `harness/`.
- **Why.** It is how a type's private reading appears (P1, P3).
- **Source.** Hunter 12-12 (the challenge: "a new text-normalizing function outside reading/ and chain/").
- **Enforcement.** `lint:normalizer-home` (a ratchet: the files that fold today outside `reading/`, `chain/` and `math/`
  are pinned with their counts; a new one, or a higher count, is a hit).

### P21. A threshold of these concepts is a named constant in its home module

- **Statement.** A number that sets a cap of a concept of P2 (a struck run's words and characters, a leader's run
  length, a mark's characters, a wrap or comb width) is a named constant in the concept's home module, used from
  there, never a literal at the place of use.
- **Scope.** `reading/`, `chain/`, `scorers/unit_tests/`.
- **Why.** A cap written twice is two caps after the next change.
- **Source.** Hunter 12-12 (the challenge: "a magic threshold ... that isn't a named constant in its home module").
- **Enforcement.** `lint:named-threshold` (the cap constants of P2 are defined only in the home module, and a
  comparison of a measured length of struck text against a bare literal is a hit).

### P22. Page fidelity

- **Statement.** Content is scored as printed: notation, number format, case and symbol choice are the page's, not the
  model's. A model that writes `1000` for `1,000`, `①` for `1`, a Latin `k` for a Greek `κ`, or another case for a
  printed one is read as different. Number notation stays exact (spelling decides: `1,000`, `1000`, `1.000` and `1,5`
  are four numbers). It is the parent of P11 (digit scripts), P12 (case) and the enclosed-numeral (`①` is not `1`) and
  Greek-`κ` decisions.
  One fold is allowed, a single fraction-notation equivalence: the slash form, the stacked form and the glyph are one
  fraction, in math and in plain text (`1/2` is `\frac{1}{2}` is `½`; `¼` is `1/4`).
- **Scope.** Every type that compares text, numbers or symbols.
- **Why.** A scorer that normalizes a notation credits a system for what the page does not say.
- **Source.** Hunter 12-12 (decision on D5, and the fraction equivalence, via the OPB overseer).
- **Enforcement.**
  `M12c` (a number matches its separators as written), `M438`, `M439` (digit scripts), `M15a` (exact case),
  `tests/metamorphic/test_script_spellings.py::test_another_digit_or_the_other_script_still_fails`,
  `tests/chain/test_digits_exact.py::test_the_documented_consequences`,
  `lint:numeric-normalizer` (a `float(`, `Decimal(` or separator-stripping `.replace` outside `reading/`, `chain/` and `math/`
  is a hit, except the pinned debt).
  `M583` (a Greek letter other than kappa is never its Latin look-alike, kappa is `k`), `M584` (an enclosed numeral is
  not its number), `M590` (a fraction in the slash, the stacked and the glyph form is one fraction; a date is not
  one), `M587` (a `blank_field` label reads these as `present` does). The stacked and slash forms also agree in math
  (`tests/math/test_latex_fraction_unicode.py::test_a_stacked_fraction_equals_its_slash_form_in_both_directions`).

### P23. Combs and footnote marks are optional on either reading

- **Statement.** A filled comb and a footnote mark are optional on either reading, under the rule of P10: for a
  positive claim a gold finds the page read with them and read without them; an `absent` test of gold text holds as
  printed; `no_invented_text` accepts either reading.
- **Scope.** Combs (`reading/reader/combs.py`) and footnote marks (P2), every type that reads page text.
- **Why.** A printed box per character or a note mark is layout, not content, and a model may write it either way.
- **Source.** Hunter 12-12 (D6, via the OPB overseer).
- **Enforcement.** `tests/reading/test_comb_fields.py::test_a_present_comb_is_its_characters_joined`,
  `tests/metamorphic/test_format_and_style.py::test_a_footnote_mark_after_the_answer_does_not_change_a_present_verdict`,
  `lint:predicate-home`.
  `M581` (inline markup on a comb box changes no verdict).
  `M601` (the either-reading law covers a comb of boxes and a footnote mark: a positive claim passes on either
  reading at every length). Registry relations that already prove a part of it: `M254` and `M255` (a stroke or low
  line after each letter is no change), `M270` and `M271` (a comb or a segmented field written joined, spaced or one
  per box), `M10c`, `M13c`, `M57b`, `M98`, `M289`, `M301`, `M370`, `M371`, `M505`, `M536` and `M576` (footnote marks
  and boxes in the types that read them).

### P24. Locators anchor, claims grade

- **Statement.** Text that only identifies where a claim is (a locator) is read with blanks free; the claimed text is
  read exactly at its point. A locator finds its place and is not scored as content: a blank the gold has and the page
  lacks, or the reverse, costs nothing in it, except between two digits (`10 20` is not `1020`); a footnote mark that
  ends it is free as in `present`; its words, letters and digits stay exact, and it takes no edit budget.
- **Scope.** The locators of a claim, in every type that has them:
  - `table_cell`: the relation texts (`headings`, `section`, `row_groups`, `top_heading`, `left_heading`,
    `right_heading` and the neighbours `up`, `down`, `left`, `right`), while the cell is the claim
    ([table_cell.md](table_cell.md)).
  - `format`: the context that places a span (the claim is the span's marks), and the negative form
    `locator_and_not_exists` ([schema.md](schema.md)).
  - `verbatim`: the two anchors (a copy at Words at token edges with no edits: case and the spaces of the anchor are
    free), while the content between them is the claim ([verbatim.md](verbatim.md), Anchors).
  - `blank_field`: the label and the stops that bound a field, while the field's value is the claim.
  Not covered: the two texts of an `order` test are both claimed, each at its own budget.
- **Why.** A locator carries no content of its own: a system that breaks a header or a label differently from the
  page has not misread the claim, and a claim never graded at the point it is written would score a layout choice.
- **Source.** The OPB overseer, 12-12 (the locator rows of the relation audit); the law is in table_cell.md and
  verbatim.md.
- **Enforcement.**
  `tests/tables/test_relation_locators.py::test_blanks_dropped_or_added_cost_nothing_in_a_relation`,
  `tests/tables/test_relation_locators.py::test_a_wrong_letter_in_a_relation_still_fails_at_no_budget`,
  `tests/tables/test_relation_locators.py::test_a_blank_between_digits_stays_exact_in_a_relation`,
  `tests/metamorphic/test_release_defects.py::test_a_footnote_mark_ending_a_locator_cell_is_free`, `M472`, `M473`,
  `tests/metamorphic/test_verbatim.py::test_an_anchor_is_found_however_it_is_spaced_or_styled_or_glued`.

### P25. A table nested in a cell is a table of its own

- **Statement.** A `<table>` inside a `<td>` or `<th>` holds its own rows, and only those: a cell is read once, by the
  table it belongs to. A neighbour of a cell (`down`, `right`, `up`, `left`, `end`) stays inside its table and ends at the
  table's edge, with nothing beyond it (the row after the table around is not below a nested cell). The cells of a nested
  table are under the `headings` over the cell that holds the table, in the table around it (and, outward, in the tables
  around that), before any heading of their own.
- **Scope.** `table_cell` (every relation and the headings, section and row groups), `blank_field`, `empty_cell_ratio`
  and every type that reads a table's cells ([table_cell.md](table_cell.md)).
- **Why.** A form or a report writes a table in a cell of another; reading the inner rows as rows of the outer table
  made a nested cell take its neighbours from the outer table (the wrong left heading, the next row of another table as
  the value below) and cost memory in proportion to the depth.
- **Source.** The OPB overseer, 12-12 (the B measurement of the tip: 75 verdicts that the old model failed and 7 that
  the heading inheritance fixed; the 12-run rescore of fb591c40 against 331d1fd7: 0 pass-to-fail, 70 fail-to-pass).
- **Enforcement.** `M569`, case rows `cell-nested-heading`, `cell-nested-heading-other`, `cell-nested-down-edge`
  ([table_cell.md](table_cell.md)), `tests/tables/test_deep_nesting.py`.

## The relations that prove the principles

The relations (`tests/metamorphic`) a principle rests on, as the certificate numbers them; the *Enforcement* line of each
principle lists them with their tests. P10: see the table below (its relations are owned by 1212-sonnet-quant and 1212-sonnet-strike; the
the old cliff relations (replaced by `M601`) described the two-word cap and are not proofs of it).

| Principle | Relations at this tip |
|---|---|
| P10 struck text is optional on either reading | `M601`, `M660` (absent), `M661` (math), `M641`, `M534` |
| P12 case | `M580` (a gold word of capitals folds, and is exact with `exact_case`), `M587` (`blank_field` agrees with `present`), `M15a` (exact case) |
| P15 edit budget | `M23a`, and for math `M530` |
| P16 the fold | `M550`, `M551`, `M552` (gershayim, raised dot, ideographic marks), `M442` (joiners), `M585` (Turkish), `M591`, `M594` (caret and exponent boundary), `M130` (full-width marks, R3), `M1a`, `M1b` |
| P22 page fidelity | `M583` (Greek other than kappa), `M584` (enclosed numerals), `M590` (fractions), `M587`, `M12c`, `M438`, `M439` |
| P23 combs and marks | `M581` (inline markup on a comb); candidate M571 for the either-reading rule (strict xfail until it is picked) |
| P24 locators anchor, claims grade | `M472`, `M473`, `tests/tables/test_relation_locators.py` |
| P25 a table nested in a cell is a table of its own | `M569` |

## Not yet principles

Left out because no source rules them yet: an exact policy for a gold `max_diffs`, the heading cap and the
struck/leader predicate rewrite (1212-sonnet-strike), the table-cell ratio matcher and the `#` mark
(1212-sonnet-unif), the leader glyph thresholds the code does not yet follow (dashes: chain.md reads three dashes as a leader, the
decision says four; middle dots and ideographic stops between words; 1212-sonnet-strike), the fold proofs (1212-sonnet-proofs), the vendored KaTeX (1212-sonnet-pykatex).
