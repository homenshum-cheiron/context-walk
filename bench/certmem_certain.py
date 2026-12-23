"""CertMem-style versioned key-constraint and certain-answer retrieval (arXiv 2612.24625).

Implements read-time certain-answer resolution over a versioned memory store:
- Facts are grouped under canonical keys with source authority, valid_time,
  explicit supersessions/retractions, and upstream dependency links.
- A partial priority order (explicit supersession, status, valid_time, authority)
  identifies maximal versions across all preferred repairs.
- If a unique maximal active version dominates all others and all upstream
  dependencies are certain and not newer than the version, the key is CERTAIN.
- Otherwise the key is NOT_DETERMINED (due to partial-order conflict, retraction,
  or upstream dependency change) and the packet explicitly surfaces the conflict
  and reason so the answerer avoids wrong-but-confident guesses.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

AUTHORITY_RANK: dict[str, int] = {
    "owner_direct": 4,
    "teammate_decision": 3,
    "observed_fact": 2,
    "inferred_note": 1,
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


def _auth_rank(version: dict[str, Any]) -> int:
    return AUTHORITY_RANK.get(str(version.get("authority") or ""), 0)


def _valid_time(version: dict[str, Any]) -> str | None:
    t = version.get("valid_time")
    if not t or str(t).lower() in ("null", "none", "unknown", "undated"):
        return None
    return str(t).strip()


def dominates(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Return True iff version a strictly dominates version b in every preferred repair."""
    if a is b:
        return False
    a_status = str(a.get("status") or "active").lower()
    b_status = str(b.get("status") or "active").lower()
    if a_status in ("superseded", "retracted"):
        return False
    if b_status in ("superseded", "retracted"):
        return True

    b_src = str(b.get("source_id") or "")
    if b_src and b_src in (a.get("supersedes") or []):
        return True

    ta, tb = _valid_time(a), _valid_time(b)
    ra, rb = _auth_rank(a), _auth_rank(b)

    if ta is None or tb is None:
        return False

    if ta > tb and ra >= rb:
        return True
    if ta == tb and ra > rb:
        return True
    return False


