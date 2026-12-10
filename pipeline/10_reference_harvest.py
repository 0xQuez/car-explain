#!/usr/bin/env python3
"""Step 10 — Reference harvest (copyrighted sources, research use only).

These pages never enter the shipped RAG index. They exist so an authoring agent
can read strong explanations and write our own text from them. Facts are not
copyrightable; the sentences that carry them are. Every row here is marked
`rights: reference-only` and the chunk/index stages skip them.

Politeness: robots.txt is honoured for `User-agent: *`, one request per host per
1.2 s, and the crawl stops at each host's page cap.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.robotparser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, http_get, slug, strip_html  # noqa: E402

REF = os.path.join(KB, "reference")
RAW = os.path.join(REF, "raw")
MANIFEST = os.path.join(REF, "manifest.jsonl")
STATE = os.path.join(REF, "state.json")
UA = "car-explain-research/0.3 (educational study; contact cquez221@gmail.com)"

SOURCES = [
    {
        "host": "www.howacarworks.com",
        "seeds": ["/basics", "/workshop", "/"],
        "allow": ("/basics/", "/workshop/", "/engine/", "/transmission/", "/brakes/",
                  "/suspension/", "/electrical/", "/bodywork/", "/cooling/", "/fuel/"),
        "deny": ("/tag/", "/search", "/cart", "/account", "/forum", "/user/"),
        "cap": 90,
        "why": "One article per system in plain explanatory prose, with cutaways. Closest editorial match to the app.",
    },
    {
        "host": "www.aa1car.com",
        "seeds": ["/library.htm"],
        "allow": ("/library/",),
        "deny": ("/blog/",),
        "cap": 120,
        "why": "Technician-level explanations of ignition, fuel, emissions, ABS, cooling, written by an ASE master tech.",
    },
]

PRIORITY = ("engine", "transmission", "transaxle", "driveline", "differential", "axle",
            "cooling", "radiator", "electrical", "charging", "starting", "battery",
            "ignition", "spark", "fuel", "injector", "emission", "catalytic", "exhaust",
            "suspension", "strut", "steering", "brake", "abs", "hvac", "air_conditioning")

_last = {}


def polite_get(url, host):
    gap = time.time() - _last.get(host, 0)
    if gap < 1.2:
        time.sleep(1.2 - gap)
    _last[host] = time.time()
    return http_get(url, min_gap=0.0, timeout=45)


def allowed(host):
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse(polite_get(f"https://{host}/robots.txt", host).splitlines())
        return rp
    except Exception:  # noqa: BLE001
        return None


def main():
    os.makedirs(RAW, exist_ok=True)
    done = set()
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done.add(json.loads(line)["url"])
    total = 0

    for spec in SOURCES:
        host = spec["host"]
        rp = allowed(host)
        queue = [f"https://{host}{p}" for p in spec["seeds"]]
        seen = set(queue)
        got = 0
        print(f"\n== {host} — cap {spec['cap']} from {len(queue)} seeds")
        while queue and got < spec["cap"]:
            queue.sort(key=lambda u: -sum(k in u.lower() for k in PRIORITY))
            url = queue.pop(0)
            if url in done or url in seen and got and url not in done:
                pass
            if rp and not rp.can_fetch(UA, url):
                print(f"  robots deny {url}")
                continue
            try:
                html = polite_get(url, host)
            except Exception as e:  # noqa: BLE001
                print(f"  ! {url}: {e}")
                continue
            path = urllib.parse.urlparse(url).path
            text = strip_html(html)
            words = len(text.split())
            if words > 250:
                name = slug(path.strip("/").replace("/", "-"), 70) or "index"
                p = os.path.join(RAW, host, name + ".txt")
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
                row = {
                    "doc_id": f"ref-{slug(host, 30)}-{name}"[:80],
                    "url": url,
                    "host": host,
                    "title": (re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
                              .group(1).strip() if re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I) else name),
                    "path": os.path.relpath(p, KB),
                    "words": words,
                    "rights": "reference-only",
                    "purpose": spec["why"],
                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "sha256": hashlib.sha256(text.encode()).hexdigest(),
                }
                with open(MANIFEST, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                done.add(url)
                got += 1
                total += 1
                print(f"  + {words:5d}w  {path[:70]}")

            # Discover links on the same host inside the allow prefixes.
            for href in re.findall(r'href="([^"#?]+)"', html):
                # This site links its own AMP variants. Strip the suffix so the
                # canonical page is fetched instead of being skipped as a dupe.
                if href.endswith(".amp"):
                    href = href[:-4]
                link = urllib.parse.urljoin(url, href)
                pu = urllib.parse.urlparse(link)
                if pu.netloc != host or link in seen:
                    continue
                if not any(pu.path.startswith(a) for a in spec["allow"]):
                    continue
                if any(pu.path.startswith(d) for d in spec["deny"]):
                    continue

                seen.add(link)
                queue.append(link)

    print(f"\nreference documents: {total} new")
    if os.path.exists(MANIFEST):
        rows = [json.loads(l) for l in open(MANIFEST, encoding="utf-8") if l.strip()]
        print(f"total in reference lake: {len(rows)}, {sum(r['words'] for r in rows):,} words")


if __name__ == "__main__":
    main()
