#!/usr/bin/env python3
"""Step 21 — Build and run the first evaluation set.

Two tests, deliberately different, because the app retrieves in two ways:

  T1  open retrieval   the user types a question, no filter
  T2  click path       the user clicks a part, the part tag filters the index

T1 fails if ranking is wrong. T2 fails if tagging is wrong. A single test that
filters by the answer would score 100% every time and prove nothing.

Run:  python3 pipeline/21_eval.py --build     then    python3 pipeline/21_eval.py --run
"""
import argparse
import importlib.util
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, load_taxonomy  # noqa: E402

EVAL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval")
QFILE = os.path.join(EVAL, "questions.jsonl")

TEMPLATES = [
    ("function", "How does the {article} {name} work?"),
    ("role", "What job does the {article} {name} do in a car?"),
    ("failure", "What happens when {article} {name} fails?"),
]


def _article(name: str) -> str:
    w = name.lower()
    if any(w.startswith(p) for p in ("uni", "use", "user", "utili", "euro", "one")):
        return "a"
    return "an" if w[:1] in "aeiou" else "a"


def build():
    tax = load_taxonomy()
    os.makedirs(EVAL, exist_ok=True)
    rows = []
    for s in tax["systems"]:
        rows.append({"id": f"{s['id']}-overview", "kind": "system",
                     "query": ("What do the %s do?" if s["name"].lower() in ("brakes", "wheels and tires")
                               else "What does the %s do?") % s["name"].lower(),
                     "expected_component": f"{s['id']}-overview", "expected_system": s["id"]})
        for c in s["components"]:
            for kind, tpl in TEMPLATES:
                nm = "fuel injector" if c["id"] == "fuel-injector" else c["name"].lower()
                rows.append({"id": f"{c['id']}-{kind}", "kind": "component",
                             "query": tpl.format(name=nm, article=_article(nm)),
                             "expected_component": c["id"], "expected_system": s["id"]})
    with open(QFILE, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} questions -> {QFILE}")


def load_search():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "04_index.py")
    spec = importlib.util.spec_from_file_location("idx", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.search


def run():
    search = load_search()
    rows = [json.loads(l) for l in open(QFILE, encoding="utf-8")]
    res = {"open_hit5": 0, "open_hit1": 0, "click_tagged": 0, "click_definitional": 0, "n": 0}
    misses = []
    for q in rows:
        res["n"] += 1
        comp = q["expected_component"]
        hits = search(q["query"], limit=5)
        tagged = [r for r in hits if comp in (r[8] or "")]
        if tagged:
            res["open_hit5"] += 1
        if hits and comp in (hits[0][8] or ""):
            res["open_hit1"] += 1
        elif len(misses) < 25:
            misses.append({"id": q["id"], "query": q["query"], "top": hits[0][1][:40] if hits else ""})

        clicked = search(q["query"], component=comp, limit=3)
        if clicked:
            res["click_tagged"] += 1
            # definitional: the heading or title names the part
            part = comp.replace("-", " ")
            if any(part.split()[0] in (c[2] or "").lower() or part.split()[0] in (c[1] or "").lower()
                   for c in clicked):
                res["click_definitional"] += 1

    n = max(res["n"], 1)
    out = {
        "questions": res["n"],
        "open_hit@5": round(res["open_hit5"] / n, 3),
        "open_hit@1": round(res["open_hit1"] / n, 3),
        "click_returns_anything": round(res["click_tagged"] / n, 3),
        "click_definitional": round(res["click_definitional"] / n, 3),
        "sample_misses": misses[:15],
    }
    p = os.path.join(REPORTS, "EVAL_BASELINE.json")
    json.dump(out, open(p, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k != "sample_misses"}, indent=2))
    print("\nfirst misses:")
    for m in out["sample_misses"][:8]:
        print(f"  {m['id'][:28]:28s} {m['query'][:44]:44s} -> {m['top']}")
    print(f"\nwrote {p}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    if a.build:
        build()
    if a.run:
        run()
