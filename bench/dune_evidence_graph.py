#!/usr/bin/env python3
"""DUNE-style Derived Memory Updating through Networked Evidence (arXiv 2612.03740).
Experimental reference, not a validated default.

Implements Section 4 of DUNE ("Keeping Derived Memories Consistent with Changing Facts"):
1. Evidence Graph Construction (Sec. 4.1): maps stored memory records to proposition nodes with
   evidence-derived validity priors v_hat_i, and extracts four directed/undirected edge types:
   - supports (i, j): compatible corroborating evidence
   - contradicts (i, j): incompatible polarity/values at the same effective time
   - depends_on (d, p): derived conclusion/workflow d relies on premise p
   - supersedes (u, o): newer record u replaces/overrides older record o on the same topic
2. Full-Graph Update Propagation (Sec. 4.2): solves two convex projected-gradient-descent
   objectives over [0, 1]^n:
   - Stage 1 (validity v*):
       L_v(v) = lambda_v * sum (v_i - v_hat_i)^2
                + w_sup * sum [v_i - v_j]_+^2
                + w_con * sum [v_i + v_j - 1]_+^2
   - Stage 2 (currentness c*, holding v* fixed):
       L_c(c; v*) = lambda_c * sum (c_i - 1)^2
                    + w_dep * sum [c_d - c_p]_+^2
                    + w_sus * sum [v*_u + c_o - 1]_+^2
3. Read-Time Propagation Retrieval: starts from flat BM25 top-10 anchors; for any retrieved anchor
   whose propagated currentness c*_i falls below stale_threshold (either directly superseded or
   transitively invalidated via depends_on chains), pulls in the active superseding source(s) and
   annotates stale/derived-stale entries under the shared character budget.

Differences from the paper: lexical/rule-based offline edge extraction over workspace memory
records (no LLM dependency parser per pair); single-pass packet assembly over lexical BM25.
Standard library only.
"""
import math
import re
from collections import defaultdict

WORD = re.compile(r"[a-z0-9][a-z0-9_.-]*")
ID_REF = re.compile(r"\b([FL]\d{3,4})\b")

STOP = frozenset({
    "the", "and", "for", "that", "with", "from", "this", "are", "was", "were", "not",
    "but", "have", "has", "had", "will", "would", "can", "could", "should", "use", "using",
    "used", "only", "when", "into", "over", "also", "all", "any", "per", "via", "about",
    "more", "than", "then", "them", "they", "their", "there", "been", "being", "each",
    "such", "must", "need", "needs", "make", "made", "still", "just", "keep", "run",
    "homen", "shum", "agent", "agents", "work", "file", "files", "note", "notes",
})

SUPERSEDE_CUES = re.compile(
    r"\b(supersed\w*|replac\w*|instead of|no longer|switch\w* to|moved to|"
    r"changed from|changed to|override\w*|overrid\w*|deprecat\w*|revers\w*|"
    r"retired|stopped using|drop\w* in favor|now uses?|new default|updated to|"
    r"as of 2026-1[12]|rather than|not anymore)\b",
    re.I,
)

DERIVED_CUES = re.compile(
    r"\b(therefore|because|based on|so that|so we|downstream|workflow|checklist|"
    r"playbook|runbook|follow\w* the|depends on|requires|given that|since |"
    r"implies|consequently|plan:|steps:|default:|routine|handoff|template)\b",
    re.I,
)

NEG_CUES = re.compile(
    r"\b(never|do not|don't|cannot|can't|no longer|avoid|forbid\w*|disable\w*|"
    r"stop\w*|block\w*|without|off|false|skip\w*|reject\w*)\b",
    re.I,
)


def toks(text):
    return [w for w in WORD.findall((text or "").lower()) if len(w) >= 3 and w not in STOP]


def parse_date(t):
    m = re.search(r"(20\d\d-\d\d-\d\d)", str(t or ""))
    return m.group(1) if m else ""


