#!/usr/bin/env python3
"""Put our authored panels and system overviews into the chunk index.

They were written from cited sources and live in kb/authored/, but the index only ever
contained scraped text, so a question like "what does the engine do" could not be answered
by the overview we wrote for exactly that question. Idempotent: earlier authored rows are
dropped before the fresh set is appended.
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = os.path.join(ROOT, "kb", "chunks", "chunks.jsonl")
PANELS = os.path.join(ROOT, "kb", "authored", "panels.json")
OVERV = os.path.join(ROOT, "kb", "authored", "system_overviews.json")


def rows():
    panels = json.load(open(PANELS, encoding="utf-8"))
    ovs = json.load(open(OVERV, encoding="utf-8"))
    tax = json.load(open(os.path.join(ROOT, "pipeline", "taxonomy.json"), encoding="utf-8"))
    comp_sys = {}
    for s in tax["systems"]:
        for c in s["components"]:
            comp_sys[c["id"]] = (s["id"], s.get("group", ""))

    for o in ovs:
        src = (o.get("sources") or [{}])[0]
        text = o["text"].strip()
        yield {
            "chunk_id": "authored-system-%s" % o["system"],
            "doc_id": "authored-system-%s" % o["system"],
            "title": "%s, explained" % o["system"].replace("-", " ").title(),
            "url": src.get("url", ""),
            "publisher": "Authored summary",
            "license": "original",
            "attribution": "Written for this project from the cited sources",
            "system": o["system"],
            "all_systems": [o["system"]],
            "components": [],
            "component_sources": {},
            "group": next((s.get("group", "") for s in tax["systems"] if s["id"] == o["system"]), ""),
            "heading": "(overview)",
            "text": text,
            "chars": len(text),
            "sha_section": "authored-system-%s" % o["system"],
            "tier": "authored",
        }

    for p in panels:
        cid = p["component_id"]
        sysid, group = comp_sys.get(cid, ("", ""))
        src = (p.get("sources") or [{}])[0]
        text = p["text"].strip()
        yield {
            "chunk_id": "authored-part-%s" % cid,
            "doc_id": "authored-part-%s" % cid,
            "title": p.get("name") or cid.replace("-", " ").title(),
            "url": src.get("url", ""),
            "publisher": "Authored summary",
            "license": "original",
            "attribution": "Written for this project from the cited sources",
            "system": sysid,
            "all_systems": [sysid],
            "components": [cid],
            "component_sources": {cid: [src.get("url", "")]},
            "group": group,
            "heading": "(overview)",
            "text": text,
            "chars": len(text),
            "sha_section": "authored-part-%s" % cid,
            "tier": "authored",
        }


def main():
    keep = []
    for line in open(CH, encoding="utf-8"):
        d = json.loads(line)
        if d.get("tier") != "authored":
            keep.append(line if line.endswith("\n") else line + "\n")
    new = list(rows())
    with open(CH, "w", encoding="utf-8") as f:
        f.writelines(keep)
        for r in new:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("indexed %d authored chunks; total rows now %d" % (len(new), len(keep) + len(new)))


if __name__ == "__main__":
    main()