def resolve_key(
    key_name: str,
    store_by_key: dict[str, dict[str, Any]],
    _stack: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Compute the certain-answer resolution for a canonical key."""
    entry = store_by_key.get(key_name)
    if not entry:
        return {
            "key": key_name,
            "verdict": "NOT_DETERMINED",
            "reason": "missing_key",
            "winner": None,
            "candidates": [],
            "superseded": [],
            "dep_issues": [],
        }

    versions = list(entry.get("versions") or [])
    active = [v for v in versions if str(v.get("status") or "active").lower() == "active"]
    if not active:
        return {
            "key": key_name,
            "verdict": "NOT_DETERMINED",
            "reason": "all_retracted_or_superseded",
            "winner": None,
            "candidates": [],
            "superseded": versions,
            "dep_issues": [],
        }

    maximal = [v for v in active if not any(dominates(other, v) for other in active if other is not v)]
    if not maximal:
        maximal = active

    dep_issues: list[str] = []
    if key_name not in _stack:
        next_stack = _stack | {key_name}
        for v in maximal:
            vt = _valid_time(v)
            for dep_key in v.get("depends_on") or []:
                if dep_key not in store_by_key or dep_key in next_stack:
                    continue
                dep_res = resolve_key(dep_key, store_by_key, next_stack)
                if dep_res["verdict"] != "CERTAIN":
                    dep_issues.append(f"{dep_key}:{dep_res['reason']}")
                else:
                    dep_winner = dep_res["winner"]
                    dep_t = _valid_time(dep_winner) if dep_winner else None
                    if dep_t and vt and dep_t > vt:
                        dep_issues.append(f"{dep_key}:updated_after({dep_t}>{vt})")

    if len(maximal) == 1 and not dep_issues:
        winner = maximal[0]
        superseded = [v for v in versions if v is not winner]
        return {
            "key": key_name,
            "verdict": "CERTAIN",
            "reason": "unique_preferred_repair",
            "winner": winner,
            "candidates": maximal,
            "superseded": superseded,
            "dep_issues": [],
        }

    reason = "partial_order_conflict" if len(maximal) > 1 else "dependency_changed"
    return {
        "key": key_name,
        "verdict": "NOT_DETERMINED",
        "reason": reason,
        "winner": None,
        "candidates": maximal,
        "superseded": [v for v in versions if v not in maximal],
        "dep_issues": sorted(set(dep_issues)),
    }


def _bm25_scores(query_tokens: list[str], docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    n = len(docs)
    if n == 0 or not query_tokens:
        return [0.0] * n
    avgdl = sum(len(d) for d in docs) / n or 1.0
    df: Counter[str] = Counter()
    for d in docs:
        for tok in set(d):
            df[tok] += 1
    q_counts = Counter(query_tokens)
    scores: list[float] = []
    for d in docs:
        tf = Counter(d)
        dl = len(d)
        s = 0.0
        for tok in q_counts:
            if tok not in tf:
                continue
            idf = math.log(1.0 + (n - df[tok] + 0.5) / (df[tok] + 0.5))
            num = tf[tok] * (k1 + 1.0)
            den = tf[tok] + k1 * (1.0 - b + b * dl / avgdl)
            s += idf * (num / den)
        scores.append(s)
    return scores


def select_certmem_keys(
    query: str,
    store_keys: list[dict[str, Any]],
    anchor_ids: list[str],
    tau: float = 1.5,
    anchor_tau: float = 0.5,
    link_bonus: float = 1.0,
    max_keys: int = 3,
) -> list[tuple[dict[str, Any], float]]:
    """Rank and select CertMem keys by BM25 + anchor-source overlap."""
    if not store_keys:
        return []
    anchor_set = set(anchor_ids)
    q_toks = tokenize(query)
    docs: list[list[str]] = []
    for entry in store_keys:
        parts = [
            str(entry.get("key") or "").replace("_", " "),
            str(entry.get("topic") or ""),
            " ".join(entry.get("aliases") or []),
            " ".join(str(v.get("value") or "") for v in (entry.get("versions") or [])),
        ]
        docs.append(tokenize(" ".join(parts)))

    base_scores = _bm25_scores(q_toks, docs)
    ranked: list[tuple[dict[str, Any], float]] = []
    for entry, sc in zip(store_keys, base_scores):
        srcs = {str(v.get("source_id") or "") for v in (entry.get("versions") or [])}
        linked = bool(srcs & anchor_set)
        total = sc + (link_bonus if linked else 0.0)
        if sc >= tau or (linked and sc >= anchor_tau):
            ranked.append((entry, total))

    ranked.sort(key=lambda x: (-x[1], str(x[0].get("key") or "")))
    return ranked[:max_keys]


def format_resolution(res: dict[str, Any]) -> str:
    """Format one key's certain-answer resolution as a compact prompt line."""
    key = res["key"]
    if res["verdict"] == "CERTAIN" and res["winner"]:
        w = res["winner"]
        wt = _valid_time(w) or "undated"
        sup = [str(v.get("source_id") or "") for v in res["superseded"] if v.get("source_id")]
        sup_txt = f" (supersedes: {','.join(sup[:4])})" if sup else ""
        return f"[CERTAIN | {key} | {w.get('source_id')} ({wt})]: {w.get('value')}{sup_txt}"

    cands = res.get("candidates") or []
    parts = [
        f"{c.get('source_id')} ({_valid_time(c) or 'undated'}): {c.get('value')}"
        for c in cands[:3]
    ]
    dep_txt = f" deps={','.join(res['dep_issues'][:3])}" if res.get("dep_issues") else ""
    return (
        f"[NOT DETERMINED | {key} | reason={res['reason']}{dep_txt}]: "
        + " VS ".join(parts)
        + " -> Do not guess one winner; state that the answer is not determined and why."
    )


def build_certmem_packet(
    query: str,
    flat_anchors: list[dict[str, Any]],
    flat_lines: list[str],
    store_keys: list[dict[str, Any]],
    records_by_id: dict[str, dict[str, Any]],
    max_keys: int = 3,
    max_linked: int = 3,
    max_chars_cap: int = 4200,
) -> dict[str, Any]:
    """Assemble the CertMem-augmented context packet within the shared char budget."""
    flat_text = "\n".join(flat_lines)
    budget = min(max_chars_cap, max(len(flat_text) + 400, int(len(flat_text) * 1.2)))
    anchor_ids = [str(r.get("id") or "") for r in flat_anchors]
    anchor_set = set(anchor_ids)

    store_by_key = {str(e["key"]): e for e in store_keys if "key" in e}
    selected = select_certmem_keys(query, store_keys, anchor_ids, max_keys=max_keys)

    cert_lines: list[str] = []
    resolutions: list[dict[str, Any]] = []
    extra_ids: list[str] = []
    for entry, _score in selected:
        res = resolve_key(str(entry["key"]), store_by_key)
        resolutions.append(res)
        cert_lines.append(format_resolution(res))
        for v in ([res["winner"]] if res["winner"] else res["candidates"]):
            sid = str(v.get("source_id") or "")
            if sid and sid not in anchor_set and sid in records_by_id and sid not in extra_ids:
                extra_ids.append(sid)

    extra_ids = extra_ids[:max_linked]
    extra_lines: list[str] = []
    for sid in extra_ids:
        rec = records_by_id[sid]
        extra_lines.append(f"[{rec['id']} | {rec.get('time') or 'undated'}] {rec['text']}")

    out_lines: list[str] = []
    used = 0
    kept_keys: list[str] = []
    kept_extra: list[str] = []
    kept_anchors: list[str] = []

    def try_add(line: str) -> bool:
        nonlocal used
        need = len(line) + (1 if out_lines else 0)
        if used + need > budget:
            return False
        out_lines.append(line)
        used += need
        return True

    for res, line in zip(resolutions, cert_lines):
        if try_add(line):
            kept_keys.append(res["key"])

    for sid, line in zip(extra_ids, extra_lines):
        if try_add(line):
            kept_extra.append(sid)

    for rec, line in zip(flat_anchors, flat_lines):
        if try_add(line):
            kept_anchors.append(str(rec.get("id") or ""))

    packet = "\n".join(out_lines) if out_lines else flat_text
    return {
        "packet": packet,
        "changed": packet != flat_text,
        "kept_keys": kept_keys,
        "kept_extra": kept_extra,
        "kept_anchors": kept_anchors,
        "resolutions": [
            {"key": r["key"], "verdict": r["verdict"], "reason": r["reason"]}
            for r in resolutions
            if r["key"] in kept_keys
        ],
    }

