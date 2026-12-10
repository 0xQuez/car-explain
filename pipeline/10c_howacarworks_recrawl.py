#!/usr/bin/env python3
"""Step 10c — Recrawl howacarworks from explicit URLs.

The earlier crawl lost pages two ways: it treated AMP links as duplicates and
deleted the stored rows, then the retry swallowed every fetch error so a
throttled run looked like "nothing new". This version builds an explicit URL
list, waits 2 s between requests, retries with backoff, and prints every
failure with its reason.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, http_get, slug, strip_html  # noqa: E402

HOST = "www.howacarworks.com"
REF = os.path.join(KB, "reference")
RAW = os.path.join(REF, "raw", HOST)
MANIFEST = os.path.join(REF, "manifest.jsonl")
HUBS = ["/basics", "/engine", "/transmission", "/suspension", "/brakes", "/bodywork"]
ALLOW = re.compile(r"^/(basics|engine|transmission|driveline|suspension|brakes|"
                   r"bodywork|electrical|cooling|fuel|exhaust)/[a-z0-9\-]{6,}$")
DELAY = 2.0


def fetch(url, tries=3):
    last = None
    for i in range(tries):
        try:
            return http_get(url, min_gap=DELAY, timeout=40)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise last


def main():
    os.makedirs(RAW, exist_ok=True)
    done = set()
    if os.path.exists(MANIFEST):
        done = {json.loads(l)["url"] for l in open(MANIFEST, encoding="utf-8") if l.strip()}

    # 1. Build the explicit URL list from the hubs.
    urls, hub_fail = [], []
    for hub in HUBS:
        u = f"https://{HOST}{hub}"
        try:
            html = fetch(u)
        except Exception as e:  # noqa: BLE001
            hub_fail.append((u, str(e)))
            continue
        found = {urllib.parse.urljoin(u, h[:-4] if h.endswith(".amp") else h)
                 for h in re.findall(r'href="([^"#?]+)"', html)}
        urls.extend(x for x in found if ALLOW.match(urllib.parse.urlparse(x).path))
        print(f"hub {hub:14s} -> {len(found):3d} links")
    targets = sorted({u for u in urls if u not in done})
    print(f"\nhubs failed: {len(hub_fail)}")
    for u, e in hub_fail:
        print(f"  ! {u}: {e}")
    print(f"article URLs to fetch: {len(targets)}\n")

    # 2. Fetch each, logging every failure instead of swallowing it.
    added, failed, thin = 0, [], 0
    for n, u in enumerate(targets, 1):
        # The canonical page is a JavaScript shell: it yields 0 words to a plain
        # fetch. The static `.amp` twin carries the same article text, so the
        # canonical URL is recorded and the AMP variant is read.
        try:
            html = fetch(u + ".amp")
        except Exception as e:  # noqa: BLE001
            failed.append((u, str(e)))
            print(f"[{n}/{len(targets)}] ! {urllib.parse.urlparse(u).path} — {e}")
            continue
        text = strip_html(html)
        words = len(text.split())
        if words < 300:
            thin += 1
            continue
        name = slug(urllib.parse.urlparse(u).path.strip("/").replace("/", "-"), 70)
        p = os.path.join(RAW, name + ".txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        row = {
            "doc_id": f"ref-hcw-{name}"[:80],
            "url": u,
            "host": HOST,
            "title": (m.group(1).strip() if m else name),
            "path": os.path.relpath(p, KB),
            "words": words,
            "rights": "reference-only",
            "purpose": "Plain-prose system explanation with cutaways; closest editorial match to the app.",
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
        with open(MANIFEST, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        done.add(u)
        added += 1
        print(f"[{n}/{len(targets)}] + {words:5d}w  {urllib.parse.urlparse(u).path[:64]}")

    print(f"\nadded {added}, thin {thin}, failed {len(failed)}")
    for u, e in failed:
        print(f"  FAILED {u} — {e}")
    rows = [json.loads(l) for l in open(MANIFEST, encoding="utf-8") if l.strip()]
    hcw = [r for r in rows if r["host"] == HOST]
    print(f"howacarworks now: {len(hcw)} docs, {sum(r['words'] for r in hcw):,} words")


if __name__ == "__main__":
    main()
