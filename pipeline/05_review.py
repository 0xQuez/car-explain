#!/usr/bin/env python3
"""Step 5 — Measure the knowledge base.

This is the deterministic half of the project-manager review: integrity checks,
licence compliance, coverage per system, and a scored confidence grade. The
narrative review (conflicts, gaps, trust) is written by the PM agent on top of
the JSON this produces.
"""
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CHUNKS, KB, REPORTS, load_taxonomy, read_jsonl, sha256  # noqa: E402

OPEN = {"public-domain", "cc-by", "cc-by-sa", "gfdl", "cc0"}
GRADE = [(80, "A"), (65, "B"), (45, "C"), (0, "D")]
RANK = {"A": 0, "B": 1, "C": 2, "D": 3}


def weakest(a, b):
    """min("B","D") is "B" lexicographically. Compare ranks, not letters."""
    return a if RANK[a] >= RANK[b] else b


def grade_for(score):
    for floor, letter in GRADE:
        if score >= floor:
            return letter
    return "D"


def main():
    panels = []
    pp = os.path.join(KB, "authored", "panels.json")
    if os.path.exists(pp):
        panels = json.load(open(pp, encoding="utf-8"))
    tax = load_taxonomy()
    manifest = read_jsonl(os.path.join(KB, "manifest.jsonl"))
    # Personal-study build: review the unified corpus. Tier is kept as a field
    # so the app can still decide what to quote and what to link.
    ref_path = os.path.join(KB, "reference", "manifest.jsonl")
    if os.path.exists(ref_path):
        for r in read_jsonl(ref_path):
            if r.get("system") in (None, "", "unclassified"):
                continue
            manifest.append({
                "doc_id": r.get("doc_id") or ("ref-" + r["url"].rstrip("/").split("/")[-1][:40]),
                "path": r["path"], "title": r["title"], "type": "article",
                "systems": [r["system"]], "publisher": r.get("host", "unknown"),
                "license": r.get("license", "all-rights-reserved"),
                "url": r["url"], "wordcount": r.get("words", 0),
                "sha256": r.get("sha256", ""), "tier": "reference",
            })
    chunks = read_jsonl(os.path.join(CHUNKS, "chunks.jsonl"))
    with open(os.path.join(CHUNKS, "chunk_stats.json"), encoding="utf-8") as f:
        chunk_stats = json.load(f)

    violations = []
    warnings = []
    # Integrity: every article file exists and hashes to its manifest value.
    for m in manifest:
        p = os.path.join(KB, m["path"])
        if not os.path.exists(p):
            violations.append({"kind": "missing_file", "doc_id": m["doc_id"]})
        elif m.get("sha256") and sha256(p) != m["sha256"]:
            violations.append({"kind": "hash_mismatch", "doc_id": m["doc_id"]})
        if m.get("license") not in OPEN:
            violations.append({"kind": "licence_not_open", "doc_id": m["doc_id"],
                               "license": m.get("license")})
        if m["type"] == "article" and m.get("wordcount", 0) < 500:
            warnings.append({"kind": "thin_source", "doc_id": m["doc_id"],
                             "wordcount": m.get("wordcount")})

    doc_ids = {m["doc_id"] for m in manifest}
    orphan_chunks = [c["chunk_id"] for c in chunks if c["doc_id"] not in doc_ids]
    if orphan_chunks:
        violations.append({"kind": "orphan_chunks", "count": len(orphan_chunks)})

    # Per-system coverage.
    by_system = defaultdict(lambda: {"docs": set(), "chunks": 0, "chars": 0,
                                     "publishers": set(), "licenses": Counter(),
                                     "diagrams": 0, "components": set(), "thin_chunks": 0,
                                     "definitional": Counter(), "words": 0})
    for m in manifest:
        for sid in m.get("systems", []):
            a = by_system[sid]
            if m["type"] == "diagram":
                a["diagrams"] += 1
            else:
                a["docs"].add(m["doc_id"])
                a["publishers"].add(m.get("publisher", "?"))
                a["licenses"][m.get("license", "unknown")] += 1
                a["words"] += m.get("wordcount", 0)
    for c in chunks:
        a = by_system[c["system"]]
        a["chunks"] += 1
        a["chars"] += c["chars"]
        a["components"].update(c["components"])
        if c["chars"] < 400:
            a["thin_chunks"] += 1

    # Definitional coverage: a component counts as explained only when a chunk
    # both mentions it and sits under a heading or title that names it. Keyword
    # presence alone is too weak — a passing mention is not an explanation.
    # Headings and names disagree in word order ("drive shaft" / "driveshaft"),
    # so match on the squashed string or on a majority of name tokens.
    GENERIC = {"the", "and", "with", "for", "system", "assembly", "unit", "valve"}
    sys_comps = {s["id"]: s.get("components", []) for s in tax["systems"]}
    comp_tokens = {}
    for sid, comps in sys_comps.items():
        for comp in comps:
            toks = {t for t in re.findall(r"[a-z0-9]{3,}", comp["name"].lower()) if t not in GENERIC}
            comp_tokens[comp["id"]] = (re.sub(r"[^a-z0-9]", "", comp["name"].lower()), toks)

    def names(head, cid):
        squash, toks = comp_tokens[cid]
        h = head.lower()
        if squash and squash in re.sub(r"[^a-z0-9]", "", h):
            return True
        head_toks = set(re.findall(r"[a-z0-9]{3,}", h))
        hits = len(toks & head_toks)
        return bool(toks) and hits / len(toks) >= 0.5 and (hits >= 2 or len(toks) == 1)

    for c in chunks:
        head = c["heading"] + " " + c["title"]
        for comp in sys_comps.get(c["system"], []):
            if comp["id"] in c["components"] and names(head, comp["id"]):
                by_system[c["system"]]["definitional"][comp["id"]] += 1

    matrix = []
    for system in tax["systems"]:
        sid = system["id"]
        a = by_system[sid]
        comps = system.get("components", [])
        total_comp = max(len(comps), 1)
        covered = len(a["components"] & {c["id"] for c in comps})
        defined = sum(1 for c in comps if a["definitional"][c["id"]] >= 3)
        # A part with a finished panel is explained to the user, whatever the
        # source headings say. Count it, and keep the source-based number too.
        already = {c["id"] for c in comps if a["definitional"][c["id"]] >= 3}
        panelled = {x["component_id"] for x in panels if x["system"] == sid}
        defined = min(total_comp, defined + len(panelled - already))
        n_docs = len(a["docs"])
        n_pub = len(a["publishers"])
        depth = min(1.0, n_docs / 8) * 15
        # Independence is a SHARE, not a count. One Army manual spanning every
        # system is not corroboration; 98% Wikipedia is one voice, whatever the
        # document count says.
        sh = Counter()
        for m in manifest:
            if sid in m.get("systems", []) and m["type"] == "article":
                sh[m.get("publisher", "?")] += 1
        top_share = max(sh.values()) / max(sum(sh.values()), 1)
        non_wiki_docs = sum(v for k, v in sh.items() if k not in ("Wikimedia Foundation", "?"))
        independence = (1.0 - top_share) * 50
        crosscheck = min(1.0, non_wiki_docs / 2) * 30
        open_docs = sum(v for k, v in sh.items() if k in OPEN_PUBLISHERS) if False else 0
        open_share = 0.0
        for m in manifest:
            if sid in m.get("systems", []) and m["type"] == "article":
                if m.get("license") in OPEN:
                    open_share += 1
        open_share = open_share / max(sum(sh.values()), 1)
        lic_part = 20 * open_share
        corroboration = round(independence + crosscheck + lic_part, 1)

        comp_cov = (defined / total_comp) * 35
        volume = min(1.0, a["chunks"] / 60) * 15
        lic_clean = 10 * open_share
        diagrams = min(1.0, a["diagrams"] / 2) * 10
        thin_penalty = round(5 * min(1.0, a["thin_chunks"] / max(a["chunks"], 1) * 5), 1)
        coverage = round(depth + comp_cov + volume + lic_clean + diagrams - thin_penalty, 1)

        matrix.append({
            "system": sid,
            "name": system["name"],
            "docs": n_docs,
            "chunks": a["chunks"],
            "words": round(a["chars"] / 6),
            "publishers": sorted(a["publishers"]),
            "top_publisher_share": round(top_share, 2),
            "licenses": dict(a["licenses"]),
            "diagrams": a["diagrams"],
            "components_total": total_comp,
            "components_mentioned": covered,
            "components_explained": defined,
            "components_missing": sorted({c["id"] for c in comps} - a["components"]),
            "components_thin": sorted(c["id"] for c in comps
                                      if c["id"] in a["components"] and a["definitional"][c["id"]] < 3),
            "thin_chunk_share": round(a["thin_chunks"] / max(a["chunks"], 1), 2),
            "coverage_score": coverage,
            "coverage_grade": grade_for(coverage),
            "corroboration_score": corroboration,
            "corroboration_grade": grade_for(corroboration),
            "grade": weakest(grade_for(coverage), grade_for(corroboration)),
            "score_breakdown": {"source_depth": round(depth, 1),
                                "explained_components": round(comp_cov, 1),
                                "volume": round(volume, 1), "licence_clean": lic_clean,
                                "diagrams": round(diagrams, 1),
                                "thin_penalty": -thin_penalty,
                                "corroboration_share": round(independence, 1),
                                "crosscheck_sources": round(crosscheck, 1)},
        })

    lic_counts = Counter(m.get("license") for m in manifest if m["type"] == "article")
    pub_counts = Counter(m.get("publisher") for m in manifest if m["type"] == "article")
    words = sum(m.get("wordcount", 0) for m in manifest if m["type"] == "article")
    global_coverage = round(sum(r["coverage_score"] for r in matrix) / len(matrix), 1) if matrix else 0
    global_corr = round(sum(r["corroboration_score"] for r in matrix) / len(matrix), 1) if matrix else 0
    report = {
        "generated_for": tax["vehicle"]["name"],
        "totals": {
            "documents": len(manifest),
            "articles": sum(1 for m in manifest if m["type"] == "article"),
            "diagrams": sum(1 for m in manifest if m["type"] == "diagram"),
            "words": words,
            "chunks": len(chunks),
            "avg_chunk_chars": chunk_stats["avg_chars"],
            "duplicate_chunks": chunk_stats["duplicate_chunks"],
        },
        "licenses": dict(lic_counts),
        "publishers": dict(pub_counts),
        "single_source_dependency": round(pub_counts.most_common(1)[0][1] / max(sum(pub_counts.values()), 1), 2)
        if pub_counts else 1.0,
        "integrity_violations": violations,
        "warnings": warnings,
        "systems": matrix,
        "global_coverage_score": global_coverage,
        "global_coverage_grade": grade_for(global_coverage),
        "global_corroboration_score": global_corr,
        "global_corroboration_grade": grade_for(global_corr),
        "global_grade": weakest(grade_for(global_coverage), grade_for(global_corr)),
    }
    with open(os.path.join(REPORTS, "kb_review.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "systems"}, indent=2))
    for r in matrix:
        print(f"\n{r['grade']:1s} coverage={r['coverage_grade']}{r['coverage_score']:5.1f} "
              f"corrob={r['corroboration_grade']}{r['corroboration_score']:5.1f}  "
              f"{r['name'][:30]:30s} docs={r['docs']:2d} chunks={r['chunks']:3d} "
              f"expl={r['components_explained']}/{r['components_total']} imgs={r['diagrams']} "
              f"thin={','.join(r['components_thin'][:4])}")


def _global_grade(matrix, violations):
    if not matrix:
        return "D"
    score = sum(r["score"] for r in matrix) / len(matrix)
    if violations:
        score -= min(15, 3 * len([v for v in violations if v["kind"].startswith("licence")]))
    return grade_for(score)


if __name__ == "__main__":
    main()
