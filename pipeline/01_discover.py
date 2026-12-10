#!/usr/bin/env python3
"""Step 1 — Discover candidate documents for every system and component.

Agent role: research agent. Output is a candidate list only; nothing is trusted
until step 2 fetches it and step 5 re-verifies the licence and coverage.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, commons, load_taxonomy, read_jsonl, wiki, write_jsonl  # noqa: E402

OUT = os.path.join(KB, "candidates.jsonl")
DISAMBIG = ("disambiguation",)


def search_wikipedia(query, limit=5):
    data = wiki({
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": limit,
        "srnamespace": 0,
        "srprop": "snippet|wordcount",
    })
    return data.get("query", {}).get("search", [])


def search_commons(query, limit=8):
    data = commons({
        "action": "query",
        "list": "search",
        "srsearch": f"{query} diagram",
        "srnamespace": 6,
        "srlimit": limit,
        "srprop": "",
    })
    return data.get("query", {}).get("search", [])


def main():
    tax = load_taxonomy()
    existing = {c["title"] for c in read_jsonl(OUT)}
    rows = read_jsonl(OUT)
    by_title = {r["title"]: r for r in rows}

    for system in tax["systems"]:
        sid = system["id"]
        queries = list(system["queries"])
        for comp in system.get("components", []):
            queries.append(comp["name"])
        seen_here = set()
        for q in queries:
            try:
                hits = search_wikipedia(q, limit=5)
            except Exception as e:  # noqa: BLE001
                print(f"  ! search failed {q!r}: {e}")
                continue
            for rank, h in enumerate(hits):
                title = h["title"]
                if any(d in title.lower() for d in DISAMBIG):
                    continue
                if h.get("wordcount", 0) < 400:
                    continue  # stub: not enough text to teach from
                row = by_title.get(title)
                if row is None:
                    row = {
                        "title": title,
                        "pageid": h.get("pageid"),
                        "source": "wikipedia",
                        "systems": [],
                        "queries": [],
                        "best_rank": rank,
                        "wordcount": h.get("wordcount", 0),
                        "url": "https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
                    }
                    by_title[title] = row
                    rows.append(row)
                if sid not in row["systems"]:
                    row["systems"].append(sid)
                if q not in row["queries"]:
                    row["queries"].append(q)
                row["best_rank"] = min(row["best_rank"], rank)
                seen_here.add(title)
        print(f"{sid:16s} {len(seen_here):3d} candidate articles")

    # Diagram candidates: one Commons search per system, kept as separate records.
    diagrams = []
    for system in tax["systems"]:
        q = system["name"] + " " + (system.get("components") or [{}])[0].get("name", "")
        try:
            hits = search_commons(q.strip(), limit=8)
        except Exception as e:  # noqa: BLE001
            print(f"  ! commons search failed {q!r}: {e}")
            continue
        for h in hits:
            diagrams.append({
                "title": h["title"],
                "source": "commons",
                "systems": [system["id"]],
                "query": q.strip(),
                "url": "https://commons.wikimedia.org/wiki/" + h["title"].replace(" ", "_"),
            })
        print(f"{system['id']:16s} {len(hits):3d} diagram candidates")

    write_jsonl(OUT, rows)
    write_jsonl(os.path.join(KB, "diagram_candidates.jsonl"), diagrams)
    print(f"\nTOTAL articles={len(rows)} diagrams={len(diagrams)} -> {OUT}")


if __name__ == "__main__":
    main()
