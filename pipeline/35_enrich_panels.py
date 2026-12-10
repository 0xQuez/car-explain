#!/usr/bin/env python3
"""Rewrite every panel and system overview so it carries the facts a reference answer needs:
what it is, the job it does, how it works, how it fails, the symptom a driver notices, and what
the repair usually involves. Same length budget, more substance.

Run: python3 pipeline/35_enrich_panels.py [parts|systems]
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
from rag import credential, index, load_env  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
PANELS = os.path.join(ROOT, "kb", "authored", "panels.json")
OVERV = os.path.join(ROOT, "kb", "authored", "system_overviews.json")

PROMPT = """Rewrite this reference panel so it covers every fact a reader would expect, in plain English.

Subject: {name}

Cover, in this order, in one continuous paragraph:
1. what it is
2. the job it does
3. how it works
4. two or three ways it fails
5. the symptom a driver would notice
6. what the repair usually involves (or what happens if it is ignored)

Rules:
- {words} words. Short sentences. No marketing, no invented numbers, no part codes.
- Use the passages below for specifics and put [n] after sentences that use passage n.
- Keep every fact that is already in the current text if it is right.
- Do not hedge and do not skip the failure part.

Current text:
{current}

Passages:
{passages}

Return JSON only: {{"text": "<the paragraph>", "used": [1, 2]}}"""


def llm(prompt: str, timeout: int = 90) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": 0.2, "max_tokens": 800,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def parse(t: str) -> Dict[str, Any]:
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def sources_for(name: str, extra: str = "") -> List[Dict[str, Any]]:
    idx = index()
    seen, out = set(), []
    for _, c in idx.search(f"{name} how it works {extra}", 8):
        if c.tier == "authored" or not c.url or c.i in seen:
            continue
        seen.add(c.i)
        out.append({"n": len(out) + 1, "url": c.url, "title": c.title,
                    "text": " ".join(c.text.split())[:800]})
        if len(out) >= 5:
            break
    return out


def enrich(kind: str, item: Dict[str, Any]) -> Dict[str, Any]:
    name = item.get("title") or item.get("name") or item.get("component_id") or item.get("system")
    ps = sources_for(name, item.get("system", ""))
    block = "\n\n".join("[%d] %s\n%s" % (p["n"], p["title"], p["text"]) for p in ps) or "(none)"
    words = 200 if kind == "parts" else 220
    data = parse(llm(PROMPT.format(name=name, words=words, current=item["text"][:1400], passages=block)))
    text = re.sub(r"\s+", " ", (data.get("text") or "").strip())
    if len(text.split()) < 120:
        return {"id": item.get("component_id") or item.get("system"), "ok": False}
    used = [n for n in (data.get("used") or []) if isinstance(n, int)]
    keep = [p for p in ps if p["n"] in used] or ps
    item = dict(item)
    item["text"] = text
    item["status"] = "draft"
    if keep:
        item["sources"] = [{"url": p["url"], "host": p["url"].split("/")[2].replace("www.", "")} for p in keep[:3]]
    return {"id": item.get("component_id") or item.get("system"), "ok": True, "item": item}


def run(kind: str) -> None:
    path = PANELS if kind == "parts" else OVERV
    items = json.load(open(path, encoding="utf-8"))
    print("%s: enriching %d items" % (kind, len(items)))
    ok = 0
    out: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(enrich, kind, it) for it in items]
        for i, f in enumerate(futures, 1):
            r = f.result()
            if r.get("ok"):
                out.append(r["item"]); ok += 1
            else:
                out.append(items[i - 1])
            if i % 15 == 0:
                print("  %d/%d" % (i, len(items))); sys.stdout.flush()
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("%s: rewrote %d of %d" % (kind, ok, len(items)))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "parts"
    run(what)
