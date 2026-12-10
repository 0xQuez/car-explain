#!/usr/bin/env python3
"""Re-audit every graded fact and repair the ones that are technically wrong.

Each batch is checked for correctness. A fact marked wrong is replaced with the correction,
the reference answer is patched to agree, and every change is written to reports/FACT_AUDIT.md
so the edit can be reviewed by hand.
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
from rag import credential, load_env  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
GOLD = os.path.join(ROOT, "eval", "gold.jsonl")

PROMPT = """Answer directly. Do not explain your reasoning.

You check car-engineering facts for technical accuracy.

For each numbered fact, decide:
- ok: correct as written
- vague: true but too loose to grade an answer against
- wrong: technically incorrect, or attributes something to the wrong part

Be strict about attribution. Examples of wrong: "the crankshaft sets the firing order"
(the camshaft and ignition timing do), "the oil pump pressurises the brake circuit".
Do not flag a fact merely because it is specialised.

Facts:
{facts}

Return JSON only:
{{"results": [{{"i": 1, "verdict": "ok", "why": "", "correct": ""}}]}}
Put the corrected wording in "correct" only when the verdict is wrong or vague."""


def llm(prompt: str) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 4000,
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
    if not isinstance(t, str) or not t:
        return {}
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def main() -> None:
    rows = [json.loads(l) for l in open(GOLD, encoding="utf-8")]

    jobs: List[Dict[str, Any]] = []
    for row in rows:
        for idx, kp in enumerate(row["key_points"]):
            jobs.append({"id": row["id"], "idx": idx, "part": row["expected_component"], "fact": kp})

    batches = [jobs[i:i + 8] for i in range(0, len(jobs), 8)]

    empties = []

    def work(batch: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        listing = "\n".join("%d. [%s] %s" % (n, b["part"], b["fact"]) for n, b in enumerate(batch, 1))
        raw = ""
        for _ in range(3):
            try:
                raw = llm(PROMPT.format(facts=listing))
            except Exception as exc:  # network or provider hiccup
                raw = ""
                last = str(exc)
            if raw.strip():
                break
        data = parse(raw)
        if not data:
            empties.append(len(batch))
        out = []
        for res in data.get("results") or []:
            n = res.get("i")
            if isinstance(n, int) and 1 <= n <= len(batch):
                out.append({**batch[n - 1], "verdict": res.get("verdict", "ok"),
                            "why": (res.get("why") or "").strip(),
                            "correct": (res.get("correct") or "").strip()})
        return out

    verdicts: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for part in pool.map(work, batches):
            verdicts += part
    print("batches:", len(batches), "| empty batches:", len(empties))

    flags = [v for v in verdicts if v["verdict"] in ("wrong", "vague")]
    print("facts checked:", len(verdicts), "| flagged:", len(flags),
          "| wrong:", sum(1 for v in flags if v["verdict"] == "wrong"))

    by_id: Dict[str, Dict[str, Any]] = {r["id"]: r for r in rows}
    changes = []
    for f in flags:
        if f["verdict"] != "wrong" or not f["correct"]:
            continue
        row = by_id[f["id"]]
        old = row["key_points"][f["idx"]]
        new = re.sub(r"\s+", " ", f["correct"]).strip()
        if not new or new == old:
            continue
        row["key_points"][f["idx"]] = new
        changes.append({"id": f["id"], "part": f["part"], "old": old, "new": new, "why": f["why"]})
        # keep the reference answer consistent with the corrected fact
        if old in row["gold_answer"]:
            row["gold_answer"] = row["gold_answer"].replace(old, new)
        ev = row.get("evidence") or {}
        if old in ev:
            ev[new] = ev.pop(old)
            row["evidence"] = ev
        if row.get("status") == "verified":
            row["status"] = "partial"  # the corrected wording no longer has its original chunk

    with open(GOLD, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    json.dump({"checked": len(verdicts), "flags": flags, "changes": changes},
              open(os.path.join(ROOT, "reports", "FACT_AUDIT.json"), "w"), indent=1)

    L = ["# Fact audit\n",
         f"Checked **{len(verdicts)}** graded facts. Flagged **{len(flags)}**; "
         f"**{sum(1 for v in flags if v['verdict']=='wrong')}** were wrong and have been replaced.\n"]
    if changes:
        L.append("## Corrections applied\n")
        L.append("| Part | Was | Now | Reason |\n|---|---|---|---|")
        for c in changes:
            L.append("| %s | %s | %s | %s |" % (c["part"], c["old"], c["new"], c["why"]))
    vague = [v for v in flags if v["verdict"] == "vague"]
    if vague:
        L.append("\n## Left as-is, but loose\n")
        L.append("| Part | Fact | Why it is loose |\n|---|---|---|")
        for v in vague[:40]:
            L.append("| %s | %s | %s |" % (v["part"], v["fact"], v["why"]))
    open(os.path.join(ROOT, "reports", "FACT_AUDIT.md"), "w").write("\n".join(L) + "\n")
    print("corrections applied:", len(changes), "| report: reports/FACT_AUDIT.md")
    for c in changes[:6]:
        print("  -", c["part"], "::", c["old"][:60], "->", c["new"][:60])


if __name__ == "__main__":
    main()
