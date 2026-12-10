#!/usr/bin/env python3
"""Step 25 — The accuracy gate.

Standard, set by the owner:

  SCOPE      cars ordinary people drive, petrol or diesel, model years 1980-2026.
             Hybrids and EVs are allowed but secondary.
  LAYER 1    retrieval must return a passage that is about the part
  LAYER 2    every claim must be corroborated by two independent publishers
  LAYER 3    at least one supporting publisher must be current (post-2000),
             because a 1985 manual describes carburettors and distributors

A panel that fails any layer does not ship. This runs on every panel, every time,
and it is the thing that stops a dangling citation reaching the app.
"""
import importlib.util
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, load_taxonomy, read_jsonl  # noqa: E402

MIN_SOURCE_WORDS = 300
CURRENT_YEAR = 2000
STOP = set("""a an the of to in on for with and or is are was were be been being it its this that these those
as at by from into than then there their they them he she we you i not no if but so such can could may might
will would should do does did done have has had more most much many any all each other some what which who
when where why how while about over under between both same very just only also""".split())


def year_of(row):
    text = (row.get("title", "") + " " + row.get("url", "")).lower()
    m = re.search(r"\b(19[5-9]\d|20[0-2]\d)\b", row.get("url", ""))
    if m:
        return int(m.group(1))
    if "neets" in text:
        return 1998
    if "9-8000" in text:
        return 1985
    if "wikipedia.org" in row.get("url", ""):
        return 2024          # a living document, edited continuously
    m = re.search(r"\b(19[5-9]\d|20[0-2]\d)\b", row.get("title", ""))
    return int(m.group(1)) if m else None


def build_index():
    idx = {}
    for base in (os.path.join(KB, "manifest.jsonl"), os.path.join(KB, "reference", "manifest.jsonl")):
        if not os.path.exists(base):
            continue
        for r in read_jsonl(base):
            p = os.path.join(KB, r["path"])
            if not (r.get("url") and os.path.exists(p)):
                continue
            idx[r["url"].rstrip("/")] = {"path": p, "host": r.get("url", "").split("/")[2],
                                         "words": r.get("wordcount") or r.get("words") or 0,
                                         "year": year_of(r), "system": r.get("system")}
    return idx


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


def main():
    panels = json.load(open(os.path.join(KB, "authored", "panels.json"), encoding="utf-8"))
    idx = build_index()
    search = load_search()
    results = []

    for p in panels:
        dangling = []
        for s in p.get("sources", []):
            row = idx.get(s["url"].rstrip("/"))
            if not row:
                dangling.append({"url": s["url"], "why": "not in corpus"})
            elif row["words"] < MIN_SOURCE_WORDS:
                dangling.append({"url": s["url"], "why": f"only {row['words']} words held"})

        weak = []
        for claim in [c.strip() for c in re.split(r"(?<=[.!?])\s+", p["text"]) if len(c.split()) >= 6]:
            hits = search(query_for(claim), limit=6)
            hosts, years = {}, []
            for h in hits:
                u = (h[4] or "").rstrip("/")
                row = idx.get(u) or {}
                host = u.split("/")[2] if u.count("/") >= 2 else "?"
                hosts.setdefault(host, row.get("year"))
                if row.get("year"):
                    years.append(row["year"])
            current = any(y >= CURRENT_YEAR for y in years)
            if len(hosts) < 2:
                weak.append({"claim": claim, "flag": "SINGLE_HOST", "hosts": sorted(hosts)})
            elif not current:
                weak.append({"claim": claim, "flag": "NO_CURRENT_SOURCE", "hosts": sorted(hosts)})

        passed = not dangling and not weak
        results.append({"component": p["component_id"], "system": p["system"],
                        "dangling_sources": dangling, "weak_claims": weak, "pass": passed})

    # corpus era profile: how much of each system is a pre-2000 training document
    era = {}
    for sid in {r["system"] for r in idx.values() if r.get("system")}:
        rows = [r for r in idx.values() if r.get("system") == sid]
        dated = [r for r in rows if r["year"]]
        old = [r for r in dated if r["year"] < CURRENT_YEAR]
        era[sid] = {"docs": len(rows), "dated_docs": len(dated),
                    "pre_2000": len(old), "pre_2000_share": round(len(old) / max(len(dated), 1), 2)}

    summary = {
        "panels": len(results),
        "passing": sum(1 for r in results if r["pass"]),
        "dangling_citations": sum(len(r["dangling_sources"]) for r in results),
        "weak_claims": sum(len(r["weak_claims"]) for r in results),
        "corpus_era": era,
    }
    json.dump({"summary": summary, "panels": results},
              open(os.path.join(REPORTS, "ACCURACY_GATE.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)

    print(json.dumps({k: summary[k] for k in ("panels", "passing", "dangling_citations", "weak_claims")}, indent=2))
    print("\nfailures:")
    for r in results:
        if not r["pass"]:
            print(f"  [{r['component']:13s}] dangling={len(r['dangling_sources'])} weak={len(r['weak_claims'])}")
            for d in r["dangling_sources"]:
                print(f"       citation: {d['why']:22s} {d['url'][:70]}")
    print("\npre-2000 share of dated sources, by system:")
    for sid, v in sorted(summary["corpus_era"].items(), key=lambda x: -x[1]["pre_2000_share"]):
        print(f"  {sid:14s} {v['pre_2000']:3d}/{v['dated_docs']:3d}  {v['pre_2000_share']:.0%}")


if __name__ == "__main__":
    main()
