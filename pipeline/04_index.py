#!/usr/bin/env python3
"""Step 4 — Build the retrieval index.

SQLite FTS5 with BM25 ranking. This is the v1 retriever: no API key, no model
download, runs offline, and is good enough to prove the corpus answers part
questions. The `embed` hook is where a dense retriever plugs in later; the
chunk schema does not change.
"""
import json
import re
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CHUNKS, KB, read_jsonl  # noqa: E402

DB = os.path.join(KB, "index.sqlite")


def build():
    chunks = read_jsonl(os.path.join(CHUNKS, "chunks.jsonl"))
    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    con.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE chunk_meta (
            rowid INTEGER PRIMARY KEY,
            chunk_id TEXT UNIQUE, doc_id TEXT, title TEXT, url TEXT,
            publisher TEXT, license TEXT, attribution TEXT,
            system TEXT, all_systems TEXT, components TEXT, heading TEXT, chars INT,
            grp TEXT
        );
        CREATE VIRTUAL TABLE chunk_fts USING fts5(
            text, heading, title,
            tokenize='porter unicode61'
        );
    """)
    con.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT)")
    for i, c in enumerate(chunks, 1):
        con.execute(
            "INSERT INTO chunk_meta VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (i, c["chunk_id"], c["doc_id"], c["title"], c["url"], c["publisher"],
             c["license"], c["attribution"], c["system"],
             json.dumps(c["all_systems"]), json.dumps(c["components"]),
             c["heading"], c["chars"], c.get("group", "")))
        con.execute("INSERT INTO chunk_fts(rowid, text, heading, title) VALUES (?,?,?,?)",
                    (i, c["text"], c["heading"], c["title"]))
    con.execute("INSERT INTO meta VALUES ('chunks', ?)", (str(len(chunks)),))
    con.execute("INSERT INTO meta VALUES ('built_from', 'kb/chunks/chunks.jsonl')")
    con.commit()
    print(f"index: {len(chunks)} chunks -> {DB}")
    con.close()


STOP = {"how", "does", "do", "what", "why", "when", "where", "which", "the", "a", "an",
        "is", "are", "was", "were", "it", "its", "this", "that", "of", "in", "on", "to",
        "for", "and", "or", "with", "into", "out", "my", "car", "work", "works", "make",
        "makes", "inside", "explain", "tell", "me", "about", "can", "you"}


def fts_query(q):
    """Natural-language input -> FTS5 OR query. FTS5 ANDs bare terms by default,
    so a plain sentence matches nothing."""
    toks = [t for t in re.findall(r"[a-zA-Z0-9]+", q.lower()) if t not in STOP and len(t) > 1]
    if not toks:
        toks = re.findall(r"[a-zA-Z0-9]+", q.lower()) or [q]
    quoted = [f'"{t}"' for t in toks]
    return " OR ".join(quoted)


FAILURE = re.compile(r"\b(fail|fails|failed|failing|break|breaks|broken|broke|going bad|goes bad|"
                     r"symptom|symptoms|sign|signs|problem|problems|wrong|bad)\b", re.I)
SYMPTOM_WORDS = ["noise", "leak", "wear", "worn", "grinding", "slip", "smoke", "overheat",
                 "vibration", "misfire", "click", "knock", "diagnose", "symptoms"]


def is_failure(query):
    return bool(FAILURE.search(query))


def expand_failure(query):
    """'What happens when a camshaft fails?' shares no words with diagnostic text.

    Anchor the symptom words to the part name, so the expansion can only find
    passages that talk about this part AND a failure mode. Loose symptom words
    alone pull in every article that mentions 'noise'.
    """
    words = [w for w in re.findall(r"[a-zA-Z]{4,}", query)
             if w.lower() not in {"what", "when", "does", "happens", "fails", "failure",
                                  "they", "this", "that", "with", "your", "have"}]
    if not words:
        return query
    part = max(words, key=len).lower()
    phrases = [f'"{part} {w}"' for w in SYMPTOM_WORDS]
    return query + " OR " + " OR ".join(phrases)


def search(query, system=None, component=None, group=None, limit=5):
    con = sqlite3.connect(DB)
    sql = """
        SELECT m.chunk_id, m.title, m.heading, m.system, m.url, m.license,
               bm25(chunk_fts, 1.0) AS score, snippet(chunk_fts, 0, '[', ']', ' … ', 24) AS snip,
               m.components, m.grp
        FROM chunk_fts
        JOIN chunk_meta m ON m.rowid = chunk_fts.rowid
        WHERE chunk_fts MATCH ?
        {sys}
        ORDER BY score LIMIT ?
    """
    if is_failure(query) and not component:
        query = expand_failure(query)
    params = [fts_query(query)]
    sys_clause = ""
    if system:
        sys_clause = "AND m.system = ?"
        params.append(system)
    if group:
        sys_clause += " AND m.grp = ?"
        params.append(group)
    if component:
        # A click on a part is a filter, not a keyword. The tag is the join.
        sys_clause += " AND m.components LIKE ?"
        params.append(f'%"{component}"%')
    params.append(limit)
    # A 200-char lead fragment can outrank a real explanation on term density
    # alone. Prefer chunks that can actually answer, then fall back.
    rows = con.execute(sql.format(sys=sys_clause + " AND m.chars >= 400"), params).fetchall()
    if not rows:
        rows = con.execute(sql.format(sys=sys_clause), params).fetchall()
    con.close()
    return rows


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--build":
        build()
    else:
        q = " ".join(sys.argv[1:]) or "how does a torque converter multiply torque"
        for r in search(q, limit=5):
            print(f"\n[{r[3]}] {r[1]} :: {r[2]}\n  {r[6]:.2f}  {r[7][:240]}")