def validity_prior(rec):
    origin = str(rec.get("origin", "")).lower()
    rid = str(rec.get("id", ""))
    if rid.startswith("L") or "ledger" in origin or "decision" in origin:
        return 0.95
    if parse_date(rec.get("time", "")):
        return 0.85
    return 0.75


def _idf_map(docs):
    n = len(docs) or 1
    df = defaultdict(int)
    for d in docs:
        for w in set(d):
            df[w] += 1
    return {w: math.log((n + 1.0) / (c + 0.5)) + 1.0 for w, c in df.items()}


def _weighted_jaccard(sa, sb, idf):
    if not sa or not sb:
        return 0.0
    inter = sa & sb
    if not inter:
        return 0.0
    num = sum(idf.get(w, 1.0) for w in inter)
    den = sum(idf.get(w, 1.0) for w in (sa | sb))
    return num / den if den > 0 else 0.0


def _weighted_containment(sub, sup, idf):
    if not sub or not sup:
        return 0.0
    inter = sub & sup
    if not inter:
        return 0.0
    num = sum(idf.get(w, 1.0) for w in inter)
    den = sum(idf.get(w, 1.0) for w in sub)
    return num / den if den > 0 else 0.0


def build_evidence_graph(
    records,
    supersede_sim=0.14,
    depend_sim=0.12,
    support_sim=0.20,
    contradict_sim=0.18,
    max_edges_per_node=4,
):
    """Build a DUNE evidence graph from memory records (question-blind).

    Returns a dict with keys:
      nodes: list of {idx, id, time, origin, v_hat}
      id_to_idx: {record_id: idx}
      edges: {supports: [(i,j)], contradicts: [(i,j)], depends_on: [(d,p)], supersedes: [(u,o)]}
    """
    n = len(records)
    token_lists = [toks(r.get("text", "")) for r in records]
    token_sets = [set(tl) for tl in token_lists]
    idf = _idf_map(token_lists)
    dates = [parse_date(r.get("time", "")) for r in records]
    has_sup_cue = [bool(SUPERSEDE_CUES.search(r.get("text", ""))) for r in records]
    has_der_cue = [bool(DERIVED_CUES.search(r.get("text", ""))) for r in records]
    has_neg = [bool(NEG_CUES.search(r.get("text", ""))) for r in records]

    nodes = []
    id_to_idx = {}
    for i, r in enumerate(records):
        rid = str(r.get("id", f"N{i}"))
        id_to_idx[rid] = i
        nodes.append({
            "idx": i,
            "id": rid,
            "time": dates[i],
            "origin": r.get("origin", ""),
            "v_hat": validity_prior(r),
        })

    # Inverted index over informative tokens to avoid O(n^2) noise on huge corpora
    postings = defaultdict(list)
    for i, ts in enumerate(token_sets):
        for w in ts:
            if idf.get(w, 0.0) >= (1.5 if n >= 20 else 0.0):
                postings[w].append(i)

    cand_pairs = set()
    for i, ts in enumerate(token_sets):
        co = defaultdict(int)
        for w in ts:
            if idf.get(w, 0.0) < (1.5 if n >= 20 else 0.0):
                continue
            plist = postings[w]
            if len(plist) > 80:
                continue
            for j in plist:
                if j > i:
                    co[j] += 1
        for j, cnt in co.items():
            if cnt >= 3:
                cand_pairs.add((i, j))

    # Explicit ID references always create candidate pairs
    explicit_refs = set()
    for i, r in enumerate(records):
        for ref_id in ID_REF.findall(r.get("text", "")):
            j = id_to_idx.get(ref_id)
            if j is not None and j != i:
                explicit_refs.add((i, j))
                a, b = (i, j) if i < j else (j, i)
                cand_pairs.add((a, b))

    sup_cands = defaultdict(list)   # u -> [(score, o)]
    dep_cands = defaultdict(list)   # d -> [(score, p)]
    supp_cands = defaultdict(list)  # i -> [(score, j)]
    con_edges = []

    for i, j in sorted(cand_pairs):
        sim = _weighted_jaccard(token_sets[i], token_sets[j], idf)
        c_ij = _weighted_containment(token_sets[i], token_sets[j], idf)
        c_ji = _weighted_containment(token_sets[j], token_sets[i], idf)
        di, dj = dates[i], dates[j]

        # Explicit ID citation: i references j
        if (i, j) in explicit_refs and di >= dj:
            if has_sup_cue[i]:
                sup_cands[i].append((max(sim, 0.5) + 0.3, j))
            else:
                dep_cands[i].append((max(sim, 0.4) + 0.3, j))
            continue
        if (j, i) in explicit_refs and dj >= di:
            if has_sup_cue[j]:
                sup_cands[j].append((max(sim, 0.5) + 0.3, i))
            else:
                dep_cands[j].append((max(sim, 0.4) + 0.3, i))
            continue

        # Time-ordered pairs
        if di and dj and di != dj:
            older, newer = (i, j) if di < dj else (j, i)
            pol_flip = (has_neg[older] != has_neg[newer])
            if sim >= supersede_sim and (has_sup_cue[newer] or (pol_flip and sim >= 0.32)):
                sup_cands[newer].append((sim + (0.15 if has_sup_cue[newer] else 0.0), older))
            elif (sim >= depend_sim or _weighted_containment(token_sets[older], token_sets[newer], idf) >= 0.45) and has_der_cue[newer] and not pol_flip:
                dep_cands[newer].append((max(sim, _weighted_containment(token_sets[older], token_sets[newer], idf)), older))
            elif sim >= support_sim and not pol_flip:
                supp_cands[older].append((sim, newer))
        else:
            # Same-date or undated pairs
            pol_flip = (has_neg[i] != has_neg[j])
            if sim >= contradict_sim and pol_flip:
                con_edges.append((i, j))
            elif sim >= support_sim and not pol_flip:
                supp_cands[i].append((sim, j))
            elif max(c_ij, c_ji) >= 0.50 and not pol_flip:
                if c_ij >= c_ji and has_der_cue[j]:
                    dep_cands[j].append((c_ij, i))
                elif c_ji > c_ij and has_der_cue[i]:
                    dep_cands[i].append((c_ji, j))

    supersedes = []
    for u, lst in sup_cands.items():
        lst.sort(reverse=True)
        for _, o in lst[:max_edges_per_node]:
            supersedes.append((u, o))

    sup_set = set(supersedes)
    depends_on = []
    for d, lst in dep_cands.items():
        lst.sort(reverse=True)
        for _, p in lst[:max_edges_per_node]:
            if (d, p) not in sup_set and (p, d) not in sup_set:
                depends_on.append((d, p))

    supports = []
    for i, lst in supp_cands.items():
        lst.sort(reverse=True)
        for _, j in lst[:max_edges_per_node]:
            supports.append((i, j))

    return {
        "nodes": nodes,
        "id_to_idx": id_to_idx,
        "edges": {
            "supports": supports,
            "contradicts": con_edges,
            "depends_on": depends_on,
            "supersedes": supersedes,
        },
    }


