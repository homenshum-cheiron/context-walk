#!/usr/bin/env python3
"""DC-Ledger-style decision-critical ledger memory (arXiv 2612.01503).
Experimental reference, not a validated default.

Adapts DC-Ledger from "DC-Bench: Does Agent Memory Keep What Decisions Depend On?"
to a standing-rule workspace memory:

1. Offline, question-blind ledger construction. Each stored memory record is split into
   sentences. A sentence becomes a ledger row when it states a decision rule (an action the
   agent must / must not / should take, a default, a requirement) or a conditional that ties
   a value to an action. Each row records:
     - key: the decision topic (content terms of the sentence)
     - value: the active rule / action stated by the sentence
     - flips_if: the counterfactual -- the condition, exception, or replaced value under
       which a different action is correct ("unless", "except", "instead of", "only if",
       "if ...", "no longer", "changed to"), or "unresolved" when the record leaves it open
     - scope/date: the record date
     - source: the record id
   Rows are scored for decision-criticality (rule force, explicit flip condition, a later
   record on the same topic that changes the value, specificity) and the highest-value rows
   are kept. No question is read at this stage.
2. Read time. Start from the flat BM25 top-10 records, unchanged and in full. Then match the
   query against ledger rows (lexical overlap on key + value, plus a boost for rows whose
   source is already in the flat top-10 or that record a later change on a topic the flat
   top-10 covers) and append the best matching rows as concise, source-cited ledger lines
   under a bounded character budget, so the ledger never displaces raw evidence.

Differences from the paper: the paper's ledger is written and updated by an LLM over agent
trajectories; here rows are extracted with lexical/rule heuristics over stored memory notes,
and the ledger is appended to (not substituted for) flat retrieval. Standard library only.
"""
import math
import re
from collections import defaultdict

WORD = re.compile(r"[a-z0-9][a-z0-9_.-]*")
SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z\"'\(\[*-])|\s+(?=- )|\n+")

STOP = frozenset({
    "the", "and", "for", "that", "with", "from", "this", "are", "was", "were", "not",
    "but", "have", "has", "had", "will", "would", "can", "could", "should", "use", "using",
    "used", "only", "when", "into", "over", "also", "all", "any", "per", "via", "about",
    "more", "than", "then", "them", "they", "their", "there", "been", "being", "each",
    "such", "must", "need", "needs", "make", "made", "still", "just", "keep", "what",
    "which", "who", "how", "does", "did", "you", "your", "its", "our", "his", "her",
    "homen", "shum", "one", "out", "get", "got", "let", "may", "might", "where", "why",
})

RULE_CUES = re.compile(
    r"\b(must|must not|never|always|do not|don't|should|should not|shouldn't|shall|"
    r"requires?|required|default|prefer\w*|only|needs? to|has to|have to|avoid|"
    r"forbidden|not allowed|allowed|instead|rather than|use|keep|stop|skip)\b", re.I)
STRONG_RULE = re.compile(
    r"\b(must|must not|never|always|do not|don't|should not|shouldn't|forbidden|not allowed|"
    r"requires?|required|default)\b", re.I)
FLIP_CUES = re.compile(
    r"\b(unless|except(?:\s+when|\s+if|\s+for)?|instead of|rather than|only if|only when|"
    r"if|when|whenever|otherwise|no longer|changed (?:to|from)|switch(?:ed)? to|"
    r"replac\w*|supersed\w*|overrid\w*|until|without)\b", re.I)
CHANGE_CUES = re.compile(
    r"\b(no longer|changed (?:to|from)|switch(?:ed)? to|replac\w*|supersed\w*|overrid\w*|"
    r"instead of|now|updated|reversed?|deprecated)\b", re.I)
UNRESOLVED = re.compile(r"\b(tbd|to be decided|undecided|unclear|unknown|not decided|pending)\b", re.I)


def toks(text):
    return WORD.findall((text or "").lower())


def content(text):
    return {w for w in toks(text) if w not in STOP and len(w) > 2}


def sentences(text):
    out = []
    for s in SENT_SPLIT.split(text or ""):
        s = s.strip(" -*\t")
        if len(s) >= 25:
            out.append(s)
    return out


def _flip_clause(sent):
    """Return the counterfactual clause: what value/condition flips the action."""
    if UNRESOLVED.search(sent):
        return "unresolved"
    m = FLIP_CUES.search(sent)
    if not m:
        return ""
    clause = sent[m.start():].strip()
    # stop at a sentence-internal clause boundary if the clause is long
    cut = re.search(r"[;:]\s", clause[12:])
    if cut and cut.start() + 12 > 30:
        clause = clause[: cut.start() + 12]
    return clause[:160].strip()


def _topic_key(sent, n=6):
    seen = []
    for w in toks(sent):
        if w in STOP or len(w) <= 2 or w in seen:
            continue
        seen.append(w)
        if len(seen) >= n:
            break
    return " ".join(seen)


def _idf(docs):
    n = len(docs) or 1
    df = defaultdict(int)
    for d in docs:
        for w in d:
            df[w] += 1
    return {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}


