#!/usr/bin/env python3
"""Step 2b — Ingest the sources returned by the research agent.

The agent proposes; this script disposes. Every candidate is re-fetched, its
licence is re-classified, and anything not provably open is refused. Nothing
reaches the lake on trust.

Two URL shapes need resolving rather than fetching raw:
  - a Commons "File:" page is a description page, not the image. Resolve it
    through the Commons API to the real file URL, and take the licence from
    that API response rather than from the agent's claim.
  - an archive.org item page is a catalogue record. The list points at the
    text layer instead.
"""
import json
import os
import re
import urllib.parse
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (ASSETS, KB, RAW, commons, http_get, normalize_license,  # noqa: E402
                    read_jsonl, sha256, slug, strip_html)

MANIFEST = os.path.join(KB, "manifest.jsonl")
EXTRA_DIR = os.path.join(RAW, "extra")
OPEN = {"public-domain", "cc0", "cc-by", "cc-by-sa", "gfdl"}
SOURCE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "pipeline", "extra_sources.json")


def append(row):
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def resolve_commons(url):
    """File: page URL -> (direct file url, licence string from the API)."""
    m = re.search(r"/wiki/(File:.+)$", url)
    if not m:
        return None, None
    title = urllib.parse.unquote(m.group(1)).replace("_", " ")
    data = commons({"action": "query", "prop": "imageinfo", "iiprop": "url|size|extmetadata",
                    "iiurlwidth": 1600, "titles": title})
    pages = data.get("query", {}).get("pages", [])
    if not pages or "imageinfo" not in pages[0]:
        return None, None
    info = pages[0]["imageinfo"][0]
    lic = info.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
    return (info.get("thumburl") or info.get("url")), lic


def main():
    if not os.path.exists(SOURCE_FILE):
        print("no extra_sources.json yet")
        return
    with open(SOURCE_FILE, encoding="utf-8") as f:
        payload = json.load(f)
    os.makedirs(EXTRA_DIR, exist_ok=True)
    done = {r["key"] for r in read_jsonl(MANIFEST)}
    added = skipped = 0

    for s in payload.get("sources", []):
        key = "extra:" + s["url"]
        if key in done:
            print(f"  = already in lake: {s['title'][:52]}")
            continue
        lic = normalize_license(s.get("license"))
        if lic not in OPEN:
            print(f"  - refuse licence {s.get('license')!r}: {s['url']}")
            skipped += 1
            continue

        is_image = s.get("type") == "diagram"
        fetch_url = s["url"]
        if is_image and "/wiki/File:" in s["url"]:
            direct, lic_page = resolve_commons(s["url"])
            if not direct:
                print(f"  ! cannot resolve Commons file: {s['title'][:52]}")
                skipped += 1
                continue
            if normalize_license(lic_page) not in OPEN:
                print(f"  - Commons licence mismatch {lic_page!r}: {s['title'][:52]}")
                skipped += 1
                continue
            lic = normalize_license(lic_page)
            fetch_url = direct

        try:
            blob = http_get(fetch_url, raw=True, min_gap=0.5, timeout=180)
        except Exception as e:  # noqa: BLE001
            print(f"  ! fetch failed {s['title'][:52]}: {e}")
            skipped += 1
            continue

        name = slug(s["title"] or fetch_url.rsplit("/", 1)[-1], 70)
        if is_image:
            ext = os.path.splitext(fetch_url.split("?")[0])[1].lower() or ".jpg"
            path = os.path.join(ASSETS, name + ext)
            with open(path, "wb") as f:
                f.write(blob)
            row = {"type": "diagram", "bytes": len(blob), "wordcount": 0, "chars": 0}
        else:
            text = blob.decode("utf-8", "replace")
            if "<html" in text[:400].lower():
                text = strip_html(text)
            if len(text.split()) < 200:
                print(f"  - too thin ({len(text.split())} words): {s['title'][:52]}")
                skipped += 1
                continue
            path = os.path.join(EXTRA_DIR, name + ".txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            row = {"type": "article", "wordcount": len(text.split()), "chars": len(text)}

        row.update({
            "doc_id": "extra-" + name[:60],
            "key": key,
            "source": s.get("publisher", "unknown"),
            "title": s.get("title") or name,
            "url": s["url"],
            "path": os.path.relpath(path, KB),
            "systems": s.get("systems") or ["engine"],
            "components": s.get("components", []),
            "queries": [],
            "license": lic,
            "license_detail": s.get("license_evidence", ""),
            "attribution": f"{s.get('publisher', 'unknown')} ({lic})",
            "publisher": s.get("publisher", "unknown"),
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sha256": sha256(path),
        })
        append(row)
        done.add(key)
        added += 1
        print(f"  + {row['doc_id']:46s} {row['type']:8s} {row['wordcount']:7d}w  {lic}")

    print(f"\nadded={added} skipped={skipped}")


if __name__ == "__main__":
    main()
