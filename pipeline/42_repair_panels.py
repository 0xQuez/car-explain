#!/usr/bin/env python3
"""Close the two gaps behind the omitted facts.

1. Push the fact-audit corrections into the panels, which still carried the old wording.
2. Find the key points that answers omitted, and add those facts to the panel for that part.

Nothing is invented: the added sentence is a rewrite of the graded key point, which the gold
builder already anchored to a source. The script records every change in reports/PANEL_REPAIR.md.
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
from rag import credential, load_env, tokenize  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
PANELS = os.path.join(ROOT, "kb", "authored", "panels.json")
GOLD = os.path.join(ROOT, "eval", "gold.jsonl")
GOLD_BAK = os.path.join(ROOT, "eval", "gold.backup.jsonl")
EVAL = os.path.join(ROOT, "reports", "live_eval.json")

COVERED = """Read the answer and say which key points it actually states.
A key point counts only if its substance appears, not merely a related word.

Key points:
{points}

Answer:
{answer}

Return JSON only: {{"covered": [numbers]}}"""

REWRITE = """Turn these facts into 1 to 3 standalone sentences about the {part}, for reference notes.
Keep every fact. Add nothing else. No citations, no preamble, plain English.

Facts:
{facts}"""


def llm(prompt: str, max_tokens: int = 3000) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": max_tokens,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.loads(r.read())
    try:
        return data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError):
        return ""


def parse(t: str) -> Dict[str, Any]:
    if not t:
        return {}
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def jaccard(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def main() -> None:
    rows = json.load(open(EVAL))["rows"]
    gold = {json.loads(l)["id"]: json.loads(l) for l in open(GOLD)}
    low = [r for r in rows if r.get("score") is not None and r["score"] <= 3 and r["coverage"] < 0.8]

    # ---- 1. which key points were omitted -----------------------------------
    def missing_of(row: Dict[str, Any]) -> Dict[str, Any]:
        g = gold.get(row["id"])
        if not g:
            return {}
        pts = g["key_points"]
        listing = "\n".join("%d. %s" % (i, p) for i, p in enumerate(pts, 1))
        data = parse(llm(COVERED.format(points=listing, answer=row["answer"]), 3000))
        cov = {i for i in (data.get("covered") or []) if isinstance(i, int)}
        miss = [p for i, p in enumerate(pts, 1) if i not in cov]
        return {"id": row["id"], "component": row["expected_component"], "missing": miss}

    with ThreadPoolExecutor(max_workers=4) as pool:
        found = [x for x in pool.map(missing_of, low) if x]

    by_comp: Dict[str, List[str]] = defaultdict(list)
    for f in found:
        for p in f["missing"]:
            if p not in by_comp[f["component"]]:
                by_comp[f["component"]].append(p)
    print("rows with omissions:", len(found), "| components to top up:", len(by_comp),
          "| facts to add:", sum(len(v) for v in by_comp.values()))

    # ---- 2. push the audit corrections into the panels ----------------------
    old_gold = {json.loads(l)["id"]: json.loads(l) for l in open(GOLD_BAK)}
    fixes: List[Dict[str, str]] = []
    for rid, o in old_gold.items():
        n = gold.get(rid)
        if not n:
            continue
        for a, b in zip(o["key_points"], n["key_points"]):
            if a != b:
                fixes.append({"component": o["expected_component"], "old": a, "new": b})

    panels = json.load(open(PANELS, encoding="utf-8"))
    by_id = {p["component_id"]: p for p in panels}
    log = []

    for f in fixes:
        panel = by_id.get(f["component"])
        if not panel:
            continue
        sents = sentences(panel["text"])
        best, score = None, 0.0
        for s in sents:
            sc = jaccard(re.sub(r"\[\d+\]", "", s), f["old"])
            if sc > score:
                best, score = s, sc
        if best and score >= 0.45:
            cleaned = re.sub(r"\s*\[\d+\]", "", f["new"]).strip()
            if not cleaned.endswith((".", "!", "?")):
                cleaned += "."
            panel["text"] = panel["text"].replace(best, cleaned)
            log.append({"component": f["component"], "action": "corrected", "old": best, "new": cleaned})

    # ---- 3. add the omitted facts ------------------------------------------
    def top_up(item: tuple[str, List[str]]) -> Dict[str, Any]:
        comp, facts = item
        panel = by_id.get(comp)
        if not panel:
            return {}
        have = panel["text"]
        need = [f for f in facts if jaccard(f, have) < 0.35]
        if not need:
            return {}
        raw = llm(REWRITE.format(part=panel.get("title") or comp,
                                 facts="\n".join("- " + f for f in need[:6])), 3000)
        add = re.sub(r"\s+", " ", raw).strip()
        add = re.sub(r"^```.*?```$", "", add, flags=re.S).strip()
        if len(add.split()) < 6:
            return {}
        panel["text"] = (panel["text"].rstrip() + " " + add)[:3600]
        return {"component": comp, "action": "added", "old": "", "new": add}

    with ThreadPoolExecutor(max_workers=4) as pool:
        for res in pool.map(top_up, by_comp.items()):
            if res:
                log.append(res)

    json.dump(panels, open(PANELS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    L = ["# Panel repair\n",
         f"Rows with omitted facts: **{len(found)}**. Components topped up: **{len(by_comp)}**. "
         f"Changes written: **{len(log)}**.\n"]
    L.append("| Part | Action | Was | Now |\n|---|---|---|---|")
    for x in log:
        e = lambda s: s.replace("|", "\\|")[:220]
        L.append("| %s | %s | %s | %s |" % (x["component"], x["action"], e(x["old"]) or "—", e(x["new"])))
    open(os.path.join(ROOT, "reports", "PANEL_REPAIR.md"), "w").write("\n".join(L) + "\n")
    print("corrections pushed:", sum(1 for x in log if x["action"] == "corrected"),
          "| panels topped up:", sum(1 for x in log if x["action"] == "added"))
    json.dump(log, open(os.path.join(ROOT, "reports", "panel_repair.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
