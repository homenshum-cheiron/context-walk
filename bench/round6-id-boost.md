# Round 6: exact-match / ID boost retrieval arm

**Experimental reference, not a validated default.**

`bench/id_boost.py` is a small standard-library version of the rule: BM25 top-10, but records that contain an exact ID quoted in the question (run or lane IDs, digit-bearing hyphenated tokens) move to the front, at most 3 of them. Questions without an ID get plain BM25.

## Result: PASS on one pre-registered round (not confirmed)
- Version `r6-sonnet55-iso-cc2.1.333`: answerer claude-sonnet-5-5 and grader claude-opus-5-5, both through Claude Code 2.1.333 with tools, MCP, hooks and memory files off. The grader saw no arm labels and graded in a shuffled order. Answer and grader prompts are unchanged from the earlier rounds. Run on Nov 30 2026.
- n = 49 frozen questions, written and sealed before any answers (HMAC with a private salt): 18 questions about a run ledger that quote an exact run ID, and 31 questions about memory notes. Golds were checked against later ledger entries by a separate session. The questions and data are private and are not in this repo.

| arm | score / 49 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 27.5 | 0.561 |
| B ledger rows added to the corpus | 32.5 | 0.663 |
| C ID boost over B | 44.5 | 0.908 |

| pair | Δ accuracy | wins / losses | exact sign p |
|---|---|---|---|
| C vs A (primary; bar Δ ≥ +0.15 and p < 0.05) | +0.347 | 18 / 1 | 7.6e-5 |
| C vs B (the boost on its own) | +0.245 | 12 / 0 | 0.0005 |
| B vs A | +0.102 | 6 / 1 | 0.125 |

- By bucket, C vs A: ledger +1.000 (18/0), memory notes −0.032 (0/1), recent +0.680, old 0.000, single-hop +0.139, multi-hop +0.923. On memory notes C and B are identical (0/0).
- The one loss came from adding the ledger rows, not from the boost. Two added rows pushed the gold note out of the top 10, and the answerer said it did not know.
- Every miss in every arm was a retrieval miss: the gold was not in the top 10.
- Flat re-baselined on the new CLI against the earlier 56-question set: −0.009, under the 0.10 drift limit.

## Why this is not a default yet
- The result was designed in. Every ledger question quotes an ID that appears only in the ledger, and flat has no ledger. The evidence for the boost itself is C vs B, 12/0.
- In the last 7 days of local agent transcripts, 0 of 703 typed prompts quoted a run ID. Agents read the ledger files directly about 93 times a week. At that volume the expected real gain is close to zero unless lookups by ID go through memory retrieval.
- Each item got one answer and one grade, and the answerer and grader are the same model family. A second fresh pre-registered round is needed before this can be called confirmed. A sealed holdout set is still untouched.
- The closest paper is GrepMem, "Forget Freely, Grep Later" (arXiv:2611.25123): an append-only log plus regex search.
