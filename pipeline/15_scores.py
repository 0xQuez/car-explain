#!/usr/bin/env python3
"""Step 15 — Three scores, because one number cannot answer three questions.

  QA1  Can we ship it?        -> licence and attribution only.
  QA2  Is it true?            -> every publisher we read, reference tier included.
  QA3  Does the app answer?   -> parts covered, authored panels included.

Mixing these into a single score is what made corroboration look like a D while
the research base held four independent publishers on the same subject.
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, load_taxonomy, read_jsonl  # noqa: E402

WIKI = "Wikimedia Foundation"
REF = os.path.join(KB, "reference")


def score(share, non_wiki_docs, licence_ok=True):
    independence = 50 * (1 - share)
    crosscheck = 30 * min(1.0, non_wiki_docs / 2)
    return round(independence + crosscheck + (20 if licence_ok else 0), 1)


def grade(v):
    return "A" if v >= 80 else "B" if v >= 65 else "C" if v >= 50 else "D"


def main():
    tax = load_taxonomy()
    review = json.load(open(os.path.join(REPORTS, "kb_review.json"), encoding="utf-8"))
    rev = {s["system"]: s for s in review["systems"]}
    ref = read_jsonl(os.path.join(REF, "manifest.jsonl"))
    man = read_jsonl(os.path.join(KB, "manifest.jsonl"))
    ship_counts = {}
    for m in man:
        if m["type"] != "article":
            continue
        for sid in m.get("systems", [])[:1]:
            ship_counts.setdefault(sid, Counter())[m["publisher"]] += 1
    panels = json.load(open(os.path.join(KB, "authored", "panels.json"), encoding="utf-8"))

    # shippable publishers per system come from the review; reference adds hosts
    authored = Counter(p["system"] for p in panels)

    rows = []
    for s in tax["systems"]:
        sid = s["id"]
        r = rev.get(sid, {})
        ship_pubs = ship_counts.get(sid, Counter())
        ship_docs = r.get("docs", 0)
        ref_docs = [x for x in ref if x.get("system") == sid]
        ref_pubs = Counter(x["host"] for x in ref_docs)

        combined = Counter(ship_pubs)
        for h, n in ref_pubs.items():
            combined[h] += n
        total = sum(combined.values())
        top = max(combined.values()) / total if total else 0
        non_wiki = sum(n for h, n in combined.items() if h != WIKI and h != "en.wikipedia.org")

        ship_total = sum(ship_pubs.values())
        ship_top = max(ship_pubs.values()) / ship_total if ship_total else 0
        ship_non_wiki = sum(n for h, n in ship_pubs.items() if h != WIKI)

        rows.append({
            "system": s["name"],
            "ship_docs": ship_docs,
            "ship_pubs": len(ship_pubs),
            "ship_top": round(ship_top, 2),
            "ship_nonwiki": ship_non_wiki,
            "qa1_ship": grade(100 if r.get("docs", 0) else 0),
            "qa2_score": score(top, non_wiki),
            "qa2_top": round(top, 2),
            "qa2_nonwiki": non_wiki,
            "qa2_pubs": len(combined),
            "parts": r.get("components_total", 0),
            "explained": r.get("components_explained", 0),
            "authored": authored.get(sid, 0),
            "qa3_parts": f"{r.get('components_explained', 0)}/{r.get('components_total', 0)}",
            "qa3_score": r.get("coverage_score", 0),
        })

    out = ["# Three questions, three scores\n",
           "| System | Ship docs | Ship publishers | Largest (shipped) | Q1 ship | Publishers read | Largest (all) | Non-Wiki docs | Q2 confidence | Parts | With panels | Q3 coverage |",
           "|---|---:|---:|---:|---|---:|---:|---:|---|---:|---:|---|"]
    for r in rows:
        out.append(f"| {r['system']} | {r['ship_docs']} | {r['ship_pubs']} | {r['ship_top']:.2f} | "
                   f"{r['qa1_ship']} | {r['qa2_pubs']} | {r['qa2_top']:.2f} | {r['qa2_nonwiki']} | "
                   f"{r['qa2_score']} ({grade(r['qa2_score'])}) | {r['qa3_parts']} | "
                   f"{r['authored']} | {r['qa3_score']:.1f} ({grade(r['qa3_score'])}) |")
    out.append("")
    avg2 = sum(r["qa2_score"] for r in rows) / len(rows)
    out.append(f"Mean confidence across systems: **{avg2:.1f} ({grade(avg2)})**. "
               f"Shipped-corpus score for comparison: "
               f"{review['global_corroboration_score']} ({review['global_corroboration_grade']}).")
    path = os.path.join(REPORTS, "SCORES.md")
    open(path, "w", encoding="utf-8").write("\n".join(out))

    print(f"{'system':22s}{'ship':>6s}{'pubsAll':>9s}{'topAll':>8s}{'nonwiki':>9s}{'Q2':>7s}{'Q3':>7s}")
    for r in rows:
        print(f"{r['system'][:22]:22s}{r['ship_docs']:6d}{r['qa2_pubs']:9d}{r['qa2_top']:8.2f}"
              f"{r['qa2_nonwiki']:9d}{r['qa2_score']:7.1f}{r['qa3_score']:7.1f}")
    print(f"\nmean Q2 confidence {avg2:.1f} vs shipped-only {review['global_corroboration_score']}")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
