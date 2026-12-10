#!/usr/bin/env python3
"""Step 10d — Drivetrain reference top-up from explicit URLs.

Drivetrain was the one system with almost no reference material (4 documents).
Breadth-first crawling did not reach it, because both sites file axle and CV
content under "transmission". These URLs were found by target search and are
fetched one by one so every failure is visible.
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

REF = os.path.join(KB, "reference")
RAW = os.path.join(REF, "raw")
MANIFEST = os.path.join(REF, "manifest.jsonl")

URLS = [
    ("https://www.aa1car.com/library/cvjoint1.htm", "CV joints: construction and failure"),
    ("https://www.aa1car.com/fwd.htm", "Front-wheel drive systems"),
    ("https://www.aa1car.com/transmission.htm", "Transmission and drivetrain repair index"),
    ("https://ricksfreeautorepairadvice.com/what-is-a-cv-joint-and-how-does-it-work/", "What a CV joint is and how it works"),
    ("https://www.theautopian.com/suspension-engineer-describes-how-your-cars-engine-sends-power-to-wheels-that-move-up-and-down-and-steer/", "How power reaches wheels that move and steer"),
    ("https://driveline.com.au/how-does-a-universal-joint-work/", "How a universal joint works"),
    ("https://www.counterman.com/an-in-depth-look-at-cv-axles/", "CV axles in depth"),
    ("https://www.counterman.com/constant-velocity-joints-smooth-operators/", "Constant-velocity joints"),
    ("https://classx.org/differential-explained-how-differential-works-open-limited-slip/", "Differential explained: open and limited slip"),
    ("https://www.drivingfast.net/differentials-explained/", "Differentials explained"),
    ("https://www.matfoundrygroup.com/blog/how-does-a-differential-work", "How a differential works"),
    ("https://www.hrparts.com/blog/post/what-is-differential-diagram-how-works", "Differential diagram and function"),
    ("https://www.autozone.com/diy/drivetrain/what-is-a-transfer-case", "What a transfer case is"),
    ("https://4x4andoverlanding.com/resources/4wd-drivetrain-systems/how-does-a-transfer-case-work", "Transfer case: 4-high and 4-low"),
    ("https://www.tomorrowstechnician.com/how-do-different-transfer-cases-work", "How different transfer cases work"),
    ("https://www.evo.co.uk/car-technology/207593/differentials-explained-how-does-a-cars-diff-work", "Differentials explained (evo)"),
    ("https://mechanicary.com/how-does-a-cv-axle-work/", "How a CV axle works"),
    ("https://motorphilia.com/cv-axles-how-they-work-and-how-to-spot-a-bad-one/", "CV axles: function and failure"),
]


def main():
    os.makedirs(RAW, exist_ok=True)
    done = {json.loads(l)["url"] for l in open(MANIFEST, encoding="utf-8") if l.strip()}
    added, failed, thin = 0, [], 0
    for i, (url, label) in enumerate(URLS, 1):
        if url in done:
            print(f"[{i}/{len(URLS)}] = already held: {label[:50]}")
            continue
        try:
            html = http_get(url, min_gap=1.5, timeout=40)
        except Exception as e:  # noqa: BLE001
            failed.append((url, str(e)))
            print(f"[{i}/{len(URLS)}] ! {label[:50]} — {e}")
            continue
        text = strip_html(html)
        words = len(text.split())
        if words < 250:
            thin += 1
            print(f"[{i}/{len(URLS)}] - thin ({words}w): {label[:50]}")
            continue
        host = urllib.parse.urlparse(url).netloc
        name = slug(label, 60)
        p = os.path.join(RAW, host, name + ".txt")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        row = {
            "doc_id": f"ref-drivetrain-{name}"[:80],
            "url": url,
            "host": host,
            "system": "drivetrain",
            "title": label,
            "path": os.path.relpath(p, KB),
            "words": words,
            "rights": "reference-only",
            "purpose": "Drivetrain top-up: axle, CV joint, driveshaft, differential, transfer case.",
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
        with open(MANIFEST, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        done.add(url)
        added += 1
        print(f"[{i}/{len(URLS)}] + {words:5d}w  {host:34s} {label[:44]}")

    rows = [json.loads(l) for l in open(MANIFEST, encoding="utf-8") if l.strip()]
    drill = [r for r in rows if r.get("system") == "drivetrain"]
    print(f"\nadded {added}, thin {thin}, failed {len(failed)}")
    for u, e in failed:
        print(f"  FAILED {u} — {e}")
    print(f"drivetrain reference docs: {len(drill)}, {sum(r['words'] for r in drill):,} words")
    print(f"reference lake total: {len(rows)} docs, {sum(r['words'] for r in rows):,} words")


if __name__ == "__main__":
    main()
