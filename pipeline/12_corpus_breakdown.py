#!/usr/bin/env python3
"""Step 12 — Tag the reference lake by system and publish the corpus breakdown.

Two stores, one picture: what we can ship, what we can only read, and where each
of the twelve systems stands against the parts the app will expose.
"""
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CHUNKS, KB, REPORTS, load_taxonomy, read_jsonl  # noqa: E402

REF = os.path.join(KB, "reference")
KEYWORDS = {
    "engine": ["engine", "piston", "cam", "crank", "cylinder", "valve", "timing", "turbo", "displacement"],
    "fuel-system": ["fuel", "injector", "carburetor", "intake", "throttle", "pump", "air_flow"],
    "ignition": ["ignition", "spark", "coil", "distributor", "misfire", "plug"],
    "cooling": ["cool", "radiator", "thermostat", "coolant", "antifreeze", "water_pump"],
    "exhaust": ["exhaust", "catalytic", "muffler", "egr", "oxygen_sensor", "emission"],
    "transmission": ["transmission", "gearbox", "clutch", "converter", "cvt", "shift", "transaxle"],
    "drivetrain": ["driveline", "differential", "axle", "driveshaft", "u_joint", "u-joint",
                   "half_shaft", "half-shaft", "hub", "transfer_case", "cv_joint", "cv-joint", "cv_axle"],
    "suspension": ["suspension", "strut", "shock", "spring", "bushing", "alignment", "sway", "steering"],
    "brakes": ["brake", "caliper", "rotor", "pad", "abs", "stability", "parking"],
    "electrical": ["electrical", "battery", "alternator", "starter", "charging", "wiring", "relay", "sensor"],
    "body-safety": ["body", "frame", "airbag", "seat_belt", "seat-belt", "hvac", "heating", "windshield", "glass"],
    "wheels-tires": ["tire", "tyre", "wheel", "rim", "tpms"],
}


def tag_reference():
    rows = read_jsonl(os.path.join(REF, "manifest.jsonl"))
    changed = 0
    for r in rows:
        if r.get("system"):
            continue
        hay = (r["url"] + " " + r.get("title", "")).lower()
        for system, words in KEYWORDS.items():
            if any(w in hay for w in words):
                r["system"] = system
                changed += 1
                break
        else:
            r["system"] = "unclassified"
    with open(os.path.join(REF, "manifest.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"tagged {changed} reference docs by system")
    return rows


def main():
    tax = load_taxonomy()
    manifest = read_jsonl(os.path.join(KB, "manifest.jsonl"))
    chunks = read_jsonl(os.path.join(CHUNKS, "chunks.jsonl"))
    review = json.load(open(os.path.join(REPORTS, "kb_review.json"), encoding="utf-8"))
    ref = tag_reference()

    ref_by = Counter(r["system"] for r in ref)
    ref_words = defaultdict(int)
    for r in ref:
        ref_words[r["system"]] += r["words"]
    chunk_by = Counter(c["system"] for c in chunks)
    reviews = {s["system"]: s for s in review["systems"]}

    out = ["# Corpus breakdown — car-explain\n",
           f"Vehicle: {tax['vehicle']['name']}\n",
           "Two stores. **Shippable** text may be displayed in the app. "
           "**Reference** text may only be read by an authoring process; it never "
           "reaches the app and never enters the shipped index.\n"]

    out.append("## 1. Headline\n")
    out.append("| | Shippable corpus | Reference lake |")
    out.append("|---|---:|---:|")
    articles = [m for m in manifest if m["type"] == "article"]
    diagrams = [m for m in manifest if m["type"] == "diagram"]
    out.append(f"| Documents | {len(articles)} articles + {len(diagrams)} diagrams | {len(ref)} |")
    out.append(f"| Words | {sum(m['wordcount'] for m in articles):,} | {sum(r['words'] for r in ref):,} |")
    import sqlite3
    pdb = os.path.join(REF, "index.sqlite")
    n_pass = 0
    if os.path.exists(pdb):
        con = sqlite3.connect(pdb)
        n_pass = con.execute("SELECT COUNT(*) FROM passage").fetchone()[0]
        con.close()
    out.append(f"| Chunks / passages | {len(chunks):,} | {n_pass:,} |")
    out.append(f"| Publishers | {len({m['publisher'] for m in articles})} | "
               f"{len({r['host'] for r in ref})} |")
    out.append(f"| Licences | {', '.join(sorted({m['license'] for m in articles}))} | all-rights-reserved |")
    out.append(f"| Ships in app | yes | no |\n")

    out.append("## 2. Per system\n")
    out.append("| System | Shippable docs | Chunks | Explained parts | Diagrams | Ref docs | Ref words | Grade |")
    out.append("|---|---:|---:|---:|---:|---:|---:|---|")
    for s in tax["systems"]:
        sid = s["id"]
        r = reviews.get(sid, {})
        out.append(f"| {s['name']} | {r.get('docs', 0)} | {chunk_by[sid]} | "
                   f"{r.get('components_explained', 0)}/{r.get('components_total', 0)} | "
                   f"{r.get('diagrams', 0)} | {ref_by[sid]} | {ref_words[sid]:,} | "
                   f"{r.get('coverage_grade','?')}/{r.get('corroboration_grade','?')} |")
    out.append("")

    out.append("## 3. Licences and publishers (shippable)\n")
    out.append("| Publisher | Articles | Share |")
    out.append("|---|---:|---:|")
    pub = Counter(m["publisher"] for m in articles)
    for p, n in pub.most_common():
        out.append(f"| {p} | {n} | {n/len(articles):.1%} |")
    out.append("")

    out.append("## 4. Reference sources\n")
    out.append("| Host | Documents | Words |")
    out.append("|---|---:|---:|")
    for h, n in Counter(r["host"] for r in ref).most_common():
        w = sum(r["words"] for r in ref if r["host"] == h)
        out.append(f"| {h} | {n} | {w:,} |")
    out.append("")

    out.append("## 5. Parts with no explanation\n")
    for s in tax["systems"]:
        r = reviews.get(s["id"], {})
        thin = r.get("components_thin", [])
        if thin:
            out.append(f"- **{s['name']}**: {', '.join(thin)}")
    out.append("")

    out.append("## 6. Integrity\n")
    out.append(f"- Shippable integrity violations: {len(review['integrity_violations'])}")
    out.append(f"- Thin-source warnings: {len(review.get('warnings', []))}")
    out.append(f"- Duplicate chunks: {review['totals']['duplicate_chunks']}")
    out.append(f"- Global grade: {review['global_grade']} "
               f"(coverage {review['global_coverage_grade']} {review['global_coverage_score']}, "
               f"corroboration {review['global_corroboration_grade']} {review['global_corroboration_score']})")
    out.append(f"- Single-source dependency: {review['single_source_dependency']}")

    path = os.path.join(REPORTS, "CORPUS_BREAKDOWN.md")
    open(path, "w", encoding="utf-8").write("\n".join(out))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
