# Round 9: EvoMemState-style read-time supersession links vs flat

**Experimental reference, not a validated default.**

Tests the read-time relational-state idea from EvoMemState (arXiv 2611.03743), without the RL part: a link list marks which memory record replaces which (SUPERSEDES; CONFLICTS_WITH supported but none found), and at read time a retrieved stale record gets its newest replacement pulled in ahead of it and is tagged as superseded. Code: `bench/supersession_links.py`, tests in `tests/test_supersession_links.py`.

## Result: FAIL (no gain over flat)
- Version `r9-sonnet55-iso-cc2.1.337`: answerer claude-sonnet-5-5 and grader claude-opus-5-5 through Claude Code 2.1.337, tools, MCP, hooks and memory files off; grader arm-blind, shuffled. Answer and grader prompts and flat retrieval code unchanged from round 8; corpus = round-8 corpus plus 14 newer memory records. Run Dec 4 2026, scored Dec 10 2026.
- Version guard: flat re-run on the round-8 set under the new CLI scored 26.5 vs 27.5 (delta -0.022, under the 0.10 threshold), so earlier comparisons stay valid.
- n = 44 frozen questions, written and sealed before any answers (HMAC with a private salt), no source reused from earlier rounds or the holdout: 21 ask which rule is current after a replacement, 23 are controls with no replacing record. Questions and data are private and not in this repo.

| arm | score / 44 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 28.0 | 0.636 |
| E supersession links at read time | 28.5 | 0.648 |

| pair | Δ accuracy | wins / losses | exact sign p |
|---|---|---|---|
| E vs A (bar Δ ≥ +0.15 and p < 0.05) | +0.011 | 1 / 0 | 1.0 |

- By bucket, E vs A: replacement questions +0.024 (1/0), controls 0.000 (0/0), recent +0.042 (1/0), old 0.000, single-hop 0.000, multi-hop +0.036 (1/0).
- Misses: flat 18 retrieval / 1 answer, E 18 / 0. Confident wrong answers: flat 4, E 3.
- Cost: prompt about +5% longer (mean 3,952 vs 3,774 chars), median answer latency about the same (2.15 s vs 2.21 s).
- Holdout stays sealed (only run at a confirmed pass).

## What this does and does not show
- Pre-registered prediction held: E = flat within noise. Retrieval is the binding limit. In both arms all gold sources reached the top 10 for only 11 of 44 questions, so handling stale records at read time can only help when the stale record is retrieved and its replacement is not.
- Real-world volume: 589 memory or ledger reads in 7 days of local agent transcripts. With a non-significant +0.011, expected extra correct recalls per week are about zero.
- Limits: one answer and one grade per item; answerer and grader are the same model family; 7 of the 21 replacement questions use newer records paraphrased from memory facts, not a raw export.
