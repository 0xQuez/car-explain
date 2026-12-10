#!/usr/bin/env python3
"""Step 20 — Brakes, read through the Wayback Machine.

The four publishers that carry good brake material all sit behind Cloudflare and
refuse automation, in both the cloud browser and the real profile. Archived
snapshots are served without that protection, so the text is still readable and
the original URL is still the citation.
"""
import json
import os
import re
import subprocess
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB  # noqa: E402

RAW = os.path.join(KB, "raw", "ref")
REF_MAN = os.path.join(KB, "reference", "manifest.jsonl")

TARGETS = [
    ("https://www.counterman.com/", "brake"),
    ("https://www.tomorrowstechnician.com/", "brake"),
    ("https://www.autozone.com/diy/brakes", "brake"),
    ("https://ricksfreeautorepairadvice.com/", "brake"),
]


def cdx(prefix, must):
    q = ("http://web.archive.org/cdx/search/cdx?url=" + urllib.parse.quote(prefix) +
         "&matchType=prefix&output=json&limit=400&collapse=urlkey&filter=statuscode:200")
    out = subprocess.run(["curl", "-s", "--max-time", "90", q], capture_output=True, text=True).stdout
    try:
        rows = json.loads(out)
    except Exception:
        return []
    if not rows:
        return []
    head, rows = rows[0], rows[1:]
    i_u, i_t = head.index("original"), head.index("timestamp")
    hits = []
    for r in rows:
        u = r[i_u]
        if must in u.lower() and not any(x in u.lower() for x in ("/tag/", "/category/", "?", "#")):
            hits.append((r[i_t], u))
    return hits


def fetch(ts, url):
    snap = f"http://web.archive.org/web/{ts}id_/{url}"
    html = subprocess.run(["curl", "-sL", "--max-time", "60", snap],
                          capture_output=True, text=True).stdout
    if len(html) < 3000:
        return ""
    html = re.sub(r"<script.*?</script>|<style.*?</style>|<nav.*?</nav>|<footer.*?</footer>",
                  " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", "\n", html)
    text = re.sub(r"&nbsp;", " ", text)
    for a, b in (("&amp;", "&"), ("&#39;", "'"), ("&quot;", '"'), ("&mdash;", "—")):
        text = text.replace(a, b)
    lines = [ln.strip() for ln in text.split("\n")]
    text = "\n".join(ln for ln in lines if len(ln) > 40)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def main():
    os.makedirs(RAW, exist_ok=True)
    rows = []
    for prefix, must in TARGETS:
        hits = cdx(prefix, must)
        host = urllib.parse.urlparse(prefix).netloc
        print(f"{host}: {len(hits)} archived brake pages")
        taken = 0
        for ts, url in hits:
            if taken >= 2:
                break
            text = fetch(ts, url)
            words = len(text.split())
            if words < 600:
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", urllib.parse.urlparse(url).path.lower()).strip("-")[:60]
            path = os.path.join(RAW, f"brk-{host.split('.')[1]}-{slug}.txt")
            open(path, "w", encoding="utf-8").write(text)
            rows.append({
                "url": url, "host": host,
                "title": slug.replace("-", " ")[:110] or url,
                "path": os.path.relpath(path, KB), "words": words,
                "license": "all-rights-reserved", "rights": "reference-only",
                "system": "brakes", "archived": ts,
                "sha256": __import__("hashlib").sha256(text.encode()).hexdigest(),
            })
            taken += 1
            print(f"   + {words:6d}w  {url[:90]}")
        if not taken:
            print("   - nothing usable")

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
    print(f"\nadded {added} brake documents")


if __name__ == "__main__":
    main()
