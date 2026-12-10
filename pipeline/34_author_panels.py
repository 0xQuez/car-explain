#!/usr/bin/env python3
"""Author the 53 missing component panels.

For each component: pull the best corpus passages, ask for three blocks (what it is, how it
works, what fails), then check the result mechanically before it is accepted:

  support  - share of sentences whose key terms appear in the passages the model cited
  copy     - longest run of words shared with any source (handled by 13_authoring_check)

Nothing is written when support is very low; those components are reported for manual work.
Existing panels are never touched.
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
from rag import credential, index, load_env, tokenize  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
PANELS = os.path.join(ROOT, "kb", "authored", "panels.json")

STOP = set("""a an the and or of to in for on with is are was were be been it its this that these those what how why
when where which who do does did can could should would will may might must as at by from into about over under
between than then there their they you your i we our not no if so but also more most some any all each other such
only own same very just""".split())


def terms(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def passages(component: str, name: str, system: str, k: int = 6) -> List[Dict[str, Any]]:
    idx = index()
    seen, out = set(), []
    for q in (f"{name} how it works", f"{name} failure symptoms", f"{name} {system}"):
        for score, c in idx.search(q, k):
            if c.i in seen or c.tier == "authored" or not c.text:
                continue
            seen.add(c.i)
            out.append({"n": len(out) + 1, "title": c.title, "url": c.url, "publisher": c.publisher,
                        "text": " ".join(c.text.split())[:900]})
            if len(out) >= k:
                return out
    return out


def llm(prompt: str, timeout: int = 90) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": 0.2, "max_tokens": 700,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def parse(text: str) -> Dict[str, Any]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


PROMPT = """Write a short reference panel about one car part. It will be shown to a curious
non-expert who clicked that part in a 3D model of a BMW 5 Series.

Part: {name}
System: {system}

Rules:
- Plain English. Short sentences. No marketing. No invented part numbers or torque figures.
- Cover exactly three things: what it is, how it works, what goes wrong.
- 150 to 190 words total, one continuous paragraph.
- Use the passages below for specifics. Put [n] after a sentence that uses passage n.
- If a passage does not cover something, rely on standard automotive engineering rather than guessing.

Passages:
{passages}

Return JSON only:
{{"text": "<the paragraph>", "key_claims": ["<claim>", "<claim>", "<claim>"], "used": [1, 2]}}"""


def support_score(text: str, passages_: List[Dict[str, Any]]) -> float:
    """Share of sentences whose key terms appear in at least one supplied passage."""
    pool = terms(" ".join(p["text"] + " " + p["title"] for p in passages_))
    sents = [s for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > 4]
    if not sents:
        return 0.0
    hit = 0
    for s in sents:
        t = terms(s)
        if t and len(t & pool) / len(t) >= 0.5:
            hit += 1
    return round(hit / len(sents), 2)


def build(component: str, name: str, system: str) -> Dict[str, Any]:
    ps = passages(component, name, system)
    block = "\n\n".join(f"[{p['n']}] {p['title']} ({p['publisher']})\n{p['text']}" for p in ps)
    data = parse(llm(PROMPT.format(name=name, system=system, passages=block or "(no passages found)")))
    text = re.sub(r"\s+", " ", (data.get("text") or "").strip())
    if len(text) < 200:
        return {"component_id": component, "ok": False, "reason": "short or unparsed",
                "raw": text[:120], "support": 0.0}
    used = [n for n in (data.get("used") or []) if isinstance(n, int)]
    cited = [p for p in ps if p["n"] in used] or ps
    sup = support_score(text, cited)
    return {
        "component_id": component, "system": system, "title": name, "status": "draft",
        "text": text,
        "support": sup,
        "key_claims": data.get("key_claims") or [],
        "sources": [{"url": p["url"], "host": re.sub(r"^www\.", "", p["url"].split("/")[2]) if p["url"].count("/") >= 2 else p["publisher"]}
                    for p in cited[:3] if p["url"]],
        "ok": sup >= 0.4,
    }


def main() -> None:
    panels = json.load(open(PANELS, encoding="utf-8"))
    have = {p["component_id"] for p in panels}
    tax = json.load(open(os.path.join(ROOT, "pipeline", "taxonomy.json"), encoding="utf-8"))
    todo = [(c["id"], c["name"], s["id"]) for s in tax["systems"] for c in s["components"] if c["id"] not in have]
    print("authoring %d panels (credential %s)" % (len(todo), bool(credential())))

    results: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(build, c, n, s): c for c, n, s in todo}
        for i, f in enumerate(futures, 1):
            cid = futures[f]
            try:
                r = f.result()
            except Exception as e:  # noqa: BLE001
                r = {"component_id": cid, "ok": False, "reason": "%s: %s" % (type(e).__name__, e), "support": 0.0}
            results.append(r)
            print("  %2d/%d %-22s support=%s %s" % (i, len(futures), cid, r.get("support"),
                                                     "" if r.get("ok") else "SKIPPED " + str(r.get("reason", ""))))
            sys.stdout.flush()

    good = [r for r in results if r.get("ok")]
    bad = [r for r in results if not r.get("ok")]
    for r in good:
        r.pop("ok", None)
        panels.append(r)
    json.dump(panels, open(PANELS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump(bad, open(os.path.join(ROOT, "reports", "panels_rejected.json"), "w"), indent=1)
    print("\naccepted %d, rejected %d, panels now %d" % (len(good), len(bad), len(panels)))
    print("mean support:", round(sum(r["support"] for r in good) / max(1, len(good)), 2))


if __name__ == "__main__":
    main()
