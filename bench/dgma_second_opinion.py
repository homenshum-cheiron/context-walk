"""DGMA-style Decorrelation-Gated Memory Access (arXiv 2612.21999).

Read-side selective repair over a frozen memory store (no memory writes):
1. View v_f: standard word-level BM25 top-10 over record text (flat baseline).
2. View v_t: decorrelated second-opinion retrieval combining character 3-gram
   similarity, origin/date/entity matching, and same-origin/date window
   expansion via Reciprocal Rank Fusion (RRF).
3. Stratifier S(q) (Eq. 3): compares v_f and v_t answers via content-token
   overlap (threshold 0.6) and abstention detection -> {agree, rescue_t,
   keep_f, disagree, both_fail}.
4. Risk-tiered selective repair pi(q) (Eq. 5-6): locks agreed answers; rescues
   single abstentions gated by grounding g(a, E) >= 0.5; arbitrates
   disagreements with challenger grounding g_t >= 0.6; escalates both-fail or
   precondition violations (date/entity phi) to query-fanout session view v_s.
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

WORD_RE = re.compile(r"[a-z0-9][a-z0-9_.-]*")
CAP_ENTITY_RE = re.compile(r"\b[A-Z][a-zA-Z0-9_-]{2,}\b")
DATE_CUE_RE = re.compile(
    r"\b(when|what date|which date|what day|which day|what year|what month|how recently)\b",
    re.I,
)
DATE_IN_TEXT_RE = re.compile(
    r"\b(?:20\d{2}-\d{2}-\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2})\b",
    re.I,
)
ABSTAIN_RE = re.compile(
    r"(?:\bnot in (?:the )?(?:provided )?memory\b"
    r"|\bno (?:relevant )?memory\b"
    r"|\bcannot (?:be )?determin"
    r"|\bcan'?t (?:be )?determin"
    r"|\bnot (?:mentioned|stated|specified|found|covered|provided) in\b"
    r"|\binsufficient (?:information|evidence|context)\b"
    r"|\bdoes not (?:state|specify|mention|contain|indicate)\b"
    r"|\bunknown from (?:the )?(?:provided )?memory\b"
    r"|\bno information (?:available|provided|in memory)\b)",
    re.I,
)

STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "did", "do", "does", "for", "from", "had", "has", "have", "he",
    "her", "here", "his", "how", "i", "if", "in", "into", "is", "it", "its",
    "may", "might", "must", "no", "not", "now", "of", "on", "only", "or",
    "our", "out", "over", "per", "should", "so", "some", "such", "than",
    "that", "the", "their", "them", "then", "there", "these", "they", "this",
    "those", "to", "under", "up", "use", "used", "using", "was", "we", "were",
    "what", "when", "where", "which", "who", "why", "will", "with", "would",
    "you", "your", "current", "currently", "rule", "standing", "memory",
    "according", "provided", "based", "note", "notes", "record", "records",
}

SENTENCE_START_IGNORE: Set[str] = {
    "What", "When", "Where", "Which", "Who", "Why", "How", "Does", "Did",
    "Are", "Can", "Should", "Would", "Could", "Under", "According", "After",
    "Before", "For", "During", "If", "In", "On", "At", "The", "This", "That",
}


def content_tokens(text: str) -> Set[str]:
    """Normalized content tokens for overlap and grounding checks."""
    out: Set[str] = set()
    for w in WORD_RE.findall((text or "").lower()):
        w = w.strip(".,;:")
        if len(w) >= 2 and w not in STOPWORDS:
            out.add(w)
    return out


def is_abstention(answer: str) -> bool:
    """True when an answer abstains or is empty."""
    s = (answer or "").strip()
    if not s:
        return True
    return bool(ABSTAIN_RE.search(s))


def token_overlap(a: str, b: str) -> float:
    """DGMA Eq. 3 overlap: |T(a) & T(b)| / min(|T(a)|, |T(b)|)."""
    ta = content_tokens(a)
    tb = content_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def answers_match(a: str, b: str, threshold: float = 0.6) -> bool:
    """DGMA Eq. 3 fuzzy agreement check; abstentions match nothing."""
    if is_abstention(a) or is_abstention(b):
        return False
    return token_overlap(a, b) >= threshold


def grounding_score(answer: str, evidence_text: str) -> float:
    """DGMA Eq. 5 grounding: |W(a) & W(E)| / |W(a)|."""
    wa = content_tokens(answer)
    if not wa:
        return 0.0
    we = content_tokens(evidence_text)
    return len(wa & we) / len(wa)


def extract_entities(question: str) -> List[str]:
    """Extract proper-noun/entity tokens from a question."""
    raw = CAP_ENTITY_RE.findall(question or "")
    out: List[str] = []
    seen: Set[str] = set()
    for i, tok in enumerate(raw):
        if tok in SENTENCE_START_IGNORE and (i == 0 or (question or "").lstrip().startswith(tok)):
            continue
        low = tok.lower()
        if low not in STOPWORDS and low not in seen:
            seen.add(low)
            out.append(tok)
    return out


def check_preconditions(question: str, evidence_text: str) -> Tuple[bool, List[str]]:
    """DGMA Eq. 6 verifiable preconditions: date and entity checks."""
    missing: List[str] = []
    ev = evidence_text or ""
    ev_low = ev.lower()
    if DATE_CUE_RE.search(question or "") and not DATE_IN_TEXT_RE.search(ev):
        missing.append("date")
    entities = extract_entities(question)
    if entities:
        absent = [e for e in entities if e.lower() not in ev_low]
        if len(absent) > len(entities) // 2:
            missing.extend(f"entity:{e}" for e in absent)
    return (len(missing) == 0, missing)


def stratify(a_f: str, a_t: str, match_threshold: float = 0.6) -> str:
    """DGMA Eq. 3 + Eq. 5 risk stratification of (v_f, v_t)."""
    abs_f = is_abstention(a_f)
    abs_t = is_abstention(a_t)
    if abs_f and abs_t:
        return "both_fail"
    if abs_f and not abs_t:
        return "rescue_t"
    if not abs_f and abs_t:
        return "keep_f"
    if answers_match(a_f, a_t, threshold=match_threshold):
        return "agree"
    return "disagree"


def _trigrams(text: str) -> Set[str]:
    clean = re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()
    if len(clean) < 3:
        return {clean} if clean else set()
    return {clean[i : i + 3] for i in range(len(clean) - 2)}


def _format_line(rec: Dict[str, Any]) -> str:
    origin = (rec.get("origin") or "").split(" · ")[0][:60]
    return f"- ({rec.get('time', '?')}) [{origin}] {rec['text']}"


def _origin_key(rec: Dict[str, Any]) -> str:
    return (rec.get("origin") or "").split(" · ")[0].strip().lower()


def _date_key(rec: Dict[str, Any]) -> str:
    return str(rec.get("time") or "")[:10]


def _pack_lines(
    records: Sequence[Dict[str, Any]],
    max_records: int = 10,
    max_chars: int = 4200,
    chronological: bool = True,
) -> Tuple[str, List[str]]:
    selected = list(records[:max_records])
    if chronological:
        selected.sort(key=lambda r: (str(r.get("time") or ""), str(r.get("id") or "")))
    lines: List[str] = []
    kept_ids: List[str] = []
    total = 0
    for r in selected:
        ln = _format_line(r)
        if lines and total + len(ln) + 1 > max_chars:
            continue
        lines.append(ln)
        kept_ids.append(str(r.get("id") or ""))
        total += len(ln) + 1
    return "\n".join(lines), kept_ids


def build_second_opinion_view(
    question: str,
    corpus: Sequence[Dict[str, Any]],
    flat_ids: Optional[Sequence[str]] = None,
    k: int = 10,
    max_chars: int = 4200,
    rrf_k: int = 20,
) -> Dict[str, Any]:
    """Build DGMA decorrelated view v_t over the frozen corpus."""
    q_tri = _trigrams(question)
    q_toks = content_tokens(question)
    q_ents = [e.lower() for e in extract_entities(question)]
    n = len(corpus) or 1

    doc_toks: List[Set[str]] = []
    df: Dict[str, int] = {}
    for r in corpus:
        meta_text = f"{r.get('origin', '')} {r.get('time', '')} {r.get('text', '')}"
        ts = content_tokens(meta_text)
        doc_toks.append(ts)
        for w in ts:
            df[w] = df.get(w, 0) + 1

    tri_scores: List[Tuple[float, int]] = []
    ent_scores: List[Tuple[float, int]] = []
    for idx, (r, ts) in enumerate(zip(corpus, doc_toks)):
        meta_text = f"{r.get('origin', '')} {r.get('time', '')} {r.get('text', '')}"
        meta_low = meta_text.lower()
        rtri = _trigrams(meta_text)
        inter = len(q_tri & rtri)
        if inter > 0:
            dice = (2.0 * inter) / (len(q_tri) + len(rtri))
            tri_scores.append((dice, idx))

        es = 0.0
        for w in q_toks:
            if w in ts:
                es += math.log(1.0 + (n + 0.5) / (df.get(w, 0) + 0.5))
        for e in q_ents:
            if e in meta_low:
                es += 3.0
        if es > 0:
            ent_scores.append((es, idx))

    tri_scores.sort(key=lambda x: -x[0])
    ent_scores.sort(key=lambda x: -x[0])

    rrf: Dict[int, float] = {}
    for rank, (_, idx) in enumerate(tri_scores[:40], start=1):
        rrf[idx] = rrf.get(idx, 0.0) + 1.0 / (rrf_k + rank)
    for rank, (_, idx) in enumerate(ent_scores[:40], start=1):
        rrf[idx] = rrf.get(idx, 0.0) + 1.0 / (rrf_k + rank)

    ranked = sorted(rrf.items(), key=lambda x: -x[1])
    top_anchors = [idx for idx, _ in ranked[:4]]
    anchor_origins = {_origin_key(corpus[i]) for i in top_anchors if _origin_key(corpus[i])}
    anchor_dates = {_date_key(corpus[i]) for i in top_anchors if _date_key(corpus[i])}
    for idx, r in enumerate(corpus):
        ok = _origin_key(r)
        dk = _date_key(r)
        if ok and ok in anchor_origins and idx not in top_anchors:
            if q_toks & doc_toks[idx]:
                rrf[idx] = rrf.get(idx, 0.0) + 0.018
        elif dk and dk in anchor_dates and idx not in top_anchors:
            if len(q_toks & doc_toks[idx]) >= 2:
                rrf[idx] = rrf.get(idx, 0.0) + 0.012

    final_ranked = [corpus[idx] for idx, _ in sorted(rrf.items(), key=lambda x: -x[1])]
    packet, kept_ids = _pack_lines(final_ranked, max_records=k, max_chars=max_chars, chronological=True)
    flat_set = set(flat_ids or [])
    new_vs_flat = [i for i in kept_ids if i not in flat_set]
    return {
        "packet": packet,
        "kept_ids": kept_ids,
        "new_vs_flat": new_vs_flat,
        "changed": set(kept_ids) != flat_set,
    }


def build_escalation_view(
    question: str,
    corpus: Sequence[Dict[str, Any]],
    missing_preconditions: Sequence[str],
    seen_ids: Optional[Iterable[str]] = None,
    k: int = 12,
    max_chars: int = 5000,
) -> Dict[str, Any]:
    """Build DGMA Eq. 6 escalation / query-fanout view v_s for both-fail or phi=0."""
    q_toks = content_tokens(question)
    q_ents = [e.lower() for e in extract_entities(question)]
    missing_ents = [m.split(":", 1)[1].lower() for m in missing_preconditions if m.startswith("entity:")]
    need_date = "date" in missing_preconditions
    seen = set(seen_ids or [])

    scored: List[Tuple[float, int]] = []
    for idx, r in enumerate(corpus):
        meta = f"{r.get('origin', '')} {r.get('time', '')} {r.get('text', '')}"
        low = meta.lower()
        toks = content_tokens(meta)
        s = float(len(q_toks & toks))
        for e in missing_ents:
            if e in low:
                s += 6.0
        for e in q_ents:
            if e in low:
                s += 2.5
        if need_date and DATE_IN_TEXT_RE.search(meta):
            s += 2.0
        if str(r.get("id") or "") not in seen and s > 0:
            s += 1.5
        if s > 0:
            scored.append((s, idx))

    scored.sort(key=lambda x: (-x[0], str(corpus[x[1]].get("time") or "")))
    top_idxs = [idx for _, idx in scored[:3]]
    top_origins = {_origin_key(corpus[i]) for i in top_idxs if _origin_key(corpus[i])}
    picked: List[Dict[str, Any]] = [corpus[idx] for _, idx in scored[:k]]
    picked_ids = {str(r.get("id") or "") for r in picked}
    for r in corpus:
        if len(picked) >= k + 4:
            break
        rid = str(r.get("id") or "")
        if rid not in picked_ids and _origin_key(r) in top_origins:
            picked.append(r)
            picked_ids.add(rid)

    packet, kept_ids = _pack_lines(picked, max_records=k, max_chars=max_chars, chronological=True)
    return {"packet": packet, "kept_ids": kept_ids}


def select_dgma_answer(
    question: str,
    a_f: str,
    e_f: str,
    a_t: str,
    e_t: str,
    arbiter_fn: Optional[Callable[[str, str, str, str, str], str]] = None,
    escalate_fn: Optional[Callable[[str, List[str]], Tuple[str, str]]] = None,
    match_threshold: float = 0.6,
    rescue_grounding: float = 0.5,
    challenger_grounding: float = 0.6,
) -> Dict[str, Any]:
    """Apply DGMA Eq. 5 + Eq. 6 selective repair policy pi(q)."""
    tier = stratify(a_f, a_t, match_threshold=match_threshold)
    g_f = grounding_score(a_f, e_f)
    g_t = grounding_score(a_t, e_t)

    if tier == "agree":
        return {
            "tier": tier,
            "action": "lock_f",
            "answer": a_f,
            "source_view": "flat",
            "g_f": round(g_f, 3),
            "g_t": round(g_t, 3),
            "extra_calls": 0,
        }

    if tier == "rescue_t":
        if g_t >= rescue_grounding:
            return {
                "tier": tier,
                "action": "rescue_t",
                "answer": a_t,
                "source_view": "second_opinion",
                "g_f": round(g_f, 3),
                "g_t": round(g_t, 3),
                "extra_calls": 0,
            }
        if escalate_fn is not None:
            _, missing = check_preconditions(question, e_f + "\n" + e_t)
            a_s, e_s = escalate_fn(question, missing)
            g_s = grounding_score(a_s, e_s)
            if not is_abstention(a_s) and g_s >= rescue_grounding:
                return {
                    "tier": tier,
                    "action": "escalate_rescue_s",
                    "answer": a_s,
                    "source_view": "escalation",
                    "g_f": round(g_f, 3),
                    "g_t": round(g_t, 3),
                    "g_s": round(g_s, 3),
                    "extra_calls": 1,
                }
            return {
                "tier": tier,
                "action": "keep_abstain_after_escalate",
                "answer": a_f,
                "source_view": "flat",
                "g_f": round(g_f, 3),
                "g_t": round(g_t, 3),
                "g_s": round(g_s, 3),
                "extra_calls": 1,
            }
        return {
            "tier": tier,
            "action": "keep_abstain_low_g_t",
            "answer": a_f,
            "source_view": "flat",
            "g_f": round(g_f, 3),
            "g_t": round(g_t, 3),
            "extra_calls": 0,
        }

    if tier == "keep_f":
        phi_ok, missing = check_preconditions(question, e_f)
        if not phi_ok and escalate_fn is not None:
            a_s, e_s = escalate_fn(question, missing)
            phi_s_ok, _ = check_preconditions(question, e_s)
            g_s = grounding_score(a_s, e_s)
            if not is_abstention(a_s) and phi_s_ok and g_s >= challenger_grounding:
                return {
                    "tier": tier,
                    "action": "escalate_phi_s",
                    "answer": a_s,
                    "source_view": "escalation",
                    "g_f": round(g_f, 3),
                    "g_t": round(g_t, 3),
                    "g_s": round(g_s, 3),
                    "extra_calls": 1,
                }
            return {
                "tier": tier,
                "action": "keep_f_after_phi_escalate",
                "answer": a_f,
                "source_view": "flat",
                "g_f": round(g_f, 3),
                "g_t": round(g_t, 3),
                "g_s": round(g_s, 3),
                "extra_calls": 1,
            }
        return {
            "tier": tier,
            "action": "keep_f",
            "answer": a_f,
            "source_view": "flat",
            "g_f": round(g_f, 3),
            "g_t": round(g_t, 3),
            "extra_calls": 0,
        }

    if tier == "disagree":
        extra = 0
        choice = "A"
        if arbiter_fn is not None:
            choice = (arbiter_fn(question, a_f, e_f, a_t, e_t) or "A").strip().upper()
            extra = 1
        else:
            choice = "B" if (g_t >= challenger_grounding and g_t > g_f) else "A"
        if choice.startswith("B") and g_t >= challenger_grounding:
            return {
                "tier": tier,
                "action": "arbitrate_t",
                "answer": a_t,
                "source_view": "second_opinion",
                "g_f": round(g_f, 3),
                "g_t": round(g_t, 3),
                "extra_calls": extra,
            }
        return {
            "tier": tier,
            "action": "arbitrate_f",
            "answer": a_f,
            "source_view": "flat",
            "g_f": round(g_f, 3),
            "g_t": round(g_t, 3),
            "extra_calls": extra,
        }

    if escalate_fn is not None:
        _, missing = check_preconditions(question, e_f + "\n" + e_t)
        a_s, e_s = escalate_fn(question, missing)
        g_s = grounding_score(a_s, e_s)
        if not is_abstention(a_s) and g_s >= rescue_grounding:
            return {
                "tier": tier,
                "action": "escalate_both_fail_s",
                "answer": a_s,
                "source_view": "escalation",
                "g_f": round(g_f, 3),
                "g_t": round(g_t, 3),
                "g_s": round(g_s, 3),
                "extra_calls": 1,
            }
        return {
            "tier": tier,
            "action": "both_fail_keep_abstain",
            "answer": a_f,
            "source_view": "flat",
            "g_f": round(g_f, 3),
            "g_t": round(g_t, 3),
            "g_s": round(g_s, 3),
            "extra_calls": 1,
        }
    return {
        "tier": tier,
        "action": "both_fail_no_escalate",
        "answer": a_f,
        "source_view": "flat",
        "g_f": round(g_f, 3),
        "g_t": round(g_t, 3),
        "extra_calls": 0,
    }