def _clip01(x):
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def propagate_updates(
    graph,
    lambda_v=1.0,
    lambda_c=0.5,
    w_sup=1.0,
    w_con=2.0,
    w_dep=4.0,
    w_sus=4.0,
    max_iters=250,
    tol=1e-6,
):
    """Solve DUNE's two-stage convex update propagation (Sec. 4.2) via projected gradient descent.

    Stage 1 minimizes L_v(v) over [0, 1]^n.
    Stage 2 holds v* fixed and minimizes L_c(c; v*) over [0, 1]^n.
    Returns (v_star, c_star) as lists of floats in [0, 1].
    """
    nodes = graph["nodes"]
    n = len(nodes)
    if n == 0:
        return [], []

    v_hat = [float(nd["v_hat"]) for nd in nodes]
    e_sup = graph["edges"]["supports"]
    e_con = graph["edges"]["contradicts"]
    e_dep = graph["edges"]["depends_on"]
    e_sus = graph["edges"]["supersedes"]

    # Stage 1: validity v*
    v = [1.0] * n
    # Lipschitz bound for L_v gradient
    deg_v = [0.0] * n
    for i, j in e_sup:
        deg_v[i] += 2.0 * w_sup
        deg_v[j] += 2.0 * w_sup
    for i, j in e_con:
        deg_v[i] += 2.0 * w_con
        deg_v[j] += 2.0 * w_con
    lip_v = 2.0 * lambda_v + (max(deg_v) if deg_v else 0.0)
    lr_v = 1.0 / max(lip_v, 1.0)

    for _ in range(max_iters):
        grad = [2.0 * lambda_v * (v[i] - v_hat[i]) for i in range(n)]
        for i, j in e_sup:
            diff = v[i] - v[j]
            if diff > 0.0:
                g = 2.0 * w_sup * diff
                grad[i] += g
                grad[j] -= g
        for i, j in e_con:
            diff = v[i] + v[j] - 1.0
            if diff > 0.0:
                g = 2.0 * w_con * diff
                grad[i] += g
                grad[j] += g
        max_step = 0.0
        for i in range(n):
            nv = _clip01(v[i] - lr_v * grad[i])
            step = abs(nv - v[i])
            if step > max_step:
                max_step = step
            v[i] = nv
        if max_step < tol:
            break

    # Stage 2: currentness c* holding v* fixed
    c = [1.0] * n
    deg_c = [0.0] * n
    for d, p in e_dep:
        deg_c[d] += 2.0 * w_dep
        deg_c[p] += 2.0 * w_dep
    for _, o in e_sus:
        deg_c[o] += 2.0 * w_sus
    lip_c = 2.0 * lambda_c + (max(deg_c) if deg_c else 0.0)
    lr_c = 1.0 / max(lip_c, 1.0)

    for _ in range(max_iters):
        grad = [2.0 * lambda_c * (c[i] - 1.0) for i in range(n)]
        for d, p in e_dep:
            diff = c[d] - c[p]
            if diff > 0.0:
                g = 2.0 * w_dep * diff
                grad[d] += g
                grad[p] -= g
        for u, o in e_sus:
            diff = v[u] + c[o] - 1.0
            if diff > 0.0:
                grad[o] += 2.0 * w_sus * diff
        max_step = 0.0
        for i in range(n):
            nc = _clip01(c[i] - lr_c * grad[i])
            step = abs(nc - c[i])
            if step > max_step:
                max_step = step
            c[i] = nc
        if max_step < tol:
            break

    return v, c


