#!/usr/bin/env python3
"""Step 19 — Fill the two weakest systems from public-domain and open sources.

Electrical: NEETS, the US Navy's electricity and electronics training series.
  Only the modules that describe parts a car actually has are taken. Antennas,
  microwaves and synchros teach nothing about a 12V system, and padding the
  corpus with them would lift a score while lowering answer quality.

Brakes: How a Car Works, a second publisher next to aa1car, which currently
  supplies most brake documents and therefore dominates the share metric.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB  # noqa: E402

RAW = os.path.join(KB, "raw", "ref")
REF_MAN = os.path.join(KB, "reference", "manifest.jsonl")

# Module number -> what a car actually uses it for.
NEETS = {
    1: ("Matter, Energy, and Direct Current", "current, voltage, resistance, series and parallel circuits"),
    2: ("Alternating Current", "AC waveforms, inductance, capacitance"),
    3: ("Circuit Protection, Control, and Measurement", "fuses, circuit breakers, meters"),
    4: ("Electrical Conductors, Wiring, and Schematics", "wire, connectors, reading a wiring diagram"),
    5: ("Generators and Motors", "how a starter motor and alternator work"),
    7: ("Solid-State Devices and Power Supplies", "diodes, rectifiers, voltage regulation"),
    21: ("Test Methods and Practices", "measuring voltage drop and continuity"),
    22: ("Digital Computers", "logic gates, memory, microprocessors"),
}

BRAKES = [
    ("how-the-braking-system-works", "How the braking system works"),
    ("how-disc-brakes-work", "How disc brakes work"),
    ("how-drum-brakes-work", "How drum brakes work"),
    ("how-anti-lock-braking-works", "How anti-lock braking works"),
]


def append_manifest(rows):
    existing = set()
    if os.path.exists(REF_MAN):
        for line in open(REF_MAN, encoding="utf-8"):
            if line.strip():
                existing.add(json.loads(line)["url"])
    added = 0
    with open(REF_MAN, "a", encoding="utf-8") as f:
        for r in rows:
            if r["url"] in existing:
                continue
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            added += 1
    return added


def harvest_neets():
    meta = json.loads(subprocess.run(
        ["curl", "-s", "https://archive.org/metadata/neetsmodules_202003"],
        capture_output=True, text=True).stdout)
    files = {f["name"]: f for f in meta.get("files", []) if f["name"].lower().endswith(".pdf")}
    rows = []
    os.makedirs(RAW, exist_ok=True)
    for num, (title, why) in NEETS.items():
        cand = [n for n in files if re.search(rf"\bMOD\s*{num}\s+NAVEDTRA", n, re.I)]
        if not cand:
            print(f"  ! module {num} not found")
            continue
        name = sorted(cand, key=len)[0]
        url = f"https://archive.org/download/neetsmodules_202003/{name.replace(' ', '%20')}"
        dest = os.path.join(RAW, f"neets-mod{num:02d}.pdf")
        if not os.path.exists(dest) or os.path.getsize(dest) < 50000:
            subprocess.run(["curl", "-sL", "-o", dest, url], check=False)
        size = os.path.getsize(dest) if os.path.exists(dest) else 0
        if size < 50000:
            print(f"  ! module {num} download failed ({size} bytes)")
            continue
        try:
            import fitz  # pymupdf
        except ImportError:
            import pymupdf as fitz
        doc = fitz.open(dest)
        text = "\n\n".join(p.get_text() for p in doc)
        doc.close()
        words = len(text.split())
        if words < 2000:
            print(f"  ! module {num} has only {words} words, no text layer")
            continue
        txt_path = os.path.join(RAW, f"neets-mod{num:02d}.txt")
        open(txt_path, "w", encoding="utf-8").write(text)
        rows.append({
            "url": url, "host": "archive.org (U.S. Navy NEETS)", "title": f"NEETS Module {num:02d}: {title}",
            "path": os.path.relpath(txt_path, KB), "words": words,
            "license": "public-domain", "rights": "reference-only",
            "system": "electrical", "note": why,
            "sha256": __import__("hashlib").sha256(text.encode()).hexdigest(),
        })
        print(f"  + NEETS {num:02d} {words:,} words — {why}")
    return rows


def discover_brake_articles():
    import urllib.request
    req = urllib.request.Request("https://www.howacarworks.com/brakes.amp",
                                 headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
    slugs = []
    for m in re.finditer(r'href="(/basics/[a-z0-9-]+)', html):
        s = m.group(1).replace("/basics/", "")
        if s not in slugs and ("brak" in s or "abs" in s or "handbrake" in s):
            slugs.append(s)
    return slugs[:8]


def harvest_brakes():
    import urllib.request
    rows = []
    found = discover_brake_articles()
    print("  brake articles found:", len(found))
    for slug in found:
        title = slug.replace("-", " ").capitalize()
        url = f"https://www.howacarworks.com/basics/{slug}.amp"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            html = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            print(f"  ! {slug}: {e}")
            continue
        text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"\s{2,}", " ", text).strip()
        words = len(text.split())
        if words < 400:
            print(f"  ! {slug}: only {words} words")
            continue
        p = os.path.join(RAW, f"hcw-brake-{slug}.txt")
        open(p, "w", encoding="utf-8").write(text)
        rows.append({
            "url": url.replace(".amp", ""), "host": "www.howacarworks.com", "title": title,
            "path": os.path.relpath(p, KB), "words": words,
            "license": "all-rights-reserved", "rights": "reference-only",
            "system": "brakes",
            "sha256": __import__("hashlib").sha256(text.encode()).hexdigest(),
        })
        print(f"  + {title} ({words:,} words)")
    return rows


if __name__ == "__main__":
    print("NEETS:")
    a = harvest_neets()
    print("Brakes:")
    b = harvest_brakes()
    print(f"manifest: added {append_manifest(a + b)} rows")
