# Round 11: WorkMem-style canonical workspace memory + source-linked retrieval vs flat

**Experimental reference, not a validated default.**

Tests the Evolving Workspace Memory idea from WorkMem (arXiv 2612.20547, Secs. 4.2-4.4): separates raw dated Workspace Context records from Canonical Workspace Memory (84 reconciled per-topic "current requirements" notes linked to their supporting and superseded raw record IDs, built by an isolated session seeing only the raw corpus and decisions ledger). At read time, BM25 searches the canonical notes directly with an anchor-link bonus (`tau_n=1.5`, `anchor_tau=0.5`, `max_notes=3`, `link_bonus=1.0`), expands up to `max_linked=4` supporting raw records not already in the flat top-10 anchors, and prepends the matched notes and expanded raw records before the flat anchors under the same character cap (`min(4200, 1.2x flat)`). Code: `bench/workmem_notes.py`, tests in `tests/test_workmem_notes.py`.

## Result: FAIL (no gain over flat)
- Version `r11-sonnet55-iso-cc2.1.353`: answerer `claude-sonnet-5-5` and grader `claude-opus-5-5` through Claude Code `2.1.353` (default team subscription login, API keys unset; tools, MCP, hooks, and memory files off); grader arm-blind, seeded shuffle (seed 11). Answer and grader prompts and flat retrieval code unchanged from rounds 6-10; corpus = round-10 corpus plus 24 newer memory records. Run completed Dec 18 2026.
- Version guard: flat re-run on the frozen round-10 44-question set under Claude Code `2.1.353` scored `28.0 / 44` (`0.636`) vs round-10 flat `27.5 / 44` (`0.625`), delta `+0.011` (under the `0.10` threshold), so earlier comparisons stay valid and no rows are marked stale.
- n = 44 frozen questions, written by a separate session and verified by a separate verifier before any answers (HMAC-SHA256 with a private salt; 66 candidates -> 61 kept -> 44 main + 17 holdout), zero source overlap with earlier rounds or the holdout: 17 ask which rule is current after a replacement/amendment (group S), 27 are standing-rule controls (group M); 34 recent / 10 old; 29 single-hop / 15 multi-hop. Questions, golds, and memory data are private and not in this repo.

| arm | score / 44 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 35.0 | 0.795 |
| B workmem canonical notes + source expansion | 34.0 | 0.773 |

| pair | Δ accuracy | wins / losses | exact sign p | McNemar full-credit |
|---|---|---|---|---|
| B vs A (bar Δ ≥ +0.15 and p < 0.05) | -0.023 | 3 / 5 | 0.727 | 3 / 3 (p = 1.0) |

- By bucket, B vs A: replacement rules (S, n=17) `+0.029` (`2/1`, p=1.0), controls (M, n=27) `-0.056` (`1/4`, p=0.375), recent (n=34) `+0.029` (`3/2`, p=1.0), old (n=10) `-0.200` (`0/3`, p=0.25), single-hop (n=29) `-0.052` (`1/4`, p=0.375), multi-hop (n=15) `+0.033` (`2/1`, p=1.0).
- Misses: flat `7` retrieval / `5` answer; workmem `5` retrieval / `7` answer. Wrong-but-confident: flat `1`, workmem `1` (`2.3%` each).
- Cost: prompt `+12.8%` longer (mean `4,590` vs `4,070` chars; mean answer tokens `2,580` vs `2,349`, `+9.8%`), median answer latency roughly equal (`1.57 s` vs `1.61 s`), plus offline maintenance of 84 canonical workspace memory notes.
- Holdout (17 questions) stays sealed (only run at a confirmed pass).

## Premise check and what this shows
- Volume (observed, 7-day local transcript scan Dec 11-18 across 216 files, 1,000 user prompts): `1,427` memory/ledger tool calls per week (`1,241` Claude, `186` Codex).
- Expected gain (derived): `-0.023 × 1,427 ≈ -32.4` extra correct recalls/week (negative point estimate, indistinguishable from `0` at `p = 0.727`).
- Expected harm (derived): wrong-but-confident rate `1/44` (`2.3%`) in both arms -> `~32` wrong-but-confident recalls/week (`0` delta between arms).
- What happened: WorkMem's canonical notes and source-linked expansion changed `44/44` packets (mean `3.0` notes + `3.59` expanded raw records kept) and reduced retrieval misses from `7` to `5`, with a small positive tilt on evolved rules (S `+0.029`) and multi-hop (`+0.033`). However, prepending canonical summaries + expanded records under the fixed 4,200-char cap displaced older raw anchors on standing-rule controls (M `-0.056`, old `-0.200`), raising answer misses from `5` to `7` and adding `+9.8%` answer tokens for no net gain.
- Limits: one answer and one grade per item; answerer and grader are the same model family; lexical BM25 single-pass packet assembly rather than vector + multi-turn progressive disclosure; 24 of the corpus records are paraphrased from recent memory facts rather than a raw export.