def build_ledger(records, max_rows_per_record=3, keep_fraction=0.6):
    """Offline, question-blind: extract and select decision-critical ledger rows."""
    rows = []
    for rec in records:
        cands = []
        for sent in sentences(rec.get("text", "")):
            rule = RULE_CUES.search(sent)
            flip = FLIP_CUES.search(sent)
            if not rule and not flip:
                continue
            score = 0.0
            score += 2.0 if STRONG_RULE.search(sent) else (1.0 if rule else 0.0)
            score += 1.5 if flip else 0.0
            score += 1.0 if CHANGE_CUES.search(sent) else 0.0
            score += 0.5 if re.search(r"\d", sent) else 0.0
            cands.append({
                "source": rec["id"],
                "date": rec.get("time", "?"),
                "key": _topic_key(sent),
                "value": sent[:260],
                "flips_if": _flip_clause(sent),
                "terms": sorted(content(sent)),
                "score": score,
                "changed": bool(CHANGE_CUES.search(sent)),
            })
        cands.sort(key=lambda r: -r["score"])
        rows.extend(cands[:max_rows_per_record])

    # A later record on the same topic that states a change raises the value of both rows:
    # the distinction between old and new values is exactly what a decision depends on.
    by_date = sorted(range(len(rows)), key=lambda i: (rows[i]["date"], rows[i]["source"]))
    idf = _idf([set(r["terms"]) for r in rows])
    for a_pos, i in enumerate(by_date):
        ti = set(rows[i]["terms"])
        if not ti:
            continue
        for j in by_date[a_pos + 1:]:
            if rows[j]["source"] == rows[i]["source"] or not rows[j]["changed"]:
                continue
            tj = set(rows[j]["terms"])
            inter = ti & tj
            if len(inter) >= 2:
                w = sum(idf.get(x, 1.0) for x in inter) / max(1e-9, sum(idf.get(x, 1.0) for x in ti))
                if w >= 0.35:
                    rows[i]["score"] += 1.0
                    rows[j]["score"] += 1.0
                    rows[i].setdefault("later_change", rows[j]["source"])
                    break

    if not rows:
        return []
    ranked = sorted(rows, key=lambda r: (-r["score"], r["source"]))
    k = max(1, int(round(len(ranked) * keep_fraction)))
    kept = ranked[:k]
    # always keep rows that carry an explicit flip condition and a rule
    for r in ranked[k:]:
        if r["flips_if"] and r["score"] >= 3.0:
            kept.append(r)
    kept.sort(key=lambda r: (r["source"], -r["score"]))
    return kept


def _row_line(r):
    flip = r["flips_if"] or "(none stated)"
    later = f" | later-change: {r['later_change']}" if r.get("later_change") else ""
    return f"- [DC-LEDGER {r['source']} | {r['date']}] key: {r['key']} | rule: {r['value']} | flips-if: {flip}{later}"


def match_rows(ledger, query, flat_ids, corpus_by_id=None, max_rows=6):
    """Score ledger rows against the query; returns best rows (deterministic)."""
    q = content(query)
    flat = set(flat_ids)
    flat_terms = set()
    if corpus_by_id:
        for fid in flat_ids:
            rec = corpus_by_id.get(fid)
            if rec:
                flat_terms |= content(rec.get("text", ""))
    idf = _idf([set(r["terms"]) for r in ledger])
    scored = []
    for r in ledger:
        t = set(r["terms"])
        s = sum(idf.get(w, 1.0) for w in (q & t))
        if r["source"] in flat:
            s += 0.6 * sum(idf.get(w, 1.0) for w in (q & t)) + 0.3
        elif r.get("later_change") and r["later_change"] in flat:
            s += 0.8
        if r["changed"] and len(t & flat_terms) >= 3 and s > 0:
            s += 0.5
        if s <= 0:
            continue
        s += 0.15 * r["score"]
        scored.append((s, r))
    scored.sort(key=lambda x: (-x[0], x[1]["source"]))
    out = []
    per_src = defaultdict(int)
    for s, r in scored:
        if per_src[r["source"]] >= 2:
            continue
        per_src[r["source"]] += 1
        out.append(r)
        if len(out) >= max_rows:
            break
    return out


def assemble_dc_ledger_packet(flat_records, ledger, query, corpus, line_fn, ledger_budget=1200, max_rows=6):
    """Flat BM25 packet (unchanged, full) + bounded matching ledger block."""
    flat_lines = [line_fn(r) for r in flat_records]
    flat_ids = [r["id"] for r in flat_records]
    by_id = {r["id"]: r for r in corpus}
    rows = match_rows(ledger, query, flat_ids, by_id, max_rows=max_rows)
    block = []
    used = 0
    added = []
    for r in rows:
        ln = _row_line(r)
        if used + len(ln) + 1 > ledger_budget:
            continue
        block.append(ln)
        used += len(ln) + 1
        added.append(r["source"])
    pkt = "\n".join(flat_lines) + "\n"
    if block:
        pkt += "\nDECISION-CRITICAL LEDGER (concise rows; cite the source id):\n" + "\n".join(block) + "\n"
    meta = {
        "flat_ids": flat_ids,
        "ledger_srcs": added,
        "ledger_rows": len(block),
        "ledger_chars": used,
        "modified": bool(block),
    }
    return pkt, meta
