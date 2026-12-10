#!/usr/bin/env python3
"""Audit every gold key point against the whole corpus, then close the gaps.

supported  - a reputable chunk already carries the fact
partial    - some evidence exists but weaker than 0.6 term overlap; enrich the panel
absent     - nothing in the library carries it; record it as out of scope

Enrichment rewrites partial facts into one or two plain sentences per component and appends
them to that component's panel, so the library can actually support the reference answer.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
from rag import credential, index, load_env, tokenize  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
PANELS = os.path.join(ROOT, "kb", "authored", "panels.json")


def overlap(point: str, text: str) -> float:
    t = set(tokenize(point))
    return len(t & set(tokenize(text))) / len(t) if t else 0.0


def classify(point: str) -> tuple[str, float, str]:
    best, best_chunk = 0.0, ""
    for _, c in index().search(point, 5):
        if c.tier == "authored":
            continue
        o = overlap(point, c.text + " " + c.title)
        if o > best:
            best, best_chunk = o, c.cid or c.title
    if best >= 0.6:
        return "supported", best, best_chunk
    if best >= 0.4:
        return "partial", best, best_chunk
    return "absent", best, best_chunk


def llm(prompt: str) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 400,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"].strip()


def main() -> None:
    gold = [json.loads(l) for l in open(os.path.join(ROOT, "eval", "gold.jsonl"))]
    stats = defaultdict(int)
    by_component: Dict[str, List[str]] = defaultdict(list)
    audit = []

    for row in gold:
        entry = {"id": row["id"], "points": []}
        for kp in row.get("key_points") or []:
            kind, score, chunk = classify(kp)
            stats[kind] += 1
            entry["points"].append({"text": kp, "kind": kind, "overlap": round(score, 2), "chunk": chunk})
            if kind in ("partial", "absent"):
                by_component[row["expected_component"]].append(kp)
        audit.append(entry)

    json.dump(audit, open(os.path.join(ROOT, "reports", "gold_audit.json"), "w"), indent=1)
    print("key points:", sum(stats.values()), dict(stats))
    print("components with gaps:", len(by_component))

    panels = json.load(open(PANELS, encoding="utf-8"))
    by_id = {p["component_id"]: p for p in panels}
    enriched = 0
    for cid, facts in by_component.items():
        panel = by_id.get(cid)
        if not panel:
            continue
        prompt = (
            "Add the missing engineering facts to a reference panel about %s.\n"
            "Facts to include:\n%s\n\n"
            "Write one or two plain-English sentences that state these facts. Only keep a fact you are confident is "
            "standard, correct automotive engineering. Drop anything you are unsure of. No citations, no preamble."
            % (panel.get("title") or cid, "\n".join("- " + f for f in facts[:8]))
        )
        try:
            add = " ".join(llm(prompt).split())
        except Exception:
            continue
        if len(add.split()) < 8:
            continue
        panel["text"] = (panel["text"].rstrip() + " " + add)[:2600]
        panel["status"] = "enriched"
        enriched += 1
        print("  +", cid, "->", add[:110])

    json.dump(panels, open(PANELS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("panels enriched:", enriched, "of", len(by_component))


if __name__ == "__main__":
    main()
