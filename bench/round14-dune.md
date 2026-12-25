# Round 14: DUNE-style evidence-graph update propagation vs flat

**Experimental reference, not a validated default.**

Tests the derived-memory update propagation mechanism from DUNE, "Keeping Derived Memories Consistent with Changing Facts" (arXiv 2612.03740): maps stored memory records to proposition nodes with evidence-derived validity priors (`v_hat_i`), extracts four offline question-blind edge types (`supports`, `contradicts`, `depends_on`, `supersedes`: 494 nodes, 50 supports, 24 contradicts, 14 depends_on, 25 supersedes), and solves DUNE's two-stage convex projected-gradient-descent propagation over `[0, 1]^n` (Stage 1 validity `v*`, Stage 2 currentness `c*` holding `v*` fixed), yielding 24 nodes with propagated `c* < 0.65`. At read time, for any flat BM25 top-10 anchor with `c* < 0.65`, the retriever traces `supersedes` and transitive `depends_on -> supersedes` chains to pull in up to 3 active updating sources and annotates stale/derived-stale entries under a `4,200`-char cap. Code: `bench/dune_evidence_graph.py`, tests in `tests/test_dune_evidence_graph.py`.

## Result: FAIL (no gain over flat)
- Version `r14-sonnet55-iso-cc2.1.358-c8`: answerer `claude-sonnet-5-5` and grader `claude-opus-5-5` through Claude Code `2.1.358` (default team subscription login, API keys unset; tools, MCP, hooks, and memory files off); grader arm-blind, seeded shuffle (seed 14). Answer and grader prompts (`92a4f6a9` / `e1390e6c`) and flat retrieval code unchanged from rounds 6–13; corpus = `corpus8.json` (494 records: Round 12/13 `corpus7.json` 414 records + 80 newer workspace memory records). Run completed Dec 24 2026.
- Version guard: flat re-run on the frozen round-13 44-question set under Claude Code `2.1.358` scored `31.5 / 44` (`0.716`) vs round-13 flat `31.5 / 44` (`0.716`), delta `0.000` (under the `0.10` threshold), so earlier comparisons stay valid and no rows are marked stale.
- n = 44 frozen questions, written by a separate session and verified by a separate verifier before any answers (HMAC-SHA256 with a private salt; 64 candidates -> 61 kept -> 44 main + 17 holdout), zero source overlap with earlier rounds or holdouts: 9 ask which rule is current after a replacement/amendment/dependency change (group S), 35 are standing-rule controls (group M); 25 recent / 19 old; 34 single-hop / 10 multi-hop. Questions, golds, and memory data are private and not in this repo.

| arm | score / 44 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 40.0 | 0.909 |
| B dune evidence-graph update propagation | 39.5 | 0.898 |

| pair | Δ accuracy | wins / losses | exact sign p | McNemar full-credit |
|---|---|---|---|---|
| B vs A (bar Δ ≥ +0.15 and p < 0.05) | -0.011 | 0 / 1 | 1.0 | 0 / 1 (p = 1.0) |

- By bucket, B vs A: replacement/dependency rules (S, n=9) `-0.056` (`0/1`, p=1.0), controls (M, n=35) `0.000` (`0/0`, p=1.0), recent (n=25) `0.000` (`0/0`, p=1.0), old (n=19) `-0.026` (`0/1`, p=1.0), single-hop (n=34) `0.000` (`0/0`, p=1.0), multi-hop (n=10) `-0.050` (`0/1`, p=1.0).
- Misses: flat `4` retrieval / `1` answer; dune `4` retrieval / `2` answer. Wrong-but-confident: flat `0` (`0.0%`), dune `2` (`4.5%`).
- Cost: prompt `-41.6%` shorter due to the `4,200`-char packet cap vs uncapped flat top-10 on longer memory records (mean `4,456` vs `7,634` chars; mean answer tokens `2,525` vs `3,735`, `-32.4%`; `$0.506` vs `$0.724` list-USD equivalent), median answer latency `+0.8%` (`2.30 s` vs `2.28 s`), zero extra answer LLM calls.
- Holdout (17 questions) stays sealed (only run at a confirmed pass).

## Premise check and what this shows
- Volume (observed, 7-day local transcript scan Dec 17–24 across 826 files, 1,554 user prompts): `1,804` memory/ledger tool calls per week.
- Expected gain (derived): `-0.011 × 1,804 ≈ -20.5` extra correct recalls/week point estimate, statistically indistinguishable from `0` (`0/1`, `p = 1.0`).
- Expected harm (derived): wrong-but-confident rate `2/44` (`4.5%`) in `dune` vs `0/44` (`0.0%`) in `flat` -> `+82.0` wrong-but-confident recalls/week derived delta (small-sample estimate at `n = 44`).
- What happened: DUNE modified `9/44` packets (`8` newly expanded update records pulled in, `9` stale/derived-stale annotations). Because flat already scored `40.0/44` (`0.909`) with `0` wrong-but-confident errors on this corpus and workspace memory notes rarely store multi-hop derived conclusions whose premise changed without updating the note, DUNE's update propagation yielded `0` wins, while the `4,200`-char packet cap dropped tail context on longer notes, causing `1` S-bucket loss and `2` wrong-but-confident errors.
- Limits: one answer and one grade per item; answerer and grader are the same model family; offline edge extraction uses lexical/cue heuristics rather than a per-pair LLM dependency parser; `dune` enforced a `4,200`-char cap while `flat` kept full top-10 records.
