#!/usr/bin/env python3
"""Step 23 — Accuracy audit: is every claim in a panel actually supported?

Three failure modes this catches, none of which a retrieval score sees:

  1. UNSOURCED   the claim came from the writer's head, not from the corpus
  2. SINGLE      only one publisher supports it, so nothing corroborates it
  3. DATED       the only support is a pre-1990 training manual, which describes
                 carburettors and generators rather than a 2020 petrol car

A claim that clears all three is as accurate as this corpus can make it.
"""
import importlib.util
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, load_taxonomy  # noqa: E402

STOP = set("""a an the of to in on for with and or is are was were be been being it its this that these those
as at by from into than then there their they them he she we you i not no if but so such can could may might
will would should do does did done have has had more most much many any all each other some what which who
when where why how while about over under between both same very just only also""".split())

# Sources old enough that their examples may not match a modern car.
DATED_HOSTS = {"U.S. Department of the Army", "archive.org (U.S. Navy NEETS)"}


def load_search():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "04_index.py")
    spec = importlib.util.spec_from_file_location("idx", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.search


def host_of(url):
    try:
        return url.split("/")[2]
    except Exception:
        return url[:30]


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if len(p.split()) >= 6]


def query_for(sentence):
    words = [w.lower().strip(",.()") for w in sentence.split()]
    keep = [w for w in words if w not in STOP and len(w) > 3]
    return " OR ".join(sorted(set(keep))[:12]) or sentence[:40]


def audit(search, panels):
    out = []
    for p in panels:
        rows = []
        for s in sentences(p["text"]):
            hits = search(query_for(s), limit=6)
            hosts = {}
            for h in hits:
                host = host_of(h[4] or "")
                hosts.setdefault(host, 0)
                hosts[host] += 1
            strong = [h for h in hosts if h not in ("en.wikipedia.org", "www.wikimedia.org")]
            dated_only = hosts and all(h.split(".")[-2] in ("aa1car",) or h in DATED_HOSTS for h in hosts)
            flags = []
            if not hits:
                flags.append("UNSOURCED")
            if len(hosts) < 2:
                flags.append("SINGLE")
            if hits and not strong:
                flags.append("WIKI_ONLY")
            if hits and dated_only:
                flags.append("DATED")
            rows.append({"claim": s, "hosts": sorted(hosts), "n_hosts": len(hosts), "flags": flags})
        out.append({"component": p["component_id"], "system": p["system"], "claims": rows})
    return out


def main():
    panels = json.load(open(os.path.join(KB, "authored", "panels.json"), encoding="utf-8"))
    search = load_search()
    report = audit(search, panels)

    total = sum(len(r["claims"]) for r in report)
    clean = sum(1 for r in report for c in r["claims"] if not c["flags"])
    single = sum(1 for r in report for c in r["claims"] if "SINGLE" in c["flags"])
    unsourced = sum(1 for r in report for c in r["claims"] if "UNSOURCED" in c["flags"])
    wiki_only = sum(1 for r in report for c in r["claims"] if "WIKI_ONLY" in c["flags"])
    dated = sum(1 for r in report for c in r["claims"] if "DATED" in c["flags"])

    summary = {
        "panels": len(report),
        "claims": total,
        "fully_supported_by_2plus_hosts": clean,
        "single_host": single,
        "unsourced": unsourced,
        "wiki_only": wiki_only,
        "dated_only": dated,
        "accuracy_rate": round(clean / max(total, 1), 3),
    }
    json.dump({"summary": summary, "panels": report},
              open(os.path.join(REPORTS, "ACCURACY_AUDIT.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)

    print(json.dumps(summary, indent=2))
    print("\nweak claims:")
    for r in report:
        for c in r["claims"]:
            if c["flags"]:
                print(f"  [{r['component']:13s}] {','.join(c['flags']):16s} {c['claim'][:86]}")


if __name__ == "__main__":
    main()
