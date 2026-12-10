#!/usr/bin/env python3
"""Re-audit every gold key point against its own evidence.

Verdicts:
  supported   - the evidence states it
  wrong       - contradicted by the evidence, or factually wrong on its face
  unsupported - no evidence covers it; plausible but unproven

Wrong points are rewritten from the evidence. Every change is logged.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
from rag import credential, index, load_env  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
GOLD = os.path.join(ROOT, "eval", "gold.jsonl")
PANELS = os.path.join(ROOT, "kb", "authored", "panels.json")
OVERV = os.path.join(ROOT, "kb", "authored", "system_overviews.json")

PROMPT = """You audit reference facts for a car-mechanics question set.

For each numbered fact below, use its evidence text and your own engineering knowledge, then choose one verdict:
- "supported": the evidence states the fact, or states it in different words
- "wrong": the evidence contradicts it, or the fact is incorrect engineering
- "unsupported": no evidence covers it, and it is plausible but unproven

If the verdict is "wrong", write a corrected fact in "fix": one short sentence, correct engineering, same subject.
Do not rewrite facts that are merely worded differently. Do not be lenient about real errors.

Return JSON only: {"items":[{"i":1,"verdict":"supported|wrong|unsupported","fix":"..."}]}

FACTS
{facts}"""


def chat(prompt: str) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 1200,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def parse(t: str) -> List[Dict[str, Any]]:
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return []
    try:
        return json.loads(m.group(0)).get("items") or []
    except json.JSONDecodeError:
        return []


def main() -> None:
    by_cid = {c.cid: " ".join(c.text.split())[:700] for c in index().chunks if c.cid}
    panels = {p["component_id"]: p["text"] for p in json.load(open(PANELS, encoding="utf-8"))}
    panels.update({o["system"]: o["text"] for o in json.load(open(OVERV, encoding="utf-8"))})

    gold = [json.loads(l) for l in open(GOLD)]
    tasks: List[Tuple[int, int]] = []  # (row index, point index)
    batches: List[List[Tuple[int, int]]] = []
    for ri, row in enumerate(gold):
        for pi in range(len(row["key_points"])):
            tasks.append((ri, pi))
    for t in tasks:
        batches.append([t])

    def evidence_for(row: Dict[str, Any], kp: str) -> str:
        ev = (row.get("evidence") or {}).get(kp) or []
        texts = [by_cid.get(e.get("chunk", ""), "") for e in ev]
        text = " ".join(t for t in texts if t)
        if not text:
            text = panels.get(row["expected_component"] or row["expected_system"], "")[:700]
        return text or "(no evidence available)"

    def run(batch: List[Tuple[int, int]]) -> List[Tuple[int, int, Dict[str, Any]]]:
        lines = []
        for n, (ri, pi) in enumerate(batch, 1):
            row = gold[ri]
            kp = row["key_points"][pi]
            lines.append("%d. FACT: %s\n   SUBJECT: %s\n   EVIDENCE: %s"
                         % (n, kp, row["expected_component"] or row["expected_system"],
                            evidence_for(row, kp)))
        items = []
        for attempt in range(3):
            try:
                items = parse(chat(PROMPT.replace("{facts}", "\n".join(lines))))
                if items:
                    break
            except Exception:
                pass
            time.sleep(1.5 * (attempt + 1))
        out = []
        for it in items:
            i = it.get("i")
            if isinstance(i, int) and 1 <= i <= len(batch):
                ri, pi = batch[i - 1]
                out.append((ri, pi, it))
        return out

    results: List[Tuple[int, int, Dict[str, Any]]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for n, part in enumerate(pool.map(run, batches), 1):
            results += part
            if n % 50 == 0:
                print("  %d/%d | audited %d" % (n, len(batches), len(results)), flush=True)

    log = []
    counts = {"supported": 0, "wrong": 0, "unsupported": 0}
    for ri, pi, it in results:
        verdict = str(it.get("verdict", "")).lower()
        if verdict not in counts:
            continue
        counts[verdict] += 1
        if verdict == "wrong":
            fix = re.sub(r"\s+", " ", str(it.get("fix") or "")).strip()
            old = gold[ri]["key_points"][pi]
            if 6 <= len(fix.split()) <= 40:
                gold[ri]["key_points"][pi] = fix
                log.append({"id": gold[ri]["id"], "old": old, "new": fix})
            else:
                log.append({"id": gold[ri]["id"], "old": old, "new": None})
    # observed contradictions are the strongest signal; keep them for the record
    with open(GOLD, "w") as f:
        for row in gold:
            f.write(json.dumps(row) + "\n")
    json.dump(log, open(os.path.join(ROOT, "reports", "gold_fixes.json"), "w"), indent=1)
    print("audited:", sum(counts.values()), "of", len(tasks), dict(counts))
    print("rewritten:", sum(1 for x in log if x["new"]))
    for x in log[:12]:
        print("  -", x["id"], "|", x["old"][:70], "->", (x["new"] or "FLAGGED")[:70])


if __name__ == "__main__":
    main()
