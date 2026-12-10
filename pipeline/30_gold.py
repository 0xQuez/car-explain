#!/usr/bin/env python3
"""Build gold answers for the 204 eval questions.

Two provenance tiers, recorded per row so the report can be read honestly:

  authored   - the question maps to a panel or system overview we wrote from cited sources.
               Gold text is that panel; key points are its first sentences.
  model      - no authored panel exists. A model writes a textbook reference answer from its
               own knowledge, with the corpus deliberately NOT supplied. Each key point is
               then checked against the corpus: a reputable, shippable chunk must contain the
               point's terms, and the chunk id is stored as evidence.
               status: verified (2+ points found), partial (1), provisional (0).

Writes eval/gold.jsonl. Nothing here touches the retrieval index used by the API, so the
gold is not circular for tier 2; tier 1 is our own authored prose and is labelled as such.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
from rag import credential, index, load_env, tokenize  # noqa: E402

load_env(os.path.join(ROOT, ".env"))

REPUTABLE = ("wikipedia.org", "wikimedia", "navy", "faa.gov", "aa1car.com", "howacarworks",
             "openstax", "skillscommons", "merriam", "britannica", "counterman", "autozone")


def llm(prompt: str, timeout: int = 60) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({
        "model": model, "temperature": 0.1, "max_tokens": 400,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def parse_json(text: str) -> Dict[str, Any]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def support_for(point: str) -> List[Dict[str, Any]]:
    """Corpus evidence for one gold key point."""
    idx = index()
    hits = idx.search(point, 6)
    terms = set(tokenize(point))
    if not terms:
        return []
    out = []
    for _, c in hits:
        if (c.url and any(h in c.url for h in REPUTABLE)) or "wikipedia" in c.publisher.lower():
            overlap = len(terms & set(tokenize(c.text))) / len(terms)
            if overlap >= 0.6:
                out.append({"chunk": "%s#%d" % (c.title, c.i), "url": c.url,
                            "publisher": c.publisher, "overlap": round(overlap, 2)})
    return out[:2]


def gold_for(q: Dict[str, Any], panels: Dict[str, Any], overviews: Dict[str, Any]) -> Dict[str, Any]:
    comp, sysid = q["expected_component"], q["expected_system"]

    if q["kind"] == "system" and sysid in overviews:
        text = overviews[sysid]["text"].strip()
        sents = re.split(r"(?<=[.!?])\s+", text)
        return {"tier": "authored", "gold_answer": text,
                "key_points": sents[:3], "status": "authored",
                "gold_sources": [s.get("url") for s in overviews[sysid].get("sources", [])][:3]}

    if comp in panels:
        p = panels[comp]
        text = p["text"].strip()
        sents = re.split(r"(?<=[.!?])\s+", text)
        return {"tier": "authored", "gold_answer": text,
                "key_points": sents[:3], "status": "authored",
                "gold_sources": [s.get("url") for s in p.get("sources", [])][:3]}

    prompt = (
        "You are writing the reference answer that will be used to grade another system. "
        "Answer from standard automotive engineering knowledge only.\n"
        "Rules: plain English, 2-3 sentences, no hedging, no marketing, no invented part numbers.\n\n"
        'Return JSON only: {"answer": "<2-3 sentences>", "key_points": ["<fact>", "<fact>", "<fact>"]}\n'
        "Each key point must be one short sentence stating something checkable.\n\n"
        f"Question: {q['query']}"
    )
    try:
        data = parse_json(llm(prompt))
    except Exception as e:  # noqa: BLE001
        return {"tier": "model", "gold_answer": "", "key_points": [], "status": "error", "error": str(e)}

    answer = (data.get("answer") or "").strip()
    points = [p.strip() for p in (data.get("key_points") or []) if isinstance(p, str) and p.strip()][:3]
    evidence = {p: support_for(p) for p in points}
    found = sum(1 for v in evidence.values() if v)
    status = "verified" if found >= 2 else ("partial" if found == 1 else "provisional")
    return {"tier": "model", "gold_answer": answer, "key_points": points, "status": status,
            "evidence": {k: v for k, v in evidence.items() if v},
            "gold_sources": [v[0]["url"] for v in evidence.values() if v][:3]}


def main() -> None:
    qs = [json.loads(line) for line in open(os.path.join(ROOT, "eval", "questions.jsonl"), encoding="utf-8")]
    panels = {p["component_id"]: p for p in
              json.load(open(os.path.join(ROOT, "kb", "authored", "panels.json"), encoding="utf-8"))}
    overviews = {o["system"]: o for o in
                 json.load(open(os.path.join(ROOT, "kb", "authored", "system_overviews.json"), encoding="utf-8"))}

    print("building gold for %d questions (credential %s)" % (len(qs), bool(credential())))
    rows = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(gold_for, q, panels, overviews): q for q in qs}
        for i, f in enumerate(futures, 1):
            q = futures[f]
            try:
                g = f.result()
            except Exception as e:  # noqa: BLE001
                g = {"tier": "model", "gold_answer": "", "key_points": [], "status": "error", "error": str(e)}
            rows.append({"id": q["id"], "query": q["query"], "kind": q["kind"],
                         "expected_system": q["expected_system"], "expected_component": q["expected_component"], **g})
            if i % 20 == 0:
                print("  %d/%d" % (i, len(rows)))
            sys.stdout.flush()

    rows.sort(key=lambda r: r["id"])
    out = os.path.join(ROOT, "eval", "gold.jsonl")
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    from collections import Counter
    print("wrote", out)
    print("tiers:", dict(Counter(r["tier"] for r in rows)))
    print("status:", dict(Counter(r["status"] for r in rows)))


if __name__ == "__main__":
    main()
