#!/usr/bin/env python3
"""Step 24 — Citation check: do the sources we NAME actually discuss the claim?

Step 23 asked the index whether a claim is findable. That answers "can the agent
retrieve support", not "is the panel telling the truth about where it came from".

This step asks the harder question. For every claim, take the sources the panel
cites, open their text, and check whether the claim's distinctive words appear
there. A claim whose own citations never mention its subject is misattributed,
whatever the retrieval score says.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, read_jsonl  # noqa: E402

STOP = set("""a an the of to in on for with and or is are was were be been being it its this that these those
as at by from into than then there their they them he she we you i not no if but so such can could may might
will would should do does did done have has had more most much many any all each other some what which who
when where why how while about over under between both same very just only also from""".split())


def url_index():
    """Map every URL we hold to the local text file containing it."""
    idx = {}
    for base in (os.path.join(KB, "manifest.jsonl"), os.path.join(KB, "reference", "manifest.jsonl")):
        if not os.path.exists(base):
            continue
        for r in read_jsonl(base):
            p = os.path.join(KB, r["path"])
            if not (r.get("url") and os.path.exists(p)):
                continue
            u = r["url"].rstrip("/")
            idx[u] = p
            # same page, different URL shape (http/https, trailing slash, mirrors)
            key = (u.split("/")[2], u.rstrip("/").split("/")[-1].lower())
            idx.setdefault(key, p)
    return idx


def words_of(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 3]


def main():
    panels = json.load(open(os.path.join(KB, "authored", "panels.json"), encoding="utf-8"))
    idx = url_index()
    cache = {}
    rows, total, covered_ok = [], 0, 0

    for p in panels:
        srcs = []
        for s in p.get("sources", []):
            u = s["url"].rstrip("/")
            path = idx.get(u) or idx.get((u.split("/")[2], u.split("/")[-1].lower()))
            if not path:
                srcs.append({"host": s["host"], "url": s["url"], "found": False})
                continue
            if path not in cache:
                cache[path] = set(words_of(open(path, encoding="utf-8", errors="ignore").read()))
            srcs.append({"host": s["host"], "url": s["url"], "found": True,
                         "vocab": cache[path]})

        for claim in [c.strip() for c in re.split(r"(?<=[.!?])\s+", p["text"]) if len(c.split()) >= 6]:
            toks = set(words_of(claim))
            if not toks:
                continue
            total += 1
            hits = []
            for s in srcs:
                if not s.get("found"):
                    continue
                share = len(toks & s["vocab"]) / len(toks)
                if share >= 0.35:
                    hits.append((s["host"], round(share, 2)))
            hosts = {h for h, _ in hits}
            verifiable = bool(hits) or any(s.get("found") for s in srcs)
            ok = len(hosts) >= 2
            covered_ok += 1 if ok else 0
            rows.append({"component": p["component_id"], "claim": claim, "verifiable": verifiable,
                         "cited_sources": len(srcs), "citing_hosts": sorted(hosts),
                         "coverage": hits, "ok": ok})

    summary = {
        "claims": total,
        "claims_with_2plus_citing_hosts": covered_ok,
        "rate": round(covered_ok / max(total, 1), 3),
        "sources_not_in_corpus": sorted({s["url"] for p in panels for s in p.get("sources", [])
                                         if s["url"].rstrip("/") not in idx}),
    }
    json.dump({"summary": summary, "claims": rows},
              open(os.path.join(REPORTS, "CITATION_CHECK.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)

    print(json.dumps({k: (v if k != "sources_not_in_corpus" else len(v)) for k, v in summary.items()}, indent=2))
    print("\nclaims their own citations do not discuss:")
    for r in rows:
        if not r["ok"]:
            print(f"  [{r['component']:13s}] hosts={r['citing_hosts']} {r['claim'][:80]}")


if __name__ == "__main__":
    main()