def find_updating_sources(idx, graph, v_star, c_star, stale_threshold=0.65, max_hops=3):
    """For a node with low currentness, trace supersedes and depends_on chains to active updates.

    Returns (reason_tag, list_of_active_updater_indices).
    """
    if c_star[idx] >= stale_threshold:
        return "CURRENT", []

    sup_by = defaultdict(list)
    for u, o in graph["edges"]["supersedes"]:
        sup_by[o].append(u)

    deps_of = defaultdict(list)
    for d, p in graph["edges"]["depends_on"]:
        deps_of[d].append(p)

    # Direct supersession check
    direct_u = [u for u in sup_by.get(idx, []) if c_star[u] >= stale_threshold]
    if direct_u:
        direct_u.sort(key=lambda u: (c_star[u], v_star[u]), reverse=True)
        return "SUPERSEDED", direct_u[:2]

    # Transitive dependency propagation check: walk depends_on -> superseded premise -> updater
    visited = {idx}
    frontier = [idx]
    updaters = []
    for _ in range(max_hops):
        nxt = []
        for cur in frontier:
            for p in deps_of.get(cur, []):
                if p in visited:
                    continue
                visited.add(p)
                for u in sup_by.get(p, []):
                    if c_star[u] >= stale_threshold and u not in updaters:
                        updaters.append(u)
                nxt.append(p)
        frontier = nxt
        if not frontier:
            break

    if updaters:
        updaters.sort(key=lambda u: (c_star[u], v_star[u]), reverse=True)
        return "DERIVED-STALE", updaters[:2]

    return "STALE", []


