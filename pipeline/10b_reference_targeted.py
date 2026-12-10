#!/usr/bin/env python3
"""Step 10b — Targeted reference harvest, one quota per system.

Breadth-first crawling follows the loudest section of a site. This pass reads an
index page, buckets its links by system, and takes a fixed quota from each, so a
site's editorial bias cannot decide the corpus shape.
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

KEYWORDS = {
    "engine": ["engine", "piston", "camshaft", "crankshaft", "cylinder", "valve", "timing", "turbo"],
    "fuel-system": ["fuel", "injector", "carburetor", "intake", "air_flow", "throttle", "pump"],
    "ignition": ["ignition", "spark", "coil", "distributor", "ecu", "misfire"],
    "cooling": ["cool", "radiator", "thermostat", "antifreeze", "water_pump"],
    "exhaust": ["exhaust", "catalytic", "muffler", "emission", "egr", "oxygen_sensor"],
    "transmission": ["transmission", "gearbox", "clutch", "converter", "cvt", "shift"],
    "drivetrain": ["driveline", "differential", "axle", "driveshaft", "cv_joint", "half_shaft", "transfer_case"],
    "suspension": ["suspension", "strut", "shock", "spring", "control_arm", "alignment", "bushing"],
    "brakes": ["brake", "caliper", "rotor", "pad", "abs", "stability"],
    "electrical": ["electrical", "battery", "alternator", "starter", "charging", "wiring", "can_bus", "sensor"],
    "body-safety": ["body", "frame", "airbag", "seat_belt", "hvac", "air_conditioning", "windshield", "glass"],
    "wheels-tires": ["tire", "tyre", "wheel", "rim", "tpms"],
}
INDEX = "https://www.aa1car.com/index_alphabetical.htm"
QUOTA = 8

_last = [0.0]


def polite(url):
    gap = time.time() - _last[0]
    if gap < 1.2:
        time.sleep(1.2 - gap)
    _last[0] = time.time()
    return http_get(url, min_gap=0.0, timeout=45)


def main():
    os.makedirs(RAW, exist_ok=True)
    done = set()
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            done = {json.loads(l)["url"] for l in f if l.strip()}

    html = polite(INDEX)
    links = sorted({urllib.parse.urljoin(INDEX, h) for h in re.findall(r'href="([^"#?]+)"', html)})
    links = [u for u in links if "/library/" in u and not u.endswith(".pdf")]
    print(f"index lists {len(links)} library pages")

    per_system = {k: 0 for k in KEYWORDS}
    picked = {}
    for url in links:
        low = url.lower()
        for system, words in KEYWORDS.items():
            if per_system[system] >= QUOTA:
                continue
            if any(w in low for w in words):
                picked.setdefault(system, []).append(url)
                per_system[system] += 1
                break

    added = 0
    for system, urls in picked.items():
        for url in urls:
            if url in done:
                continue
            try:
                html = polite(url)
            except Exception as e:  # noqa: BLE001
                print(f"  ! {url}: {e}")
                continue
            text = strip_html(html)
            words = len(text.split())
            if words < 300:
                continue
            name = slug(urllib.parse.urlparse(url).path.strip("/").replace("/", "-"), 70)
            p = os.path.join(RAW, "www.aa1car.com", name + ".txt")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            row = {
                "doc_id": f"ref-aa1car-{name}"[:80],
                "url": url,
                "host": "www.aa1car.com",
                "system": system,
                "title": (re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I).group(1).strip()
                          if re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I) else name),
                "path": os.path.relpath(p, KB),
                "words": words,
                "rights": "reference-only",
                "purpose": "Technician-level mechanism explanation (ASE master tech).",
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
            }
            with open(MANIFEST, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            done.add(url)
            added += 1
            print(f"  + [{system}] {words:5d}w {name[:60]}")

    rows = [json.loads(l) for l in open(MANIFEST, encoding="utf-8") if l.strip()]
    print(f"\nadded {added}; reference lake now {len(rows)} docs, {sum(r['words'] for r in rows):,} words")


if __name__ == "__main__":
    main()
