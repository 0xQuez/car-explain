#!/usr/bin/env python3
"""Fail when tracked files that should not be in the repo come back.

Rules, each over `git ls-files`:
  1. duplicate    two tracked files of at least MIN_DUP_BYTES share a SHA-256
  2. versioned    a name containing .backup. / .bak / .vN. (an old copy kept beside the live one)
  3. sqlite-side  a committed SQLite -shm / -wal file (runtime state, never source)
  4. template     a file under app/src/assets/ that no file under app/src or app/index.html mentions
  5. scratch      a top-level app/*.mjs script or a *-unused directory

Anything that is meant to stay goes in ALLOW with the reason it stays. Remove the entry when the reason ends.
"""
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_DUP_BYTES = 64 * 1024

ALLOW = {
    "eval/gold.backup.jsonl": "pipeline/42_repair_panels.py:28,113 diffs the repaired gold set against it",
    "app/models-unused/": "placeholder GLBs kept on purpose; app/SHOWROOM.md documents them and .vercelignore keeps them off the deploy",
    "app/*.mjs": "Playwright debug and screenshot scripts kept on purpose for manual checks of the showroom",
}

VERSIONED = re.compile(r"\.(backup|bak)(\.|$)|\.v\d+\.")
SIDE = re.compile(r"\.sqlite3?-(shm|wal)$")
SCRATCH = re.compile(r"^app/[^/]+\.mjs$|(^|/)[^/]+-unused/")


def tracked():
    out = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode()
    return [p for p in out.split("\0") if p and os.path.isfile(os.path.join(ROOT, p))]


def allowed(path):
    for pattern in ALLOW:
        if pattern.endswith("/") and path.startswith(pattern):
            return True
        if "*" in pattern and re.fullmatch(pattern.replace(".", r"\.").replace("*", "[^/]*"), path):
            return True
        if path == pattern:
            return True
    return False


def read(path):
    with open(os.path.join(ROOT, path), "rb") as fh:
        return fh.read()


def main():
    files = tracked()
    problems = []

    by_hash = {}
    for p in files:
        if os.path.getsize(os.path.join(ROOT, p)) >= MIN_DUP_BYTES:
            by_hash.setdefault(hashlib.sha256(read(p)).hexdigest(), []).append(p)
    for paths in by_hash.values():
        if len(paths) > 1:
            problems.append("duplicate: %s are byte-identical; keep one" % ", ".join(paths))

    for p in files:
        if SIDE.search(p):
            problems.append("sqlite-side: %s is runtime state; delete it (.gitignore covers it)" % p)
        elif VERSIONED.search(os.path.basename(p)) and not allowed(p):
            problems.append("versioned: %s is an old copy; delete it or add it to ALLOW with a reason" % p)
        if SCRATCH.search(p) and not allowed(p):
            problems.append("scratch: %s; delete it or add it to ALLOW with a reason" % p)

    sources = [p for p in files if p.startswith("app/src/") and not p.startswith("app/src/assets/") or p == "app/index.html"]
    text = ""
    for p in sources:
        try:
            text += read(p).decode("utf-8") + "\n"
        except UnicodeDecodeError:
            pass
    for p in files:
        if p.startswith("app/src/assets/") and os.path.basename(p) not in text and not allowed(p):
            problems.append("template: %s is not referenced by app/src or app/index.html" % p)

    if problems:
        print("\n".join(sorted(problems)))
        print("\n%d leftover problem(s)" % len(problems))
        return 1
    print("ok: %d tracked files, no leftovers" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