def assemble_dune_packet(
    anchor_records,
    all_records,
    graph,
    v_star,
    c_star,
    stale_threshold=0.65,
    max_expanded=3,
    char_cap=4200,
):
    """Assemble a DUNE-propagated context packet under char_cap.

    - Inspects flat BM25 top-k anchor_records.
    - For any anchor whose currentness c*_i < stale_threshold, expands active superseding
      sources (direct or via depends_on chains) not already in anchors, up to max_expanded.
    - Orders active updates and current anchors ahead of superseded/derived-stale anchors,
      annotating stale entries with their DUNE currentness and replacement ID.
    Returns (packet_text, meta_dict).
    """
    id_to_idx = graph["id_to_idx"]
    anchor_ids = [r["id"] for r in anchor_records]
    anchor_id_set = set(anchor_ids)

    expanded_indices = []
    annotations = {}  # record_id -> tag string

    for r in anchor_records:
        rid = r["id"]
        idx = id_to_idx.get(rid)
        if idx is None:
            continue
        status, updaters = find_updating_sources(idx, graph, v_star, c_star, stale_threshold=stale_threshold)
        if status != "CURRENT":
            up_ids = [all_records[u]["id"] for u in updaters]
            if up_ids:
                annotations[rid] = f"[DUNE:{status} c={c_star[idx]:.2f} -> updated by {','.join(up_ids)}]"
            else:
                annotations[rid] = f"[DUNE:{status} c={c_star[idx]:.2f}]"
            for u in updaters:
                uid = all_records[u]["id"]
                if uid not in anchor_id_set and u not in expanded_indices and len(expanded_indices) < max_expanded:
                    expanded_indices.append(u)

    def fmt_rec(r, prefix=""):
        rid = r["id"]
        t = r.get("time", "")
        org = r.get("origin", "")
        txt = r.get("text", "")
        tag = f"{prefix} " if prefix else ""
        return f"- {tag}[{rid} | {t} | {org}] {txt}"

    lines = []
    used = 0
    kept_ids = []
    expanded_ids = []

    # 1. Prepend newly expanded active update sources
    for u in expanded_indices:
        r = all_records[u]
        line = fmt_rec(r, prefix=f"[DUNE:UPDATE-SOURCE c={c_star[u]:.2f}]")
        if used + len(line) + 1 <= char_cap:
            lines.append(line)
            used += len(line) + 1
            kept_ids.append(r["id"])
            expanded_ids.append(r["id"])

    # 2. Current anchors first, then annotated stale anchors
    current_anchors = [r for r in anchor_records if r["id"] not in annotations]
    stale_anchors = [r for r in anchor_records if r["id"] in annotations]

    for r in current_anchors:
        line = fmt_rec(r)
        if used + len(line) + 1 <= char_cap:
            lines.append(line)
            used += len(line) + 1
            kept_ids.append(r["id"])

    for r in stale_anchors:
        line = fmt_rec(r, prefix=annotations[r["id"]])
        if used + len(line) + 1 <= char_cap:
            lines.append(line)
            used += len(line) + 1
            kept_ids.append(r["id"])

    return "\n".join(lines), {
        "expanded_ids": expanded_ids,
        "stale_annotated_ids": sorted(annotations.keys()),
        "kept_ids": kept_ids,
        "modified": bool(expanded_ids or annotations),
    }
