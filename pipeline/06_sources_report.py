#!/usr/bin/env python3
"""Step 6 — Publish the source register for human review.

One table per system: what was fetched, from whom, under what licence, how many
words, how many chunks landed in that system. Diagrams and exclusions are listed
separately so nothing is hidden.
"""
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, load_taxonomy, read_jsonl  # noqa: E402

SHARED_MARK = "†"


def main():
    tax = load_taxonomy()
    manifest = read_jsonl(os.path.join(KB, "manifest.jsonl"))
    chunks = read_jsonl(os.path.join(KB, "chunks/chunks.jsonl"))
    with open(os.path.join(KB, "scope.json"), encoding="utf-8") as f:
        scope = json.load(f)
    excluded = {d["title"]: d["why"] for d in scope.get("wrong_subject", [])}
    for t in scope.get("out_of_scope_powertrain", []):
        excluded.setdefault(t, "outside the v1 petrol/FWD powertrain")

    articles = [m for m in manifest if m["type"] == "article"]
    diagrams = [m for m in manifest if m["type"] == "diagram"]
    shared = {m["doc_id"] for m in articles if len(m.get("systems", [])) > 2}

    by_system = defaultdict(list)
    for m in articles:
        for sid in m.get("systems", []):
            by_system[sid].append(m)

    doc_chunks = Counter((c["doc_id"], c["system"]) for c in chunks)
    unique_words = sum(m["wordcount"] for m in articles)

    out = []
    w = out.append
    w("# Source register — car-explain knowledge base\n")
    w(f"Vehicle scope: {tax['vehicle']['name']}\n")
    w(f"- Documents on disk: **{len(manifest)}** ({len(articles)} articles, {len(diagrams)} diagrams)")
    w(f"- Words in unique articles: **{unique_words:,}**")
    w(f"- Chunks in the index: **{len(chunks):,}**")
    w(f"- Licences: **{len({m['license'] for m in articles})} classes, all open**")
    w(f"- Rows marked {SHARED_MARK} are one document tagged to several systems "
      f"(the Army manual); their words are counted once, not once per system.\n")
    w("Word totals per system below therefore do not sum to the unique total.\n")

    w("## 1. Articles by system\n")
    for system in tax["systems"]:
        sid = system["id"]
        docs = sorted(by_system[sid], key=lambda m: -m["wordcount"])
        w(f"### {system['name']} (`{sid}`) — {len(docs)} documents, "
          f"{sum(doc_chunks[(d['doc_id'], sid)] for d in docs)} chunks\n")
        w("| Title | Publisher | Licence | Words | Chunks here | URL |")
        w("|---|---|---|---:|---:|---|")
        for d in docs:
            mark = SHARED_MARK if d["doc_id"] in shared else ""
            title = d["title"].replace("|", "/")
            w(f"| {title}{mark} | {d['publisher']} | {d['license']} | "
              f"{d['wordcount']:,} | {doc_chunks[(d['doc_id'], sid)]} | {d['url']} |")
        w("")

    w("## 2. Diagrams\n")
    w("| File | Title | System | Licence | Attribution | Source page |")
    w("|---|---|---|---|---|---|")
    for d in sorted(diagrams, key=lambda x: x.get("systems", [""])[0]):
        w(f"| `{os.path.basename(d['path'])}` | {d['title'].replace('|','/')[:60]} | "
          f"{','.join(d.get('systems', []))} | {d['license']} | "
          f"{(d.get('attribution') or 'unknown')[:40].replace('|','/')} | {d['url']} |")
    w("")

    w("## 3. Excluded from the corpus\n")
    w("These documents are on disk but are not chunked. Deleting a row from "
      "`kb/scope.json` puts one back.\n")
    w("| Title | Reason |")
    w("|---|---|")
    for t, why in sorted(excluded.items()):
        w(f"| {t} | {why} |")
    w("")

    w("## 4. Publisher concentration\n")
    pub = Counter(m["publisher"] for m in articles)
    total = sum(pub.values())
    w("| Publisher | Articles | Share |")
    w("|---|---:|---:|")
    for p, n in pub.most_common():
        w(f"| {p} | {n} | {n/total:.1%} |")
    w("")

    path = os.path.join(REPORTS, "SOURCES.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"wrote {path} ({len(out)} lines, {len(articles)} articles)")


if __name__ == "__main__":
    main()
