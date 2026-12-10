#!/usr/bin/env python3
"""Turn reports/live_eval.json into reports/LIVE_EVAL.md."""
import json, os, re
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = json.load(open(os.path.join(ROOT, "reports", "live_eval.json")))
s, rows = d["summary"], d["rows"]
ok = [r for r in rows if r.get("score") is not None]

L = []
L.append("# Live RAG evaluation\n")
L.append("Endpoint: `POST /api/ask` · %s · %d questions\n" % (s["run_at"], s["questions"]))
L.append("## Headline\n")
L.append("| Measure | Value | What it means |\n|---|---|---|")
L.append("| Retrieval hit@6 | %.1f%% | a passage tagged for the expected part came back |" % (s["target_hit_rate"] * 100))
L.append("| Retrieval hit@1 | %.1f%% | that passage was ranked first |" % (s["target_hit_at_1"] * 100))
L.append("| Citation coverage | %.1f%% | answer sentences that carry a citation |" % (s["citation_coverage"] * 100))
L.append("| Citation support | %.1f%% | sentences whose cited passage contains their key terms |" % (s["citation_support"] * 100))
L.append("| Correctness (1-5) | %.2f | judged against the gold reference |" % (s["correctness_mean"] or 0))
L.append("| Key point coverage | %.0f%% | share of gold key points stated in the answer |" % ((s["key_point_coverage"] or 0) * 100))
L.append("| Pass rate (4-5) | %.1f%% | answers a reviewer would accept |" % (s["pass_rate"] * 100))
L.append("")

cp = d["summary"].get("copying") or {}
if cp:
    L.append("## Is the answer written or pasted?\n")
    L.append("Longest run of consecutive words shared between an answer and the passage it cites. "
             "A pasted answer scores high; a written one scores low.\n")
    L.append("| Measure | Value |\n|---|---|")
    L.append("| Mean longest run | %s words |" % cp.get("mean_longest_run"))
    L.append("| Worst case | %s words |" % cp.get("max_longest_run"))
    L.append("| Answers with an 8-word or longer copied run | %s%% |" % cp.get("share_8_plus"))
    L.append("")

L.append("## By question type\n")
L.append("| Type | n | hit@6 | score | coverage | pass |\n|---|---|---|---|---|---|")
for k, v in s["by_kind"].items():
    L.append("| %s | %d | %.1f%% | %.2f | %.0f%% | %.1f%% |" % (k, v["n"], v["target_hit"] * 100, v["score"] or 0,
                                                                  (v["coverage"] or 0) * 100, (v["pass_rate"] or 0) * 100))
L.append("")
try:
    hold = set(json.load(open(os.path.join(ROOT, "eval", "holdout.json"))))
except FileNotFoundError:
    hold = set()
if hold:
    dev = [r for r in ok if r["id"] not in hold]
    hd = [r for r in ok if r["id"] in hold]
    def stats(sub):
        sc = [r["score"] for r in sub if r.get("score") is not None]
        cv = [r["coverage"] for r in sub if r.get("coverage") is not None]
        return (len(sub), sum(sc) / max(1, len(sc)), sum(1 for x in sc if x >= 4) / max(1, len(sc)),
                sum(cv) / max(1, len(cv)))
    L.append("## Fitted vs held-out\n")
    L.append("The panels were written with a checklist drawn from the dev split. These 20 questions never "
             "touched that checklist, so their score is the honest generalisation figure.\n")
    L.append("| Split | n | score | pass | coverage |\n|---|---|---|---|---|")
    for label, sub in (("dev (used for checklists)", dev), ("held-out", hd)):
        n_, sc_, ps_, cv_ = stats(sub)
        L.append("| %s | %d | %.2f | %.0f%% | %.0f%% |" % (label, n_, sc_, ps_ * 100, cv_ * 100))
    L.append("")

L.append("## By gold confidence\n")
L.append("| Gold source | n | score | coverage | pass |\n|---|---|---|---|---|")
for k, v in s["by_gold_status"].items():
    L.append("| %s | %d | %.2f | %.0f%% | %.1f%% |" % (k, v["n"], v["score"] or 0, (v["coverage"] or 0) * 100,
                                                        (v["pass_rate"] or 0) * 100))
L.append("")

tail = defaultdict(list)
for r in ok:
    tail[r["id"].rsplit("-", 1)[-1]].append(r)
L.append("## By question template\n")
L.append("| Template | n | score | pass |\n|---|---|---|---|")
for t in ("overview", "function", "role", "failure"):
    sub = tail.get(t, [])
    if not sub:
        continue
    sc = [r["score"] for r in sub]
    L.append("| %s | %d | %.2f | %.1f%% |" % (t, len(sub), sum(sc) / len(sc), 100 * sum(1 for x in sc if x >= 4) / len(sc)))
L.append("")

bysys = defaultdict(list)
for r in ok:
    bysys[r["expected_system"]].append(r)
L.append("## By system\n")
L.append("| System | n | score | pass |\n|---|---|---|---|")
for k, sub in sorted(bysys.items(), key=lambda kv: sum(r["score"] for r in kv[1]) / len(kv[1])):
    sc = [r["score"] for r in sub]
    L.append("| %s | %d | %.2f | %.1f%% |" % (k, len(sub), sum(sc) / len(sc), 100 * sum(1 for x in sc if x >= 4) / len(sc)))
L.append("")

refused = [r for r in ok if re.search(r"(do not|don't|does not) (directly )?(explain|describe|cover)", r["answer"], re.I)]
L.append("## Refusals\n")
L.append("%d of %d answers (%.0f%%) say the library does not cover the question. Those are honest, and each one names a hole.\n"
         % (len(refused), len(ok), 100 * len(refused) / max(1, len(ok))))
if refused:
    L.append("| Question | Missing |\n|---|---|")
    for r in refused[:25]:
        L.append("| %s | %s |" % (r["query"], r["expected_component"]))
    L.append("")

L.append("## Worst 20\n")
for r in sorted(ok, key=lambda r: (r["score"], -len(r["answer"])))[:20]:
    L.append("### %s — %s (score %s, coverage %s)\n" % (r["id"], r["query"], r["score"], r["coverage"]))
    L.append("> %s\n" % r["answer"][:400].replace("\n", " "))
    L.append("judge: %s\n" % r.get("judge_why", ""))
L.append("")

L.append("## What to author next\n")
missing = defaultdict(int)
for r in refused:
    missing[r["expected_component"]] += 1
L.append("Components the corpus cannot explain, worst first:\n")
L.append("| Component | Questions refused |\n|---|---|")
for k, v in sorted(missing.items(), key=lambda kv: -kv[1])[:30]:
    L.append("| %s | %d |" % (k, v))

out = os.path.join(ROOT, "reports", "LIVE_EVAL.md")
open(out, "w").write("\n".join(L) + "\n")
print("wrote", out)
