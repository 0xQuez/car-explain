#!/usr/bin/env python3
"""Step 2 — Harvest the data lake.

Fetches full article text, diagram files, and curated government pages.
Writes immutable raw artefacts plus a manifest row per document (licence,
publisher, hash, fetch time). Re-runs are resumable and idempotent.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (ASSETS, KB, RAW, commons, http_get, load_taxonomy,  # noqa: E402
                    normalize_license, read_jsonl, sha256, slug, strip_html, wiki, write_jsonl)

MANIFEST = os.path.join(KB, "manifest.jsonl")
WIKI_DIR = os.path.join(RAW, "wikipedia")
GOV_DIR = os.path.join(RAW, "government")


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch_extract(title):
    data = wiki({
        "action": "query",
        "prop": "extracts|info",
        "explaintext": 1,
        "redirects": 1,
        "inprop": "url",
        "titles": title,
    })
    pages = data.get("query", {}).get("pages", [])
    if not pages:
        return None
    p = pages[0]
    if p.get("missing") or "extract" not in p:
        return None
    return p


def harvest_wikipedia(candidates, done):
    os.makedirs(WIKI_DIR, exist_ok=True)
    for i, c in enumerate(candidates, 1):
        key = f"wiki:{c['pageid'] or c['title']}"
        if key in done:
            continue
        try:
            p = fetch_extract(c["title"])
        except Exception as e:  # noqa: BLE001
            print(f"[{i}] ! {c['title']}: {e}")
            continue
        if not p or len(p.get("extract", "")) < 500:
            print(f"[{i}] - skip empty/short: {c['title']}")
            continue
        text = p["extract"]
        path = os.path.join(WIKI_DIR, f"{p.get('pageid', slug(c['title']))}-{slug(c['title'])}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        row = {
            "doc_id": f"wiki-{p.get('pageid', slug(c['title']))}",
            "key": key,
            "type": "article",
            "source": "wikipedia",
            "title": p.get("title", c["title"]),
            "url": p.get("fullurl", c["url"]),
            "path": os.path.relpath(path, KB),
            "systems": c["systems"],
            "queries": c.get("queries", []),
            "wordcount": len(text.split()),
            "chars": len(text),
            "license": "cc-by-sa",
            "license_detail": "CC BY-SA 4.0 (Wikipedia text)",
            "attribution": f"Wikipedia contributors, \"{p.get('title')}\", CC BY-SA 4.0",
            "publisher": "Wikimedia Foundation",
            "fetched_at": utcnow(),
            "sha256": sha256(path),
        }
        append(row)
        done.add(key)
        print(f"[{i}/{len(candidates)}] + {row['doc_id']} {row['wordcount']:6d} words  {row['title']}")


def append(row):
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def harvest_commons(limit_per_system=3, done=None, tax=None):
    done = done or set()
    with open(os.path.join(KB, "diagram_candidates.jsonl"), encoding="utf-8") as f:
        cands = [json.loads(line) for line in f if line.strip()]
    # A diagram must name a part we teach. Commons search on "system name" alone
    # returns book scans and bicycle plates. Match on distinctive tokens so word
    # order and typos like "disc brake" vs "brake disc" still pass.
    STOP = {"and", "the", "with", "from", "system", "systems", "assembly", "unit",
            "parts", "part", "type", "types", "car", "cars", "vehicle", "motor"}
    terms = set()
    for system in (tax or {}).get("systems", []):
        names = [system["name"]] + system.get("queries", [])
        for comp in system.get("components", []):
            names.append(comp["name"])
            names.extend(comp.get("aliases", []))
        for n in names:
            for tok in re.findall(r"[a-z]{5,}", n.lower()):
                if tok not in STOP:
                    terms.add(tok)
    BAD_EXT = (".djvu", ".pdf", ".tif", ".tiff", ".gif", ".webm", ".ogv", ".mp4")
    BAD_WORD = ("photo", "logo", "icon", "flag", "map", "cover", "portrait", "book",
                "idyll", "catalog", "manual", "scan", "plate", "stamp", "poster",
                "bicycle", "motorcycle", "aircraft", "truck", "18-wheeler", "game of life")
    by_system = {}
    picked = 0
    for c in cands:
        sid = c["systems"][0]
        if len(by_system.get(sid, [])) >= limit_per_system:
            continue
        name = c["title"].lower()
        if name.endswith(BAD_EXT):
            continue
        if any(bad in name for bad in BAD_WORD):
            continue
        if not set(re.findall(r"[a-z]{5,}", name)) & terms:
            print(f"  - off-topic image: {c['title'][:70]}")
            continue
        try:
            data = commons({
                "action": "query",
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 1200,
                "titles": c["title"],
            })
        except Exception as e:  # noqa: BLE001
            print(f"  ! info failed {c['title']}: {e}")
            continue
        pages = data.get("query", {}).get("pages", [])
        if not pages or "imageinfo" not in pages[0]:
            continue
        info = pages[0]["imageinfo"][0]
        meta = info.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "")
        lic_class = normalize_license(lic)
        if lic_class in ("all-rights-reserved", "fair-use", "unknown"):
            print(f"  - reject licence {lic!r}: {c['title']}")
            continue
        url = info.get("thumburl") or info.get("url")
        ext = os.path.splitext(url.split("?")[0])[1].lower() or ".jpg"
        filename = slug(c["title"].replace("File:", "").rsplit(".", 1)[0], 60) + ext
        path = os.path.join(ASSETS, filename)
        try:
            if not os.path.exists(path):
                blob = http_get(url, raw=True, min_gap=0.5)
                if len(blob) < 8000:
                    continue
                with open(path, "wb") as f:
                    f.write(blob)
        except Exception as e:  # noqa: BLE001
            print(f"  ! download failed {c['title']}: {e}")
            continue
        row = {
            "doc_id": f"img-{slug(c['title'].replace('File:', ''), 50)}",
            "key": "commons:" + c["title"],
            "type": "diagram",
            "source": "wikimedia-commons",
            "title": c["title"].replace("File:", ""),
            "url": c["url"],
            "path": os.path.relpath(path, KB),
            "systems": c["systems"],
            "license": lic_class,
            "license_detail": lic,
            "attribution": re.sub("<[^>]+>", "", meta.get("Artist", {}).get("value", "Unknown"))[:200],
            "publisher": "Wikimedia Commons",
            "bytes": os.path.getsize(path),
            "fetched_at": utcnow(),
            "sha256": sha256(path),
        }
        if row["key"] in done:
            continue
        append(row)
        done.add(row["key"])
        by_system.setdefault(sid, []).append(row)
        picked += 1
        print(f"  + img {sid:16s} {lic_class:12s} {row['title'][:60]}")
    return picked


def harvest_gov(done):
    with open(os.path.join(ROOT_SOURCES), encoding="utf-8") as f:
        cur = json.load(f)
    os.makedirs(GOV_DIR, exist_ok=True)
    for s in cur["sources"]:
        key = "gov:" + s["id"]
        if key in done:
            continue
        try:
            html = http_get(s["url"], min_gap=0.5)
            text = strip_html(html)
        except Exception as e:  # noqa: BLE001
            print(f"  ! gov fetch failed {s['id']}: {e}")
            continue
        if len(text) < 800:
            print(f"  - gov too short {s['id']}")
            continue
        path = os.path.join(GOV_DIR, s["id"] + ".txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        row = {
            "doc_id": "gov-" + s["id"],
            "key": key,
            "type": "article",
            "source": s["publisher"],
            "title": s["title"],
            "url": s["url"],
            "path": os.path.relpath(path, KB),
            "systems": [s["system"]],
            "queries": [],
            "wordcount": len(text.split()),
            "chars": len(text),
            "license": s["license"],
            "license_detail": s["license_basis"],
            "attribution": f"{s['publisher']} (public domain)",
            "publisher": s["publisher"],
            "fetched_at": utcnow(),
            "sha256": sha256(path),
        }
        append(row)
        done.add(key)
        print(f"  + gov {s['id']:20s} {row['wordcount']:5d} words")


ROOT_SOURCES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "pipeline", "curated_sources.json")


def main():
    rows = read_jsonl(MANIFEST)
    done = {r["key"] for r in rows} if rows else set()
    if os.path.exists(os.path.join(KB, "_tmp_manifest.jsonl")):
        os.remove(os.path.join(KB, "_tmp_manifest.jsonl"))

    print("== Wikipedia articles ==")
    harvest_wikipedia(read_jsonl(os.path.join(KB, "candidates_filtered.jsonl")), done)

    print("\n== Government / institutional pages ==")
    harvest_gov(done)

    print("\n== Wikimedia Commons diagrams ==")
    n = harvest_commons(3, done, load_taxonomy())
    print(f"  {n} new diagrams")

    rows = read_jsonl(MANIFEST)
    words = sum(r.get("wordcount", 0) for r in rows if r["type"] == "article")
    mb = sum(r.get("bytes", 0) for r in rows if r["type"] == "diagram") / 1e6
    print(f"\nLAKE: {len(rows)} documents, {words:,} words, {mb:.1f} MB of diagrams")


if __name__ == "__main__":
    main()
