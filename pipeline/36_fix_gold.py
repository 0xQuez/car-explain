#!/usr/bin/env python3
"""Pick gold key points by question type instead of taking the first three sentences.

The first version used the opening sentences of an authored panel for every question about
that part, so a failure question was graded against a definition. This rewrites those rows.
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANELS = {p["component_id"]: p for p in json.load(open(os.path.join(ROOT, "kb", "authored", "panels.json")))}
OVERV = {o["system"]: o for o in json.load(open(os.path.join(ROOT, "kb", "authored", "system_overviews.json")))}
GOLD = os.path.join(ROOT, "eval", "gold.jsonl")

FAIL = re.compile(r"\b(fail|worn|wear|crack|leak|noise|symptom|overheat|slip|break|seiz|replace|repair|damage|"
                  r"misfire|knock|rumble|smoke|loss|drop|warp|clog|burn)\b", re.I)
FUNC = re.compile(r"\b(job|does|turns|moves|converts|carries|holds|seals|controls|drives|opens|closes|"
                  r"pressure|flow|transfers|absorbs|reduces|prevents|allows)\b", re.I)


def pick(text, kind, n=3):
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > 3]
    if not sents:
        return []
    pattern = FAIL if kind == "failure" else FUNC
    scored = [(len(pattern.findall(s)), i, s) for i, s in enumerate(sents)]
    scored.sort(key=lambda t: (-t[0], t[1]))
    chosen = [s for sc, _, s in scored[:n] if sc > 0]
    if len(chosen) < n:  # top up in reading order
        for _, _, s in sorted(scored, key=lambda t: t[1]):
            if s not in chosen:
                chosen.append(s)
            if len(chosen) == n:
                break
    return chosen[:n]


def main():
    rows = [json.loads(l) for l in open(GOLD)]
    changed = 0
    for r in rows:
        if r.get("tier") != "authored":
            continue
        src = OVERV.get(r["expected_system"]) if r["kind"] == "system" else PANELS.get(r["expected_component"])
        if not src:
            continue
        kind = "failure" if r["id"].endswith("-failure") else "func"
        kp = pick(src["text"], kind)
        if kp and kp != r.get("key_points"):
            r["key_points"] = kp
            changed += 1
    with open(GOLD, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("gold rows updated:", changed)


if __name__ == "__main__":
    main()
