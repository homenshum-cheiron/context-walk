#!/usr/bin/env python3
"""Read-time relational states (EvoMemState-style, SUPERSEDES / CONFLICTS_WITH only, no RL). Experimental reference, not a validated default.

Given retrieved records (already ranked) and a link list [{"from","to","type"}]:
- SUPERSEDES: `from` replaces `to`. If `to` is retrieved, the newest replacing record is pulled in ahead of it and `to` is tagged
  "[SUPERSEDED by <id> <time>]".
- CONFLICTS_WITH: both records are tagged and the partner is pulled in.
Records without links pass through unchanged. Standard library only.
"""


def resolve(retrieved, all_records, links):
    by = {r["id"]: r for r in all_records}
    sup, conf = {}, {}
    for l in links:
        if l["from"] not in by or l["to"] not in by:
            continue
        if l["type"] == "SUPERSEDES":
            sup.setdefault(l["to"], []).append(l["from"])
        elif l["type"] == "CONFLICTS_WITH":
            conf.setdefault(l["to"], []).append(l["from"])
            conf.setdefault(l["from"], []).append(l["to"])

    def newest(i, seen=()):
        nxt = [x for x in sup.get(i, []) if x not in seen]
        return [y for x in nxt for y in newest(x, seen + (i,))] if nxt else [i]

    out, ids = [], set()

    def add(r, tag=""):
        if r["id"] not in ids:
            ids.add(r["id"])
            out.append((r, tag))

    for r in retrieved:
        i = r["id"]
        if i in sup:
            heads = [c for c in newest(i) if c != i]
            for c in heads:
                add(by[c])
            if heads:
                add(r, "[SUPERSEDED by %s %s] " % (heads[0], by[heads[0]].get("time", "?")))
            else:
                add(r)
        elif i in conf:
            add(r, "[CONFLICTS_WITH %s] " % ",".join(conf[i]))
            for c in conf[i]:
                add(by[c], "[CONFLICTS_WITH %s] " % i)
        else:
            add(r)
    return out
