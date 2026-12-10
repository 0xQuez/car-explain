#!/usr/bin/env python3
"""Render eval/gold.jsonl into reports/EVAL_SET.md so the question set can be read and reviewed."""
import json, os, re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
qs = {q["id"]: q for q in (json.loads(l) for l in open(os.path.join(ROOT, "eval", "questions.jsonl")))}
gold = [json.loads(l) for l in open(os.path.join(ROOT, "eval", "gold.jsonl"))]
gold.sort(key=lambda g: (g["expected_system"], g["id"]))

tier = Counter(g["tier"] for g in gold)
status = Counter(g["status"] for g in gold)
by_sys = Counter(g["expected_system"] for g in gold)
templates = Counter(g["id"].rsplit("-", 1)[-1] for g in gold)

lines = []
lines.append("# Evaluation set, 204 questions\n")
lines.append("## What is being tested\n")
lines.append("Every question checks one thing: can the system answer a plain question about a named car part, "
             "and can it do so from the library, with citations.\n")
lines.append("| Template | Count | Example |\n|---|---|---|")
ex = defaultdict(list)
for g in gold:
    ex[g["id"].rsplit("-", 1)[-1]].append(g["query"])
for t in ("overview", "function", "role", "failure"):
    lines.append("| %s | %d | %s |" % (t, templates[t], ex[t][0] if ex[t] else ""))
lines.append("")
lines.append("## Coverage\n")
lines.append("| System | Questions |\n|---|---|")
for s, c in by_sys.most_common():
    lines.append("| %s | %d |" % (s, c))
lines.append("")
lines.append("## Where the gold answers come from\n")
lines.append("| Tier | Count | Meaning |\n|---|---|---|")
lines.append("| authored | %d | Our own prose, written from cited sources in `kb/authored/`. Highest trust. |" % tier["authored"])
lines.append("| model | %d | A model wrote the reference without seeing the corpus, then each key point was "
             "checked against a reputable shippable chunk. |" % tier["model"])
lines.append("")
lines.append("| Status | Count | Meaning |\n|---|---|---|")
lines.append("| authored | %d | Panel or overview exists. |" % status["authored"])
lines.append("| verified | %d | 2 or more gold key points found in reputable corpus text. |" % status["verified"])
lines.append("| partial | %d | 1 key point found. |" % status["partial"])
lines.append("| provisional | %d | No corpus support found. Gold is model knowledge only. |" % status["provisional"])
lines.append("")
lines.append("## How an answer is judged\n")
lines.append("1. **Retrieval target.** Did the top 6 passages include one tagged with the expected component or system? "
             "Mechanical, from chunk metadata.\n")
lines.append("2. **Grounding.** Does every sentence cite a passage, and does that passage contain the sentence's key "
             "terms? Mechanical, no model involved.\n")
lines.append("3. **Correctness.** A model reads the question, the gold answer and its key points, then scores the answer "
             "1 to 5 and lists which key points it actually states. Style is explicitly not rewarded.\n")
lines.append("4. **Coverage.** Share of gold key points present in the answer.\n")
lines.append("5. **Human review.** `reports/live_eval_sample.md` holds 20 transcripts for eyeball checking.\n")
lines.append("A pass is a correctness score of 4 or 5.\n")
lines.append("---\n")
lines.append("## The questions\n")

cur = None
for g in gold:
    if g["expected_system"] != cur:
        cur = g["expected_system"]
        lines.append("\n### %s\n" % cur)
        lines.append("| id | question | gold status | gold answer |\n|---|---|---|---|")
    ans = re.sub(r"\s+", " ", g.get("gold_answer") or "").replace("|", "/")
    if len(ans) > 260:
        ans = ans[:257] + "…"
    lines.append("| `%s` | %s | %s | %s |" % (g["id"], g["query"], g["status"], ans or "(none)"))

out = os.path.join(ROOT, "reports", "EVAL_SET.md")
open(out, "w").write("\n".join(lines) + "\n")
print("wrote", out, len(lines), "lines")
