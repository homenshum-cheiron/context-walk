# Round 8: confirm round for the exact-ID boost arm

**Experimental reference, not a validated default.**

Second fresh pre-registered round for the round-6 ID boost arm (`bench/id_boost.py`, rule unchanged since round 6).

## Result: CONFIRMED PASS on the pre-registered bar (boost vs flat); the boost's own share is not significant this round
- Version `r8-sonnet55-iso-cc2.1.336`: answerer claude-sonnet-5-5 and grader claude-opus-5-5 through Claude Code 2.1.336, tools, MCP, hooks and memory files off; grader arm-blind, shuffled. Answer and grader prompts, corpus, ledger snapshot and retrieval code unchanged from rounds 6-7. Run Dec 3 2026.
- Version guard: flat re-run on the round-7 set under the new CLI scored the same total (34.5 / 47, delta 0.000), so earlier comparisons stay valid.
- n = 46 frozen questions, written and sealed before any answers (HMAC with a private salt), none reusing a source from earlier rounds or the holdout: 14 quote an exact run ID from the run ledger, 32 are about memory notes. Questions and data are private and not in this repo.

| arm | score / 46 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 27.5 | 0.598 |
| B ledger rows added to the corpus | 35.5 | 0.772 |
| C ID boost over B | 38.0 | 0.826 |

| pair | Δ accuracy | wins / losses | exact sign p |
|---|---|---|---|
| C vs A (primary; bar Δ ≥ +0.15 and p < 0.05) | +0.228 | 15 / 4 | 0.019 |
| C vs B (the boost on its own) | +0.054 | 3 / 1 | 0.63 |
| B vs A | +0.174 | 12 / 4 | 0.077 |

- By bucket, C vs A: ledger +0.929 (14/0), memory notes −0.078 (1/4), recent +0.875 (11/0), old 0.000 (4/4). C vs B: ledger +0.179 (3/1), memory notes 0.000 (0/0).
- The 4 memory-note losses come from adding the ledger rows (B has the same 4), not from the boost.
- Misses: flat 21 retrieval / 0 answer, B 12 / 0, C 9 / 1. Confident wrong answers: 1 in each arm.
- Sealed 20-question holdout (run once, at this decision): flat 17.5, C 17.5, 0 wins / 0 losses. No holdout question quotes an ID, so it only shows no harm on ordinary memory questions.

## What this does and does not show
- Confirmed across two fresh rounds: putting the run ledger into memory retrieval and boosting exact-ID matches beats plain memory-note retrieval on questions that quote a run ID.
- Most of this round's gain comes from adding the ledger rows (B vs A +0.174). The boost on top was +0.245 (12/0) in round 6 but only +0.054 (3/1, not significant) here, so the boost's own effect is not confirmed.
- Real-world volume: in the last 7 days of local agent transcripts, 0 of 510 typed prompts quoted a run ID, and agents read the ledger files directly. Expected real gain at today's volume is close to zero.
- Each item got one answer and one grade, and the answerer and grader are the same model family.
