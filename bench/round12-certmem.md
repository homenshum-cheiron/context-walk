# Round 12: CertMem-style versioned key constraints and certain-answer retrieval vs flat

**Experimental reference, not a validated default.**

Tests the certain-answer memory mechanism from CertMem (arXiv 2612.24625): stores extracted facts as versioned entries under canonical key constraints, partial priority ordering by source authority and valid time, explicit supersessions/retractions, and upstream dependency rules (108 canonical keys, 360 versions, 90 multi-version keys; built by an isolated session seeing only the raw corpus and decisions ledger). At read time, BM25 + anchor-link overlap selects up to 3 keys (`tau=1.5`, `anchor_tau=0.5`, `link_bonus=1.0`), computes preferred repairs to label each key either `[CERTAIN]` (unique maximal active version with no stale or uncertain upstream dependency) or `[NOT DETERMINED]` (partial-order conflict or upstream dependency change), expands up to 3 supporting raw records not already in the flat top-10 anchors, and prepends the resolutions and expanded records under the shared character cap (`min(4200, 1.2x flat)`). Code: `bench/certmem_certain.py`, tests in `tests/test_certmem_certain.py`.

## Result: FAIL (no gain over flat)
- Version `r12-sonnet55-iso-cc2.1.356`: answerer `claude-sonnet-5-5` and grader `claude-opus-5-5` through Claude Code `2.1.356` (default team subscription login, API keys unset; tools, MCP, hooks, and memory files off); grader arm-blind, seeded shuffle (seed 12). Answer and grader prompts (`92a4f6a9` / `e1390e6c`) and flat retrieval code unchanged from rounds 6-11; corpus = round-11 corpus plus 17 newer memory records (414 total). Run completed Dec 22 2026.
- Version guard: flat re-run on the frozen round-11 44-question set under Claude Code `2.1.356` scored `35.0 / 44` (`0.795`) vs round-11 flat `35.0 / 44` (`0.795`), delta `0.000` (under the `0.10` threshold), so earlier comparisons stay valid and no rows are marked stale.
- n = 44 frozen questions, written by a separate session and verified by a separate verifier before any answers (HMAC-SHA256 with a private salt; 64 candidates -> 57 kept -> 44 main + 13 holdout), zero source overlap with earlier rounds or holdouts: 8 ask which rule is current after a replacement/amendment (group S), 36 are standing-rule controls (group M); 36 recent / 8 old; 32 single-hop / 12 multi-hop. Questions, golds, and memory data are private and not in this repo.

| arm | score / 44 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 39.0 | 0.886 |
| B certmem versioned certain-answer retrieval | 39.5 | 0.898 |

| pair | Δ accuracy | wins / losses | exact sign p | McNemar full-credit |
|---|---|---|---|---|
| B vs A (bar Δ ≥ +0.15 and p < 0.05) | +0.011 | 1 / 1 | 1.0 | 1 / 1 (p = 1.0) |

- By bucket, B vs A: replacement rules (S, n=8) `-0.062` (`0/1`, p=1.0), controls (M, n=36) `+0.028` (`1/0`, p=1.0), recent (n=36) `+0.014` (`1/1`, p=1.0), old (n=8) `0.000` (`0/0`, p=1.0), single-hop (n=32) `+0.031` (`1/0`, p=1.0), multi-hop (n=12) `-0.042` (`0/1`, p=1.0).
- Misses: flat `4` retrieval / `2` answer; certmem `4` retrieval / `2` answer. Wrong-but-confident: flat `0`, certmem `0` (`0.0%` each).
- Cost: prompt `+6.9%` longer (mean `4,494` vs `4,203` chars; mean answer tokens `2,589` vs `2,378`, `+8.9%`), median answer latency `+5.1%` (`1.85 s` vs `1.76 s`), plus offline maintenance of 108 versioned keys (360 versions).
- Holdout (13 questions) stays sealed (only run at a confirmed pass).

## Premise check and what this shows
- Volume (observed, 7-day local transcript scan Dec 15-22 across 616 files, 1,560 user prompts): `1,910` memory/ledger tool calls per week.
- Expected gain (derived): `+0.011 × 1,910 ≈ +21.0` extra correct recalls/week point estimate, statistically indistinguishable from `0` (`1/1`, `p = 1.0`).
- Expected harm (derived): wrong-but-confident rate `0/44` (`0.0%`) in both arms -> `~0` wrong-but-confident recalls/week (`0` delta between arms).
- What happened: CertMem modified `44/44` packets (mean `3.0` keys + `2.14` expanded raw records kept; `69` CERTAIN and `63` NOT_DETERMINED tags). Source expansion rescued 1 standing-rule control (`M +0.028`), while an overly cautious `NOT_DETERMINED` tag caused a half-credit hedge on 1 evolved-rule question (`S -0.062`). Because flat already abstained cleanly on its 4 retrieval misses (`0` wrong-but-confident), CertMem's abstention mechanism had no wrong-but-confident error budget to reduce and added `+8.9%` answer tokens for no significant gain.
- Limits: one answer and one grade per item; answerer and grader are the same model family; single-pass lexical BM25 retrieval rather than multi-turn or dense retrieval; 17 newest corpus records are paraphrased memory facts rather than a raw export.

