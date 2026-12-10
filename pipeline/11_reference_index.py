#!/usr/bin/env python3
"""Step 11 — Index the reference lake and publish the register.

Separate index, separate database. The shipped corpus (`kb/index.sqlite`) never
mixes with reference material, so a retrieval bug cannot leak copyrighted prose
into the product.
"""
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KB, REPORTS, load_taxonomy, read_jsonl  # noqa: E402

REF = os.path.join(KB, "reference")
DB = os.path.join(REF, "index.sqlite")


def build():
    rows = read_jsonl(os.path.join(REF, "manifest.jsonl"))
    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    con.executescript("""
        CREATE TABLE doc(id INTEGER PRIMARY KEY, doc_id TEXT, url TEXT, host TEXT,
                         title TEXT, system TEXT, path TEXT, words INT, rights TEXT);
        CREATE VIRTUAL TABLE doc_fts USING fts5(text, title, host, tokenize='porter unicode61');
        CREATE TABLE passage(id INTEGER PRIMARY KEY, doc_id TEXT, url TEXT, host TEXT,
                             title TEXT, ord INT, words INT);
        CREATE VIRTUAL TABLE passage_fts USING fts5(text, title, tokenize='porter unicode61');
    """)
    # Document-level BM25 drowns a passage in a 4000-word page. Authoring needs
    # the passage, so every reference document is also split into ~1200-char
    # paragraphs and indexed separately.
    def passages(text, target=1200):
        out, cur = [], ""
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if not para:
                continue
            if len(cur) + len(para) + 2 <= target:
                cur = (cur + "\n\n" + para).strip()
            else:
                if cur:
                    out.append(cur)
                cur = para
        if cur:
            out.append(cur)
        return out
    n = 0
    for r in rows:
        p = os.path.join(KB, r["path"])
        if not os.path.exists(p):
            continue
        text = open(p, encoding="utf-8").read()
        n += 1
        cur = con.execute("INSERT INTO doc VALUES (?,?,?,?,?,?,?,?,?)",
                          (n, r["doc_id"], r["url"], r["host"], r["title"],
                           r.get("system", ""), r["path"], r["words"], r["rights"]))
        did = cur.lastrowid
        con.execute("INSERT INTO doc_fts(rowid, text, title, host) VALUES (?,?,?,?)",
                    (did, text, r["title"], r["host"]))
        for i, psg in enumerate(passages(text)):
            if len(psg) < 200:
                continue
            c2 = con.execute("INSERT INTO passage(doc_id,url,host,title,ord,words) VALUES (?,?,?,?,?,?)",
                             (r["doc_id"], r["url"], r["host"], r["title"], i, len(psg.split())))
            con.execute("INSERT INTO passage_fts(rowid, text, title) VALUES (?,?,?)",
                        (c2.lastrowid, psg, r["title"]))
    con.commit()
    con.close()
    print(f"reference index: {n} documents -> {DB}")


def register():
    rows = read_jsonl(os.path.join(REF, "manifest.jsonl"))
    by_host = Counter(r["host"] for r in rows)
    words = sum(r["words"] for r in rows)
    out = ["# Reference register — copyrighted sources, research use only\n",
           "These documents inform original writing. They are **never** chunked into "
           "the shipped corpus and must not be reproduced verbatim in the app.\n",
           f"- Documents: **{len(rows)}**", f"- Words: **{words:,}**",
           f"- Hosts: {', '.join(f'{h} ({n})' for h, n in by_host.most_common())}\n",
           "| Host | Title | Words | Rights | URL |", "|---|---|---:|---|---|"]
    for r in sorted(rows, key=lambda x: (x["host"], -x["words"])):
        out.append(f"| {r['host']} | {r['title'][:70].replace('|','/')} | {r['words']:,} "
                   f"| reference-only | {r['url']} |")
    path = os.path.join(REPORTS, "SOURCES_REFERENCE.md")
    open(path, "w", encoding="utf-8").write("\n".join(out))
    print(f"wrote {path}")


if __name__ == "__main__":
    build()
    register()
