#!/usr/bin/env python3
"""Exact-match / ID boost on top of BM25 (experimental reference, not a validated default).

Rule (fixed before the round-6 test):
- ID tokens in the query: word tokens that contain a digit AND (a '-', '.', '_' or length >= 6), or match [flm] + 2-4 digits.
  Bare dates (YYYY-MM-DD) and bare years are not IDs.
- Records whose text contains an ID token (case-insensitive substring) and have a BM25 score > 0 move ahead of the
  BM25 hits, at most `cap` of them, in BM25 order. The rest of the list keeps BM25 order.
- A query with no ID token returns plain BM25 top-k, so questions without IDs are unaffected.
Standard library only.
"""
import math
import re

WORD = re.compile(r"[a-z0-9][a-z0-9_.-]*")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def toks(text):
    return WORD.findall(text.lower())


def bm25(records, query, k1=1.2, b=0.75):
    """Return [(score, record)] sorted by score, highest first. records: dicts with a 'text' key."""
    docs = [toks(r["text"]) for r in records]
    n = len(docs) or 1
    avg = sum(map(len, docs)) / n or 1
    df = {}
    for d in docs:
        for w in set(d):
            df[w] = df.get(w, 0) + 1
    q = toks(query)
    out = []
    for r, d in zip(records, docs):
        tf = {}
        for w in d:
            tf[w] = tf.get(w, 0) + 1
        s = sum(math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5)) * tf[w] * (k1 + 1)
                / (tf[w] + k1 * (1 - b + b * len(d) / avg)) for w in q if w in tf)
        out.append((s, r))
    out.sort(key=lambda x: -x[0])
    return out


def id_tokens(query):
    found = []
    for w in toks(query):
        w = w.strip(".-_")
        if DATE.match(w) or re.fullmatch(r"20\d\d", w):
            continue
        if (any(c.isdigit() for c in w) and (re.search(r"[-._]", w) or len(w) >= 6)) or re.fullmatch(r"[flm]\d{2,4}", w):
            found.append(w)
    return found


def boosted_top_k(records, query, k=10, cap=3):
    """BM25 top-k with exact-ID records moved to the front (max `cap`). Returns (records, id_tokens)."""
    base = bm25(records, query)
    top = [r for s, r in base if s > 0][:k]
    ids = id_tokens(query)
    if not ids:
        return top, ids
    hits = [r for s, r in base if s > 0 and any(i in r["text"].lower() for i in ids)][:cap]
    seen = {id(r) for r in hits}
    return (hits + [r for r in top if id(r) not in seen])[:k], ids
