#!/usr/bin/env python3
"""Score the live /api/ask endpoint against eval/gold.jsonl.

Four measurements per question:
  target     - did retrieval return a passage tagged with the expected component/system?
  grounded   - does every answer sentence cite a passage, and does that passage contain the
               sentence's key terms? (mechanical, no model)
  correctness- a model compares the answer to the gold reference and says which gold key
               points it covers. This grades the answer, not the retrieval.
  coverage   - share of gold key points that appear in the answer.

Writes reports/live_eval.json, live_eval.md, live_eval_failures.csv, live_eval_sample.md
"""
from __future__ import annotations

import csv
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.environ.get("RAG_API", "http://127.0.0.1:8788")
sys.path.insert(0, os.path.join(ROOT, "server"))
from rag import credential, load_env  # noqa: E402

load_env(os.path.join(ROOT, ".env"))
STOP = set("a an the and or of to in for on with is are was were be been it its this that these those what how why "
           "when where which who do does did can could should would will may might must as at by from into about over "
           "under between than then there their they you your i we our not no if so but also more most some any all".split())


def words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def post(path: str, payload: Dict[str, Any], timeout: int = 90) -> Dict[str, Any]:
    req = urllib.request.Request(f"{API}{path}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def judge(question: str, answer: str, gold: Dict[str, Any], passages: List[Dict[str, Any]]) -> Dict[str, Any]:
    cred = credential()
    if not cred:
        return {"score": None, "covered": [], "why": "no credential"}
    base, key, model = cred
    points = gold.get("key_points") or []
    point_list = "\n".join(f"{i}. {p}" for i, p in enumerate(points, 1)) or "1. (none supplied)"
    prompt = (
        "You are grading a car-mechanics answer against a reference.\n\n"
        f"Question: {question}\n\n"
        f"Reference answer:\n{gold.get('gold_answer', '')}\n\n"
        f"Reference key points:\n{point_list}\n\n"
        f"Answer being graded:\n{answer}\n\n"
        "Scoring: 5 = matches the reference and covers all key points; 4 = correct and covers most; "
        "3 = partly correct or misses a key point; 2 = mostly wrong or too vague; 1 = wrong or empty.\n"
        "Do not reward style. Do not punish wording differences. Reward facts.\n"
        'Return JSON only: {"score": <1-5>, "covered": [<numbers of key points the answer states>], "why": "<15 words>"}'
    )
    body = json.dumps({"model": model, "temperature": 0,
                       "messages": [{"role": "user", "content": prompt}],
                       "response_format": {"type": "json_object"}}).encode()
    req = urllib.request.Request(f"{base.rstrip('/')}/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
        text = data["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", text, re.S)
        d = json.loads(m.group(0)) if m else {}
        return {"score": d.get("score"), "covered": d.get("covered") or [], "why": d.get("why", "")}
    except Exception as e:  # noqa: BLE001
        return {"score": None, "covered": [], "why": "judge error %s" % type(e).__name__}


def longest_run(answer: str, passages: List[Dict[str, Any]]) -> int:
    """Longest contiguous word run shared with any passage. Proof the answer is written, not pasted."""
    a = re.findall(r"[a-z0-9]+", answer.lower())
    best = 0
    for p in passages:
        b = re.findall(r"[a-z0-9]+", (p.get("snippet") or "").lower())
        if not b:
            continue
        idx = {}
        for j, w in enumerate(b):
            idx.setdefault(w, []).append(j)
        prev = [0] * (len(b) + 1)
        for i in range(1, len(a) + 1):
            cur = [0] * (len(b) + 1)
            for j in idx.get(a[i - 1], []):
                cur[j + 1] = prev[j] + 1
                if cur[j + 1] > best:
                    best = cur[j + 1]
            prev = cur
    return best


def check_grounding(answer: str, passages: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_n = {p["n"]: p for p in passages}
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if len(s.split()) > 4]
    if not sentences:
        return {"sentences": 0, "cited": 0, "supported": 0, "coverage": 0.0, "support": 0.0}
    cited = supported = 0
    for s in sentences:
        refs = [r for r in (int(x) for x in re.findall(r"\[(\d+)\]", s)) if r in by_n]
        if not refs:
            continue
        cited += 1
        key_terms = words(s)
        best = 0.0
        for r in refs:
            pw = words(by_n[r].get("snippet", "") + " " + by_n[r].get("title", ""))
            if key_terms:
                best = max(best, len(key_terms & pw) / len(key_terms))
        if best >= 0.35:
            supported += 1
    return {"sentences": len(sentences), "cited": cited, "supported": supported,
            "coverage": round(cited / len(sentences), 3), "support": round(supported / len(sentences), 3)}


def run_one(q: Dict[str, Any], gold: Dict[str, Any]) -> Dict[str, Any]:
    out = {"id": q["id"], "query": q["query"], "kind": q["kind"], "gold_tier": gold.get("tier"),
           "gold_status": gold.get("status"), "expected_system": q["expected_system"],
           "expected_component": q["expected_component"]}
    try:
        r = post("/api/ask", {"question": q["query"], "k": 8})
    except (urllib.error.URLError, TimeoutError) as e:
        out.update({"error": str(e), "target_hit": False, "rank": None, "score": None, "coverage": 0.0})
        return out

    passages = r.get("passages", [])
    want_comp, want_sys = q["expected_component"], q["expected_system"]
    rank = None
    for p in passages:
        tags = set(p.get("components") or [])
        if want_comp in tags or (q["kind"] == "system" and p.get("system") == want_sys):
            rank = p["n"]
            break
        if q["kind"] == "component" and want_comp.replace("-", " ") in (p.get("title") or "").lower():
            rank = p["n"]
            break

    ground = check_grounding(r.get("answer", ""), passages)
    ground["longest_copy_run"] = longest_run(r.get("answer", ""), passages)
    j = judge(q["query"], r.get("answer", ""), gold, passages)
    n_points = len(gold.get("key_points") or [])
    covered = len([c for c in j.get("covered") or [] if isinstance(c, int) and 1 <= c <= n_points])
    out.update({"target_hit": rank is not None, "rank": rank, "mode": r.get("mode"),
                "answer": r.get("answer", ""), "grounding": ground,
                "score": j.get("score"), "judge_why": j.get("why"),
                "coverage": round(covered / n_points, 2) if n_points else None,
                "top": ["%d.%s" % (p["n"], p["title"][:40]) for p in passages[:3]]})
    return out


def main() -> None:
    qs = [json.loads(line) for line in open(os.path.join(ROOT, "eval", "questions.jsonl"), encoding="utf-8")]
    golds = {g["id"]: g for g in (json.loads(l) for l in open(os.path.join(ROOT, "eval", "gold.jsonl"), encoding="utf-8"))}
    if len(sys.argv) > 1:
        qs = qs[: int(sys.argv[1])]
    print("questions: %d | api: %s | gold: %d" % (len(qs), API, len(golds)))

    rows: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(run_one, q, golds[q["id"]]) for q in qs if q["id"] in golds]
        for i, f in enumerate(futures, 1):
            rows.append(f.result())
            if i % 25 == 0:
                print("  %d/%d" % (i, len(rows)))
                sys.stdout.flush()

    ok = [r for r in rows if "error" not in r and r.get("score") is not None]
    n = len(rows)
    scores = [r["score"] for r in ok]
    covers = [r["coverage"] for r in ok if r["coverage"] is not None]

    def bucket(sub: List[Dict[str, Any]]) -> Dict[str, Any]:
        s = [r["score"] for r in sub if r.get("score") is not None]
        c = [r["coverage"] for r in sub if r.get("coverage") is not None]
        return {"n": len(sub),
                "target_hit": round(sum(1 for r in sub if r["target_hit"]) / max(1, len(sub)), 3),
                "score": round(sum(s) / max(1, len(s)), 2) if s else None,
                "coverage": round(sum(c) / max(1, len(c)), 2) if c else None,
                "pass_rate": round(sum(1 for x in s if x >= 4) / max(1, len(s)), 3) if s else None}

    by_kind = {k: bucket([r for r in ok if r["kind"] == k]) for k in ("system", "component")}
    by_status: Dict[str, Any] = {}
    for st in ("authored", "verified", "partial", "provisional", "error"):
        sub = [r for r in ok if r["gold_status"] == st]
        if sub:
            by_status[st] = bucket(sub)

    runs = [r["grounding"].get("longest_copy_run", 0) for r in rows]
    copy_stats = {
        "mean_longest_run": round(sum(runs) / max(1, len(runs)), 1),
        "max_longest_run": max(runs) if runs else 0,
        "share_8_plus": round(sum(1 for x in runs if x >= 8) / max(1, len(runs)) * 100, 1),
    }
    summary = {
        "questions": n, "scored": len(ok), "errors": n - len(ok),
        "target_hit_rate": round(sum(1 for r in ok if r["target_hit"]) / max(1, len(ok)), 3),
        "target_hit_at_1": round(sum(1 for r in ok if r["rank"] == 1) / max(1, len(ok)), 3),
        "citation_coverage": round(sum(r["grounding"]["coverage"] for r in ok) / max(1, len(ok)), 3),
        "citation_support": round(sum(r["grounding"]["support"] for r in ok) / max(1, len(ok)), 3),
        "correctness_mean": round(sum(scores) / max(1, len(scores)), 2) if scores else None,
        "key_point_coverage": round(sum(covers) / max(1, len(covers)), 2) if covers else None,
        "pass_rate": round(sum(1 for s in scores if s >= 4) / max(1, len(scores)), 3) if scores else None,
        "by_kind": by_kind, "by_gold_status": by_status,
        "run_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }

    reps = os.path.join(ROOT, "reports")
    os.makedirs(reps, exist_ok=True)
    summary["copying"] = copy_stats
    json.dump({"summary": summary, "rows": rows}, open(os.path.join(reps, "live_eval.json"), "w"), indent=1)

    weak = sorted([r for r in ok if (r.get("score") or 0) < 4], key=lambda r: ((r.get("score") or 0), r["id"]))
    with open(os.path.join(reps, "live_eval_failures.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "query", "gold_status", "score", "coverage", "target_hit", "why", "answer"])
        for r in weak:
            w.writerow([r["id"], r["query"], r["gold_status"], r.get("score"), r.get("coverage"),
                        r["target_hit"], r.get("judge_why"), r["answer"][:400]])

    step = max(1, len(ok) // 20)
    with open(os.path.join(reps, "live_eval_sample.md"), "w") as f:
        f.write("# Live eval sample for human review\n\n%s\n\n" % summary["run_at"])
        for r in ok[::step][:20]:
            g = golds[r["id"]]
            f.write("## %s — %s\n" % (r["id"], r["query"]))
            f.write("- gold (%s): %s\n" % (g.get("status"), (g.get("gold_answer") or "")[:400]))
            f.write("- answer: %s\n" % r["answer"])
            f.write("- score %s · coverage %s · retrieval hit %s (rank %s) · support %s\n\n"
                    % (r.get("score"), r.get("coverage"), r["target_hit"], r["rank"], r["grounding"]["support"]))

    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
