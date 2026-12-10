#!/usr/bin/env python3
"""Step 26 — Two numbers, measured on the live index.

RETRIEVAL SUCCESS  did the right passage appear, and was it first?
ACCURACY OF WHAT WAS RETRIEVED
    on_topic      the top passage is tagged to the part the question asked about
    definitional  its heading or title names that part, so it explains rather
                  than merely mentions
    corroborated  a second publisher in the same top-5 carries the same tag

strict_accuracy = on_topic AND definitional. That is the number to move: a passage
that is tagged correctly but never names the part is a mention, not an answer.
"""
import importlib.util
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import REPORTS, load_taxonomy  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QFILE = os.path.join(ROOT, "eval", "questions.jsonl")


def load_search():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "04_index.py")
    spec = importlib.util.spec_from_file_location("idx", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.search


def host(u):
    return (u or "").split("/")[2] if (u or "").count("/") >= 2 else "?"


def main():
    search = load_search()
    tax = load_taxonomy()
    names = {}
    for s in tax["systems"]:
        names[f"{s['id']}-overview"] = s["name"]
        for c in s["components"]:
            names[c["id"]] = c["name"]

    qs = [json.loads(l) for l in open(QFILE, encoding="utf-8")]
    n = len(qs)
    hit1 = hit5 = on_topic = definitional = corroborated = strict = 0
    misses = []

    for q in qs:
        comp = q["expected_component"]
        hits = search(q["query"], limit=5)
        if not hits:
            misses.append((q["id"], q["query"], "no results"))
            continue
        tags = [(h[8] or "") for h in hits]
        if any(comp in t for t in tags):
            hit5 += 1
        if comp in tags[0]:
            hit1 += 1
        if q["kind"] == "system":
            top_ok = hits[0][3] == q["expected_system"]
        else:
            top_ok = comp in tags[0]
        on_topic += 1 if top_ok else 0

        part = names.get(comp, comp).lower()
        head = (hits[0][1] or "").lower() + " " + (hits[0][2] or "").lower()
        defn = bool(re.search(r"\b" + re.escape(part.split()[0]), head))
        definitional += 1 if defn else 0

        hosts = {host(h[4]) for h, t in zip(hits, tags) if comp in t}
        corr = len(hosts) >= 2
        corroborated += 1 if corr else 0

        if top_ok and defn:
            strict += 1
        elif len(misses) < 12:
            misses.append((q["id"], q["query"], f"{hits[0][1][:34]} :: {hits[0][2][:26]}"))

    out = {
        "questions": n,
        "retrieval": {
            "hit@1": round(hit1 / n, 3),
            "hit@5": round(hit5 / n, 3),
        },
        "accuracy_of_retrieved": {
            "on_topic": round(on_topic / n, 3),
            "definitional": round(definitional / n, 3),
            "corroborated": round(corroborated / n, 3),
            "strict_accuracy": round(strict / n, 3),
        },
        "sample_failures": misses[:10],
    }
    json.dump(out, open(os.path.join(REPORTS, "RETRIEVAL_ACCURACY.json"), "w", encoding="utf-8"),
              indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k != "sample_failures"}, indent=2))
    print("\nfailures (top result not both on-topic and definitional):")
    for m in out["sample_failures"]:
        print(f"  {m[0][:26]:26s} {m[1][:42]:42s} -> {m[2]}")


if __name__ == "__main__":
    main()
