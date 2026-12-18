# Round 10: TransMem-style transition-aware retrieval vs flat

**Experimental reference, not a validated default.**

Tests the transition-aware retrieval idea from TransMem (arXiv 2611.10683): explicit transition records (`old -> new`, typed as `reverse`, `replace`, `amend`, `override`, or `narrow`) are indexed alongside flat memory records; at read time, BM25 top-10 anchors expand via relevance-gated transition walks (`tau_c=0.05`, `delta_c=0.10`, `gamma=0.5`, max 4 starts / 3 hops / 6 total) and accepted verbalized transitions are prepended before the anchors under the same character cap (`min(4200, 1.2x flat)`). Code: `bench/transition_expansion.py`, tests in `tests/test_transition_expansion.py`.

## Result: FAIL (no gain over flat)
- Version `r10-sonnet55-iso-cc2.1.352`: answerer `claude-sonnet-5-5` and grader `claude-opus-5-5` through Claude Code `2.1.352` (Dec 16 guard answers on `2.1.351`, final 2 guard grades on `2.1.352`), tools, MCP, hooks and memory files off; grader arm-blind, seeded shuffle (seed 10). Answer and grader prompts and flat retrieval code unchanged from rounds 6-9; corpus = round-9 corpus plus 20 newer memory records. Started Dec 16 2026 (paused when host went offline), completed Dec 17 2026.
- Version guard: flat re-run on the frozen round-9 44-question set under the new CLI scored `28.0 / 44` (`0.636`) vs round-9 flat `28.0 / 44` (`0.636`), delta `+0.000` (under the `0.10` threshold), so earlier comparisons stay valid and no rows are marked stale.
- n = 44 frozen questions, written by a separate session and verified by a separate verifier before any answers (HMAC-SHA256 with a private salt; 66 candidates -> 57 kept -> 44 main + 13 holdout), zero source overlap with earlier rounds or the holdout: 16 ask which rule is current after a replacement/amendment (group S), 28 are standing-rule controls (group M); 18 recent / 26 old; 32 single-hop / 12 multi-hop. Questions, golds, and memory data are private and not in this repo.

| arm | score / 44 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 27.5 | 0.625 |
| B transmem transition expansion | 27.0 | 0.614 |

| pair | Δ accuracy | wins / losses | exact sign p | McNemar full-credit |
|---|---|---|---|---|
| B vs A (bar Δ ≥ +0.15 and p < 0.05) | -0.011 | 1 / 1 | 1.0 | 0 / 1 (p = 1.0) |

- By bucket, B vs A: replacement rules (S, n=16) `-0.062` (`0/1`, p=1.0), controls (M, n=28) `+0.018` (`1/0`, p=1.0), recent (n=18) `0.000` (`0/0`), old (n=26) `-0.019` (`1/1`, p=1.0), single-hop (n=32) `+0.016` (`1/0`, p=1.0), multi-hop (n=12) `-0.083` (`0/1`, p=1.0).
- Misses: flat `17` retrieval / `3` answer; transmem `17` retrieval / `4` answer. Wrong-but-confident: flat `2`, transmem `2` (`4.5%` each).
- Cost: prompt `+8.9%` longer (mean `4,321` vs `3,966` chars; mean answer tokens `2,492` vs `2,323`, `+7.3%`), median answer latency roughly equal (`2.08 s` vs `2.12 s`), plus offline maintenance of 89 transition records.
- Holdout (13 questions) stays sealed (only run at a confirmed pass).

## Premise check and what this shows
- Volume (observed, 7-day local transcript scan Dec 9-16 across 279 files, 1,006 user prompts): `1,363` memory/ledger tool calls per week.
- Expected gain (derived): `-0.011 × 1,363 ≈ -15.5` extra correct recalls/week (negative point estimate, indistinguishable from `0` at `p = 1.0`).
- Expected harm (derived): wrong-but-confident rate `2/44` (`4.5%`) in both arms -> `~62` wrong-but-confident recalls/week (`0` delta between arms).
- Binding limit confirmed again: even with 89 curated transitions changing `34/44` packets (mean `2.52` transitions kept), free-gate gold-in-context only moved from `19/44` to `20/44` (S: `4/16 -> 5/16`, M: `15/28 -> 15/28`), and retrieval misses stayed `17/17`. Prepending transition summaries adds `+7.3%` answer tokens without overcoming BM25's inability to surface missing anchors in the first place.
- Limits: one answer and one grade per item; answerer and grader are the same model family; 20 of the corpus records are paraphrased from recent memory facts rather than a raw export.

