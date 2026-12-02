# Round 7: current-value resolution and grep over the raw log

**Experimental reference, not a validated default.**

Two retrieval arms from recent memory papers were tested against the same frozen questions, answerer and grader as round 6. Neither beat the ledger-rows baseline.

## Arms
- **D, current-value resolution** (idea from arXiv:2611.20927, rule-only adaptation, no model proposing facts): notes carrying a "superseded on <date>" marker are tagged as superseded, the replacing note is moved to the front tagged as current, and plain BM25 hits fill the rest.
- **E, grep over the raw log** (idea from arXiv:2611.25123, one fixed pass instead of an iterative agent search): keyword grep over the same records, ranked by how many distinct question terms match. No BM25 and no training.
- Baselines: A flat BM25 over memory notes; B the round-6 ledger write-back (reference).

## Result: FAIL for both (first pass, nothing confirmed)
- Version `r7-sonnet55-iso-cc2.1.334`: answerer claude-sonnet-5-5 and grader claude-opus-5-5 through Claude Code 2.1.334 with tools, MCP, hooks and memory files off. The grader saw no arm labels and graded in a shuffled order. Answer and grader prompts are unchanged from earlier rounds. Run on Dec 1 2026.
- n = 47 frozen questions, written and sealed before any answers (HMAC with a private salt): 35 about memory notes, 9 about run-ledger entries that quote a run ID, 3 about values that changed over time. Questions and data are private and are not in this repo.

| arm | score / 47 | accuracy |
|---|---|---|
| A flat | 34.5 | 0.734 |
| B ledger write-back (reference) | 39.0 | 0.830 |
| D current-value resolution | 39.0 | 0.830 |
| E grep over the raw log | 38.0 | 0.809 |

| pair | Δ accuracy | wins / losses | exact sign p |
|---|---|---|---|
| D vs A (primary; bar Δ ≥ +0.15 and p < 0.05) | +0.096 | 5 / 1 | 0.219 |
| E vs A (primary) | +0.074 | 8 / 3 | 0.227 |
| D vs B (D on its own) | 0.000 | 0 / 0 | 1.0 |
| E vs B | −0.021 | 5 / 5 | 1.0 |

- By bucket, D vs A: ledger +0.556 (5/0), memory notes −0.014 (0/1), changed-value 0.000 (n 3), recent +0.333, old +0.014. E vs A: ledger +0.556 (5/0), memory notes −0.043 (3/3), recent +0.375, old −0.029.
- All of the gain over flat comes from the ledger rows B already adds. D changed 2 of 47 retrieved packets and no score. E gave 3 confident wrong answers on memory-note questions; the other arms gave none.
- Flat re-baselined on the new CLI against the round-6 questions: 27.5 vs 27.5 (0.000), under the 0.10 drift limit.

## Why this changes nothing
- Only 3 questions were about changed values, because the supply of unused superseded pairs is exhausted. This round cannot say whether D works on supersession, only that on a natural mix it adds nothing over B.
- One answer and one grade per item; answerer and grader are the same model family. D and E are adaptations, not replications of the papers.
- In the last 7 days of local agent transcripts, 0 of 664 typed prompts quoted a run ID, so the expected real gain over the ledger baseline is about zero.
