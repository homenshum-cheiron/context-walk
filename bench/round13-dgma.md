# Round 13: DGMA-style decorrelation-gated memory access vs flat

**Experimental reference, not a validated default.**

Tests the read-side selective repair mechanism from DGMA, "A Second Opinion for Memory" (arXiv 2612.21999): leaves the memory store frozen (zero memory writes) and pairs flat word-level BM25 top-10 (`v_f`) with a decorrelated second-opinion retrieval view (`v_t`, combining character 3-gram similarity, origin/date/entity IDF, and same-origin/date window expansion via RRF, chronological packing, `4,200` char cap). A label-free stratifier `S(q)` compares the two answers by content-token overlap (`>= 0.6`) and abstention detection: agreed answers are locked to `v_f` with zero extra calls, single abstentions are rescued when grounding `g_t >= 0.5`, disagreements go to an evidence-only arbiter (`claude-sonnet-5-5`) requiring challenger grounding `g_t >= 0.6`, and joint failures or verifiable date/entity precondition violations escalate to a query-fanout session view (`v_s`). Code: `bench/dgma_second_opinion.py`, tests in `tests/test_dgma_second_opinion.py`.

## Result: FAIL (no gain over flat)
- Version `r13-sonnet55-iso-cc2.1.357`: answerer `claude-sonnet-5-5` and grader `claude-opus-5-5` through Claude Code `2.1.357` (default team subscription login, API keys unset; tools, MCP, hooks, and memory files off); grader arm-blind, seeded shuffle (seed 13). Answer and grader prompts (`92a4f6a9` / `e1390e6c`), flat retrieval code, and corpus (`corpus7.json`, 414 records) unchanged from Round 12. Run completed Dec 23 2026.
- Version guard: flat re-run on the frozen round-12 44-question set under Claude Code `2.1.357` scored `39.5 / 44` (`0.898`) vs round-12 flat `39.0 / 44` (`0.886`), delta `+0.011` (under the `0.10` threshold), so earlier comparisons stay valid and no rows are marked stale.
- n = 44 frozen questions, written by a separate session and verified by a separate verifier before any answers (HMAC-SHA256 with a private salt; 64 candidates -> 60 kept -> 44 main + 16 holdout), zero source overlap with earlier rounds or holdouts: 4 ask which rule is current after a replacement/amendment (group S), 40 are standing-rule controls (group M); 24 recent / 20 old; 31 single-hop / 13 multi-hop. Questions, golds, and memory data are private and not in this repo.

| arm | score / 44 | accuracy |
|---|---|---|
| A flat BM25 over memory notes | 31.5 | 0.716 |
| B dgma decorrelation-gated second-opinion access | 31.5 | 0.716 |

| pair | Δ accuracy | wins / losses | exact sign p | McNemar full-credit |
|---|---|---|---|---|
| B vs A (bar Δ ≥ +0.15 and p < 0.05) | 0.000 | 0 / 0 | 1.0 | 0 / 0 (p = 1.0) |

- By bucket, B vs A: replacement rules (S, n=4) `0.000` (`0/0`, p=1.0), controls (M, n=40) `0.000` (`0/0`, p=1.0), recent (n=24) `0.000` (`0/0`, p=1.0), old (n=20) `0.000` (`0/0`, p=1.0), single-hop (n=31) `0.000` (`0/0`, p=1.0), multi-hop (n=13) `0.000` (`0/0`, p=1.0).
- Misses: flat `8` retrieval / `6` answer; dgma `7` retrieval / `7` answer. Wrong-but-confident: flat `0`, dgma `0` (`0.0%` each).
- Cost (full multi-view accounting, `v_f + v_t + repair`): prompt `2.32×` longer (mean `9,594` vs `4,133` chars; mean answer tokens `5,340` vs `2,337`, `+128.5%`; `$1.025` vs `$0.451` list-USD equivalent), median answer latency `2.07×` (`3.51 s` vs `1.69 s`, `+107.5%`), using `52` DGMA-specific calls (`44` `v_t` + `8` arbiter calls, within the `88`-call cap).
- Holdout (16 questions) stays sealed (only run at a confirmed pass).

## Premise check and what this shows
- Volume (observed, 7-day local transcript scan Dec 16-23 across 681 files, 1,498 user prompts): `1,651` memory/ledger tool calls per week.
- Expected gain (derived): `0.000 × 1,651 = 0.0` extra correct recalls/week (`0/0`, `p = 1.0`).
- Expected harm (derived): wrong-but-confident rate `0/44` (`0.0%`) in both arms -> `~0` wrong-but-confident recalls/week (`0` delta between arms).
- What happened: `44/44` second-opinion (`v_t`) packets differed from flat (mean `5.14` new records per packet). The stratifier locked `36/44` agreed answers (`lock_f`, 0 repair calls) and routed `8/44` disagreements to the evidence-only arbiter (`6` kept flat, `2` switched to `v_t`, scoring identically to flat: `0` wins, `0` losses). Because flat already achieved `0` wrong-but-confident errors and most misses were shared retrieval misses where neither lexical view found a missing record, a second lexical view + arbitration more than doubled answer tokens (`+128.5%`) and latency (`+107.5%`) for zero accuracy gain.
- Limits: one answer and one grade per item; answerer and grader are the same model family; both `v_f` and `v_t` are lexical/metadata views over a 414-record corpus rather than dense embeddings over multi-session dialogue transcripts.
