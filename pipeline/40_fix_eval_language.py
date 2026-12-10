#!/usr/bin/env python3
"""Fix article, number and verb agreement in the eval questions.

The templates wrote "What happens when a air filter fails?" and "What does the brakes do?".
Both make the set look careless and can nudge a judge. This rewrites the queries in
eval/questions.jsonl and eval/gold.jsonl by id, and keeps the ids unchanged.
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL = os.path.join(ROOT, "eval")
A_EXCEPTIONS = ("uni", "use", "user", "utili", "euro", "one", "ubiq")
PLURAL_SYSTEMS = {"brakes", "wheels and tires"}


def article(word: str) -> str:
    w = word.lower()
    if any(w.startswith(p) for p in A_EXCEPTIONS):
        return "a"
    return "an" if w[:1] in "aeiou" else "a"


def singular(name: str) -> str:
    if name.lower() == "fuel injectors":
        return "fuel injector"
    return name


def fix_query(q: str) -> str:
    # "a <name>" -> correct article
    q = re.sub(r"\ba ([aeiou]\w*)", lambda m: f"{article(m.group(1))} {m.group(1)}", q, flags=re.I)
    q = re.sub(r"\ban ([b-df-hj-np-tv-z]\w*)", lambda m: f"a {m.group(1)}", q, flags=re.I)
    q = q.replace("a fuel injectors", "a fuel injector").replace("an fuel injectors", "a fuel injector")
    q = q.replace("a anti", "an anti")
    # system overviews: "What does the brakes do?" -> "What do the brakes do?"
    m = re.match(r"What does the (.+) do\?$", q)
    if m and m.group(1).lower() in PLURAL_SYSTEMS:
        q = f"What do the {m.group(1)} do?"
    return q


def main() -> None:
    qpath = os.path.join(EVAL, "questions.jsonl")
    qs = [json.loads(l) for l in open(qpath, encoding="utf-8")]
    changed = 0
    mapping = {}
    for r in qs:
        new = fix_query(r["query"])
        if new != r["query"]:
            changed += 1
            mapping[r["id"]] = new
            r["query"] = new
        r["query"] = r["query"].replace(" the fuel injectors ", " the fuel injector ")
    with open(qpath, "w", encoding="utf-8") as f:
        for r in qs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    gpath = os.path.join(EVAL, "gold.jsonl")
    rows = [json.loads(l) for l in open(gpath, encoding="utf-8")]
    gfix = 0
    for r in rows:
        new = mapping.get(r["id"]) or fix_query(r["query"]).replace(" the fuel injectors ", " the fuel injector ")
        if new != r["query"]:
            r["query"] = new
            gfix += 1
    with open(gpath, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"questions changed: {changed}/{len(qs)} | gold rows synced: {gfix}/{len(rows)}")
    for i in list(mapping.items())[:6]:
        print("  ", i[1])


if __name__ == "__main__":
    main()
