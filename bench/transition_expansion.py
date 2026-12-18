#!/usr/bin/env python3
"""Transition-aware read path (TransMem-style, arXiv 2611.10683). Experimental reference, not a validated default.

Built from the paper's method description only. A transition record says what a rule or preference was, what replaced it,
and when: {"id", "old_src", "new_src", "topic", "old_state", "new_state", "type", "rationale", "t_valid"}, where old_src and
new_src are ids of ordinary memory records. At read time:
1. Factual anchors = the ordinary retriever's top-k records (unchanged).
2. Candidate transitions = records whose old or new endpoint is an anchor. Each is scored sigma = cos(C, E(t)), with C = E(query).
3. A candidate is accepted if sigma >= tau_c, and on later hops only if sigma - sigma_last >= -delta_c. After accepting t,
   C = gamma * C + (1 - gamma) * E(t), and the next candidates are the transitions touching t's new endpoint.
4. Context = accepted transitions (verbalized "was -> now") followed by the anchors.
Differences from the paper: E() is TF-IDF cosine (no embedding model); graph nodes are memory records, not extracted entities;
transition records come from one offline writer pass, not an online router and shift detector. Standard library only.
"""
import math
import re

WORD = re.compile(r"[a-z0-9][a-z0-9_.-]*")


def toks(text):
    return WORD.findall(text.lower())


def transition_text(t):
    return "%s: %s -> %s %s" % (t.get("topic", ""), t.get("old_state", ""), t.get("new_state", ""), t.get("rationale", ""))


class Index:
    """TF-IDF vectors over a fixed document collection (records plus transition texts)."""

    def __init__(self, texts):
        docs = [toks(x) for x in texts]
        self.n = len(docs)
        self.df = {}
        for d in docs:
            for w in set(d):
                self.df[w] = self.df.get(w, 0) + 1

    def vec(self, text):
        tf = {}
        for w in toks(text):
            tf[w] = tf.get(w, 0) + 1
        v = {w: (1 + math.log(c)) * math.log((self.n + 1) / (self.df.get(w, 0) + 1) + 1) for w, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / norm for w, x in v.items()}


def cos(a, b):
    return sum(x * b.get(w, 0.0) for w, x in a.items())


def mix(a, b, gamma):
    out = {w: gamma * x for w, x in a.items()}
    for w, x in b.items():
        out[w] = out.get(w, 0.0) + (1 - gamma) * x
    norm = math.sqrt(sum(x * x for x in out.values())) or 1.0
    return {w: x / norm for w, x in out.items()}


def expand(query, anchor_ids, transitions, index, tau_c=0.05, delta_c=0.10, gamma=0.5, max_start=4, max_hops=3, max_total=6):
    """Return [(transition_index, score)] accepted for this query, in acceptance order."""
    tv = [index.vec(transition_text(t)) for t in transitions]
    adj = {}
    for i, t in enumerate(transitions):
        adj.setdefault(t["old_src"], []).append(i)
        adj.setdefault(t["new_src"], []).append(i)
    qv = index.vec(query)
    first = sorted({i for a in anchor_ids for i in adj.get(a, [])}, key=lambda i: (-cos(qv, tv[i]), i))
    starts = [i for i in first if cos(qv, tv[i]) >= tau_c][:max_start]
    accepted, seen = [], set()
    for s in starts:
        if s in seen or len(accepted) >= max_total:
            continue
        c = qv
        last = cos(c, tv[s])
        seen.add(s)
        accepted.append((s, last))
        c = mix(c, tv[s], gamma)
        cur = transitions[s]["new_src"]
        for _ in range(max_hops - 1):
            cand = [i for i in adj.get(cur, []) if i not in seen]
            if not cand or len(accepted) >= max_total:
                break
            b = max(cand, key=lambda i: (cos(c, tv[i]), -i))
            sb = cos(c, tv[b])
            if sb < tau_c or sb - last < -delta_c:
                break
            seen.add(b)
            accepted.append((b, sb))
            c = mix(c, tv[b], gamma)
            cur = transitions[b]["new_src"]
            last = sb
    return accepted


def verbalize(t, by_id):
    o, n = by_id[t["old_src"]], by_id[t["new_src"]]
    why = "; why: %s" % t["rationale"] if t.get("rationale") else ""
    return "- [TRANSITION valid %s | %s] was: %s -> now: %s (%s%s) [old %s %s -> new %s %s]" % (
        t.get("t_valid", "?"), t.get("topic", ""), t.get("old_state", ""), t.get("new_state", ""), t.get("type", ""), why,
        o["id"], o.get("time", "?"), n["id"], n.get("time", "?"))
