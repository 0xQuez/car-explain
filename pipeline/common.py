"""Shared helpers for the car-explain knowledge-base pipeline."""
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = os.path.join(ROOT, "kb")
RAW = os.path.join(KB, "raw")
ASSETS = os.path.join(KB, "assets")
CHUNKS = os.path.join(KB, "chunks")
REPORTS = os.path.join(ROOT, "reports")
for d in (KB, RAW, ASSETS, CHUNKS, REPORTS):
    os.makedirs(d, exist_ok=True)

UA = "car-explain-research/0.2 (educational RAG project; contact cquez221@gmail.com)"
WIKI_API = "https://en.wikipedia.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

_last_call = [0.0]


def throttle(min_gap=0.35):
    gap = time.time() - _last_call[0]
    if gap < min_gap:
        time.sleep(min_gap - gap)
    _last_call[0] = time.time()


def http_get(url, params=None, timeout=45, min_gap=0.35, tries=3, raw=False):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(tries):
        throttle(min_gap)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    import gzip
                    data = gzip.decompress(data)
                return data if raw else data.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def wiki(params):
    params = dict(params)
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    return json.loads(http_get(WIKI_API, params))


def commons(params):
    params = dict(params)
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    return json.loads(http_get(COMMONS_API, params))


def slug(s, maxlen=80):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:maxlen] or "untitled"


def sha256(path_or_bytes):
    h = hashlib.sha256()
    if isinstance(path_or_bytes, bytes):
        h.update(path_or_bytes)
    else:
        with open(path_or_bytes, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
    return h.hexdigest()


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def append_jsonl(path, row):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def load_taxonomy():
    with open(os.path.join(ROOT, "pipeline", "taxonomy.json"), encoding="utf-8") as f:
        return json.load(f)


def normalize_license(raw):
    """Map a license string to a coarse, machine-checkable class."""
    if not raw:
        return "unknown"
    r = raw.lower().replace("_", " ").replace("-", " ")
    if "public domain" in r or "publicdomain" in r or r.strip() in ("pd", "cc0"):
        return "public-domain"
    if "cc by sa" in r or "ccbysa" in r:
        return "cc-by-sa"
    if "cc by" in r or "ccby" in r:
        return "cc-by"
    if "gfdl" in r:
        return "gfdl"
    if "copyright" in r or "all rights reserved" in r:
        return "all-rights-reserved"
    if "fair use" in r:
        return "fair-use"
    return "unknown"


def strip_html(html):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text("\n")
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()
