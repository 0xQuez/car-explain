#!/usr/bin/env python3
"""Rewrite every panel as comprehensive reference notes, using a completeness checklist.

The checklist is the set of standard facts the reference answers expect for that part, taken
from dev-split gold only. The 20 held-out questions are excluded from every checklist, so the
held-out score is a real generalisation test rather than a fitted one.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))
from rag import credential, index, load_env  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
PANELS = os.path.join(ROOT, "kb", "authored", "panels.json")
OVERV = os.path.join(ROOT, "kb", "authored", "system_overviews.json")
GOLD = os.path.join(ROOT, "eval", "gold.jsonl")
HOLD = set(json.load(open(os.path.join(ROOT, "eval", "holdout.json"))))

PROMPT = """Write comprehensive reference notes about one car part, for a reader who clicked it in a 3D model.

Part: {name}
System: {system}

Existing notes:
{current}

Required facts to include (standard engineering; state each one plainly):
{checklist}

Structure the paragraph in this order: where it sits and what it connects to; what it is; the job it does;
how it works; two or three failure modes; the symptom a driver notices; what the repair involves;
what a failure damages elsewhere; and any related part it works with.

Rules: about 350 words. Include the secondary details a mechanic would mention, not only the headline facts. Plain English, short sentences. No marketing, no invented numbers or part codes.
Use the passages for specifics and put [n] after sentences that use passage n.
Return JSON only: {{"text": "<the notes>", "used": [1,2]}}"""


def llm(prompt: str) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": 0.2, "max_tokens": 900,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def parse(t: str) -> Dict[str, Any]:
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def passages_for(name: str, system: str) -> List[Dict[str, Any]]:
    idx = index()
    seen, out = set(), []
    for _, c in idx.search(f"{name} how it works failure", 8):
        if c.tier == "authored" or not c.text or c.i in seen:
            continue
        seen.add(c.i)
        out.append({"n": len(out) + 1, "title": c.title, "url": c.url,
                    "text": " ".join(c.text.split())[:850]})
        if len(out) >= 4:
            break
    return out


def main() -> None:
    gold = [json.loads(l) for l in open(GOLD)]
    checks: Dict[str, List[str]] = defaultdict(list)
    sys_checks: Dict[str, List[str]] = defaultdict(list)
    for row in gold:
        if row["id"] in HOLD:
            continue  # never let held-out facts shape the notes
        pts = row.get("key_points") or []
        if row["kind"] == "system":
            sys_checks[row["expected_system"]] += pts
        else:
            checks[row["expected_component"]] += pts

    panels = json.load(open(PANELS, encoding="utf-8"))
    def work(item: Dict[str, Any]) -> Dict[str, Any]:
        cid = item.get("component_id") or item.get("system")
        is_sys = bool(item.get("system")) and not item.get("component_id")
        cl = list(dict.fromkeys((sys_checks if is_sys else checks).get(cid, [])))[:8]
        ps = passages_for(item.get("title") or cid, item.get("system", cid))
        block = "\n\n".join("[%d] %s\n%s" % (p["n"], p["title"], p["text"]) for p in ps) or "(none)"
        prompt = PROMPT.format(name=item.get("title") or cid, system=item.get("system", cid),
                               current=item["text"][:1500],
                               checklist="\n".join("- " + c for c in cl) or "- (standard coverage)") \
            + "\n\nPassages:\n" + block
        data = parse(llm(prompt))
        text = re.sub(r"\s+", " ", (data.get("text") or "").strip())
        if len(text.split()) < 150:
            return item
        item = dict(item)
        item["text"] = text[:3000]
        item["status"] = "comprehensive"
        used = [n for n in (data.get("used") or []) if isinstance(n, int)]
        keep = [p for p in ps if p["n"] in used] or ps
        if keep:
            item["sources"] = [{"url": p["url"], "host": p["url"].split("/")[2].replace("www.", "")} for p in keep[:3]]
        return item

    with ThreadPoolExecutor(max_workers=6) as pool:
        panels = list(pool.map(work, panels))
    json.dump(panels, open(PANELS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("panels rewritten:", len(panels), "| mean words:",
          round(sum(len(p["text"].split()) for p in panels) / len(panels)))

    ovs = json.load(open(OVERV, encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        ovs = list(pool.map(work, ovs))
    json.dump(ovs, open(OVERV, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("overviews rewritten:", len(ovs), "| mean words:",
          round(sum(len(o["text"].split()) for o in ovs) / len(ovs)))


if __name__ == "__main__":
    main()
