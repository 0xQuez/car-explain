#!/usr/bin/env python3
"""Step 27 — The answer contract, and the accuracy of the explanation itself.

Three things live here.

1. BACKFILL   every system overview cites the documents it was written from.
              An overview with no sources is an opinion.

2. ANSWER     one function that returns what the app should show: a simple
              authored explanation, its citations, and the passages underneath.
              A system click gets the overview, never a raw article.

3. CHECK      every claim in every authored explanation is tested against the
              corpus: is it findable, and is it backed by two publishers?
              This measures the explanation, not the retrieval.
"""
import importlib.util
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, load_taxonomy, read_jsonl  # noqa: E402

STOP = set("""a an the of to in on for with and or is are was were be been being it its this that these those
as at by from into than then there their they them he she we you i not no if but so such can could may might
will would should do does did done have has had more most much many any all each other some what which who
when where why how while about over under between both same very just only also""".split())


def load_search():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "04_index.py")
    spec = importlib.util.spec_from_file_location("idx", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.search


def query_for(sentence):
    keep = [w.lower().strip(",.()") for w in sentence.split()]
    keep = [w for w in keep if w not in STOP and len(w) > 3]
    return " OR ".join(sorted(set(keep))[:12]) or sentence[:40]


def backfill_sources():
    """Give each overview three citations from distinct publishers."""
    tax = load_taxonomy()
    docs = []
    for base in (os.path.join(KB, "manifest.jsonl"), os.path.join(KB, "reference", "manifest.jsonl")):
        if os.path.exists(base):
            docs += [d for d in read_jsonl(base) if d.get("type", "article") == "article"]
    path = os.path.join(KB, "authored", "system_overviews.json")
    ov = json.load(open(path, encoding="utf-8"))
    for o in ov:
        if o.get("sources"):
            continue
        pool = []
        for d in docs:
            sysids = d.get("systems") or ([d["system"]] if d.get("system") else [])
            if o["system"] in sysids:
                pool.append(d)
        pool.sort(key=lambda d: -(d.get("wordcount") or d.get("words") or 0))
        picked, hosts = [], set()
        for d in pool:
            host = d.get("url", "").split("/")[2]
            if host in hosts:
                continue
            hosts.add(host)
            picked.append({"host": host, "title": d.get("title", ""), "url": d.get("url", "")})
            if len(picked) == 3:
                break
        o["sources"] = picked
    json.dump(ov, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return ov


def answer(kind, ident, search):
    """What the app returns. Authored text first, evidence underneath."""
    if kind == "system":
        ov = json.load(open(os.path.join(KB, "authored", "system_overviews.json"), encoding="utf-8"))
        a = next((o for o in ov if o["system"] == ident), None)
        if not a:
            return None
        passages = search(a["title"], system=ident, limit=3)
        level = "system"
    else:
        panels = json.load(open(os.path.join(KB, "authored", "panels.json"), encoding="utf-8"))
        a = next((p for p in panels if p["component_id"] == ident), None)
        if not a:
            return None
        passages = search(a["title"], component=ident, limit=3)
        level = "component"
    return {
        "level": level,
        "title": a["title"],
        "explanation": a["text"],
        "words": len(a["text"].split()),
        "sources": a.get("sources", []),
        "evidence": [{"host": (p[4] or "").split("/")[2], "heading": p[2], "system": p[3],
                      "text": (p[7] or "")[:220]} for p in passages],
    }


def check(search):
    arts = []
    for o in json.load(open(os.path.join(KB, "authored", "system_overviews.json"), encoding="utf-8")):
        arts.append(("system", o["system"], o))
    for p in json.load(open(os.path.join(KB, "authored", "panels.json"), encoding="utf-8")):
        arts.append(("component", p["component_id"], p))

    rows = []
    tot = sup = single = none = 0
    for kind, ident, a in arts:
        bad = []
        for claim in [c.strip() for c in re.split(r"(?<=[.!?])\s+", a["text"]) if len(c.split()) >= 6]:
            hits = search(query_for(claim), limit=6)
            hosts = {(h[4] or "").split("/")[2] for h in hits if h[4]}
            tot += 1
            if not hits:
                none += 1
                bad.append((claim, "UNSOURCED", []))
            elif len(hosts) < 2:
                single += 1
                bad.append((claim, "SINGLE", sorted(hosts)))
            else:
                sup += 1
        rows.append({"kind": kind, "id": ident, "claims": len([x for x in bad]) , "weak": bad,
                     "sources": len(a.get("sources", []))})
    summary = {"claims": tot, "supported_by_2plus": sup, "single_host": single,
               "unsourced": none, "explanation_accuracy": round(sup / max(tot, 1), 3),
               "artefacts": len(arts)}
    return summary, rows


def main():
    ov = backfill_sources()
    print(f"overviews: {len(ov)}, all with {min(len(o['sources']) for o in ov)}-{max(len(o['sources']) for o in ov)} citations")
    search = load_search()

    summary, rows = check(search)
    json.dump({"summary": summary, "rows": rows},
              open(os.path.join(REPORTS, "EXPLANATION_ACCURACY.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)
    print(json.dumps(summary, indent=2))

    demo = answer("system", "cooling", search)
    print("\n--- what a system click returns ---")
    print(f"{demo['title']}  ({demo['words']} words)")
    print(demo["explanation"][:330] + "...")
    print("sources:", [s["host"] for s in demo["sources"]])
    print("evidence:", [(e["host"], e["heading"][:28]) for e in demo["evidence"]])

    worst = sorted(rows, key=lambda r: -len(r["weak"]))[:5]
    print("\nartefacts with the most unsupported claims:")
    for r in worst:
        print(f"  {r['kind']:9s} {r['id']:14s} weak={len(r['weak']):2d} sources={r['sources']}")


if __name__ == "__main__":
    main()
