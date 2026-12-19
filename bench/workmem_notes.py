#!/usr/bin/env python3
"""WorkMem-style canonical workspace memory + source-linked retrieval (arXiv 2612.20547).
Experimental reference, not a validated default.

Built from the paper's method description (Secs. 4.2-4.4): separates raw dated Workspace Context
records from Canonical Workspace Memory (reconciled, per-topic "current requirements" notes linked
to their supporting and superseded raw source record IDs). At read time:
1. Search Canonical Workspace Memory notes directly via BM25 over topic, scope, keywords, current
   requirement, and superseded summary, plus a link bonus when a note's supporting or superseded
   sources appear among the flat retriever's top-k anchors.
2. Keep up to max_notes relevant notes (direct BM25 >= tau_n, or anchor-linked with BM25 >= anchor_tau).
3. Source-linked expansion: pull up to max_linked raw supporting_sources records from the accepted
   notes that were not already in the flat anchors, deduplicating by source record ID.
4. Assemble context: verbalized WorkMem notes, then expanded raw supporting records, then the flat
   anchors, all under the same character cap.
Differences from the paper: lexical BM25 over notes and records (no vector embedding index);
single-pass packet assembly rather than multi-turn MCP progressive disclosure; canonical notes
come from one offline chronological replay pass. Standard library only.
"""
import math
import re

WORD = re.compile(r"[a-z0-9][a-z0-9_.-]*")


def toks(text):
    return WORD.findall((text or "").lower())


def note_text(n):
    kw = " ".join(n.get("keywords") or [])
    return " ".join([
        n.get("topic", ""),
        n.get("scope", ""),
        kw,
        n.get("current_requirement", ""),
        n.get("superseded_summary", ""),
    ])


class NoteIndex:
    """BM25 index over canonical WorkMem notes."""

    def __init__(self, notes, k1=1.5, b=0.75):
        self.notes = list(notes)
        self.k1 = k1
        self.b = b
        self.docs = [toks(note_text(n)) for n in self.notes]
        self.n = len(self.docs)
        self.avgdl = (sum(len(d) for d in self.docs) / self.n) if self.n else 1.0
        self.df = {}
        self.tfs = []
        for d in self.docs:
            tf = {}
            for w in d:
                tf[w] = tf.get(w, 0) + 1
            self.tfs.append(tf)
            for w in tf:
                self.df[w] = self.df.get(w, 0) + 1

    def score_all(self, query):
        q = set(toks(query))
        out = []
        for i, tf in enumerate(self.tfs):
            dl = len(self.docs[i]) or 1
            s = 0.0
            for w in q:
                c = tf.get(w, 0)
                if not c:
                    continue
                df = self.df.get(w, 0)
                idf = math.log((self.n - df + 0.5) / (df + 0.5) + 1.0)
                s += idf * (c * (self.k1 + 1.0)) / (c + self.k1 * (1.0 - self.b + self.b * dl / self.avgdl))
            out.append(s)
        return out


def select_notes(query, anchor_ids, notes, index, tau_n=1.5, anchor_tau=0.5, max_notes=3, link_bonus=1.0):
    """Return [(note_index, combined_score, bm25_score, linked)] in descending score order."""
    if not notes:
        return []
    aset = set(anchor_ids)
    bm25 = index.score_all(query)
    scored = []
    for i, n in enumerate(notes):
        srcs = set(n.get("supporting_sources") or []) | set(n.get("superseded_sources") or [])
        linked = bool(srcs & aset)
        s = bm25[i]
        if s >= tau_n or (linked and s >= anchor_tau):
            scored.append((i, s + (link_bonus if linked else 0.0), s, linked))
    scored.sort(key=lambda x: (-x[1], -x[2], x[0]))
    return scored[:max_notes]


def expand_sources(selected, notes, anchor_ids, by_id, max_linked=4):
    """Return raw supporting_sources records from selected notes not already in anchor_ids."""
    seen = set(anchor_ids)
    extra = []
    for i, _, _, _ in selected:
        for sid in notes[i].get("supporting_sources") or []:
            if sid in seen or sid not in by_id:
                continue
            seen.add(sid)
            extra.append(by_id[sid])
            if len(extra) >= max_linked:
                return extra
    return extra


def verbalize_note(n):
    srcs = ", ".join(n.get("supporting_sources") or [])
    sup = n.get("superseded_summary") or ""
    sup_part = (" | superseded: " + sup) if sup else ""
    scope = n.get("scope") or ""
    scope_part = (" | scope: " + scope) if scope else ""
    return "- [WORKMEM %s | %s | %s | latest %s | %s%s] %s%s [sources: %s]" % (
        n.get("id", "?"),
        n.get("kind", "fact"),
        n.get("status", "active"),
        n.get("latest_date", "?"),
        n.get("topic", ""),
        scope_part,
        n.get("current_requirement", ""),
        sup_part,
        srcs,
    )

