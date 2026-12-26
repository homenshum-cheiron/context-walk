# Round 15: DC-Ledger-style decision-critical ledger vs flat

**Experimental reference, not a validated default.**

Tests the decision-critical ledger mechanism from DC-Ledger, "DC-Bench: Does Agent Memory Keep What Decisions Depend On?" (arXiv 2612.01503): an offline, question-blind pass extracts structured ledger rows from stored memory records (decision key/topic, active rule/value/action, counterfactual "flips-if" clause naming the condition, exception, or replaced value under which a different action is correct, scope/date, source id), scores rows for decision-criticality (rule force, explicit flip condition, a later record on the same topic that changes the value, specificity), and keeps the highest-value rows (447 rows from 334 of 574 records; 244 rows carry a flip condition; 17 link to a later change on the same topic). At read time, the flat BM25 top-10 packet is kept in full and up to 6 query-matching ledger rows are appended as concise, source-cited lines under a 1,200-char ledger budget (44/44 packets received ledger rows; mean 1,065 ledger chars), so the ledger does not displace raw evidence. Code: `bench/dc_ledger.py`, tests in `tests/test_dc_ledger.py`.

## Result: FAIL (no gain over flat)
- Version `r15-sonnet55-iso-cc2.1.358-c9`: answerer `claude-sonnet-5-5` and grader `claude-opus-5-5` through Claude Code `2.1.358` (default team subscription login, API keys unset; tools, MCP, hooks, and memory files off); grader arm-blind, seeded shuffle (seed 15). Answer and grader prompts (`92a4f6a9` / `e1390e6c`) and flat retrieval code unchanged from rounds 6–14; corpus = `corpus9.json` (574 records: Round 14 `corpus8.json` 494 records + 80 qualifying workspace memory records). Run completed Dec 25 2026.
- Version guard: Claude Code `2.1.358` unchanged, corpus changed to `corpus9.json`, so flat was re-run on the frozen round-14 44-question set and scored `39.5 / 44` (`0.898`) vs round-14 flat `40.0 / 44` (`0.909`), delta `-0.011` (under the `0.10` threshold), so earlier comparisons stay valid and no rows are marked stale.
- n = 44 frozen questions, written by a separate session and verified by a separate verifier before any answers (HMAC-SHA256 with a private salt; 64 candidates -> 56 kept -> 44 main + 12 holdout), zero source overlap with earlier rounds or holdouts: 7 ask which rule is current after a replacement/amendment/dependency change (group S), 37 are standing-rule controls (group M); 5 recent / 39 old; 23 single-hop / 21 multi-hop. Questions, golds, and memory data are private and not in this repo.

| arm | score / 44 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 36.5 | 0.830 |
| B dc_ledger decision-critical ledger | 35.0 | 0.795 |

| pair | Δ accuracy | wins / losses | exact sign p | McNemar full-credit |
|---|---|---|---|---|
| B vs A (bar Δ ≥ +0.15 and p < 0.05) | -0.034 | 0 / 3 | 0.25 | 0 / 3 (p = 0.25) |

- By bucket, B vs A: replacement/dependency rules (S, n=7) `-0.071` (`0/1`, p=1.0), controls (M, n=37) `-0.027` (`0/2`, p=0.5), recent (n=5) `-0.100` (`0/1`, p=1.0), old (n=39) `-0.026` (`0/2`, p=0.5), single-hop (n=23) `-0.022` (`0/1`, p=1.0), multi-hop (n=21) `-0.048` (`0/2`, p=0.5).
- Misses: flat `3` retrieval / `6` answer; dc_ledger `4` retrieval / `8` answer. Wrong-but-confident: flat `1` (`2.3%`), dc_ledger `1` (`2.3%`).
- Cost: prompt `+14.6%` longer (mean `8,866` vs `7,739` chars; mean answer tokens `4,240` vs `3,784`, `+12.1%`; `$0.813` vs `$0.734` list-USD equivalent), median answer latency `-6.2%` (`2.06 s` vs `2.20 s`), zero extra answer LLM calls.
- Holdout (12 questions) stays sealed (only run at a confirmed pass).

## Premise check and what this shows
- Volume (observed, 7-day local transcript scan Dec 18–25 across 948 files, 1,625 user prompts): `1,838` memory/ledger tool calls per week.
- Expected gain (derived): `-0.034 × 1,838 ≈ -62.5` extra correct recalls/week point estimate, statistically indistinguishable from `0` (`0/3`, `p = 0.25`).
- Expected harm (derived): wrong-but-confident rate `1/44` (`2.3%`) in `dc_ledger` vs `1/44` (`2.3%`) in `flat` -> `0.0` wrong-but-confident recalls/week derived delta.
- What happened: the ledger appended rows to all `44` packets, but the appended rows mostly restated rules already present in the flat top-10 or surfaced neighbouring rules from other records. On the `3` discordant losses, the ledger answer kept a stale precondition or dropped a secondary detail that the flat answer included. Four questions in both arms are answerable only from run-ledger rows that are not part of the retrieval corpus, so both arms missed them equally.
- Limits: one answer and one grade per item; answerer and grader are the same model family; offline ledger extraction uses lexical/rule heuristics rather than the paper's LLM field selection over agent trajectories; the holdout has 12 questions, below the ~15–20 target, because 8 candidates were dropped in verification/freeze.
