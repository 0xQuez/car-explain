#!/usr/bin/env python3
"""Step 3 — Chunk the lake into retrieval units.

Chunks are heading-aware, not fixed-width. A chunk never crosses a section
boundary, because a section boundary is where Wikipedia changes subject. Long
sections are split on paragraph then sentence boundaries with a small overlap
so a fact that straddles the cut is still retrievable.

Every chunk carries the metadata the companion agent needs to answer well and
to cite honestly: source, licence, heading path, system, and the components it
mentions.
"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CHUNKS, KB, load_taxonomy, read_jsonl, write_jsonl  # noqa: E402

TARGET = 1100      # characters, roughly 180 words
MAXLEN = 1900
OVERLAP = 200
MINLEN = 200

NOISE = re.compile(
    r"^(references|see also|external links|notes|citations|bibliography|"
    r"further reading|sources|footnotes|gallery|literature)$", re.I)
HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")
CAPS_HEADING = re.compile(r"^(?:CHAPTER\s+)?[A-Z0-9][A-Z0-9 ,'’\-()\/&.]{3,68}$")


def is_caps_heading(line):
    """Scanned manuals mark sections with a bare upper-case line, not wiki markup.
    Requiring >=4 letters and no trailing period keeps sentence fragments out."""
    if len(line) > 70 or line.endswith((".", ",", ";")):
        return False
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 4 and sum(c.isupper() for c in letters) / len(letters) >= 0.85
# OCR scans (TM 9-8000) carry Cyrillic lookalikes and broken glyphs. A chunk with
# more than 5% such characters is not teachable text and is dropped whole,
# rather than cleaned into something the agent would confidently misread.
JUNK_CHAR = re.compile(r"[^\x09\x0a\x20-\x7e\u2013\u2014\u2018\u2019\u201c\u201d\u00b0\u00b1\u00b5\u00d7\u03bc]")
# Front matter and forms from scanned manuals: distribution lists, change sheets,
# error-reporting pages. They are text, but they teach nothing about a car.
BOILERPLATE = re.compile(
    r"distribution:|adjutant general|reporting errors|recommending improvements|"
    r"by order of the secretary|official:|change no\.|supersedes|"
    r"technical manual no\.|department of the army|"
    r"pin: \d|destroy this report|blank page", re.I)


def noise_ratio(text):
    if not text:
        return 1.0
    return len(JUNK_CHAR.findall(text)) / len(text)


def is_boilerplate(text):
    return len(BOILERPLATE.findall(text)) >= 2


def alias_table(tax):
    """component id -> compiled regex, plus display name.

    Generic single words ("rotor", "boot", "offset", "can") match unrelated
    senses across a whole corpus: "can" tagged 1,430 chunks as CAN bus when 4
    mentioned it. Those aliases are blocked outright.
    """
    blocked = {"can", "rotor", "offset", "runner", "boot", "relay", "compressor",
               "chassis", "servo", "bushing", "radial", "fuse", "sensor", "head",
               "head cover", "abs", "spring", "arm", "motor", "pump", "valve"}
    table = []
    for system in tax["systems"]:
        for comp in system.get("components", []):
            base = [comp["name"]] + comp.get("aliases", [])
            # Same part, different spelling: "drive shaft"/"driveshaft",
            # "tyre"/"tire", singular/plural. Without this, a part looks
            # uncovered when it is described under another name.
            terms = []
            for t in base:
                terms.append(t)
                terms.append(t.replace("-", " "))
                terms.append(t.replace(" ", "-"))
                if not t.endswith("s"):
                    terms.append(t + "s")
            terms = list(dict.fromkeys(terms))
            terms = [t for t in terms if t.lower() not in blocked and len(t) > 3]
            if not terms:
                continue
            pat = "|".join(re.escape(t) for t in sorted(set(terms), key=len, reverse=True))
            table.append((comp["id"], comp["name"], system["id"],
                          re.compile(r"(?<![A-Za-z])(" + pat + r")(?![A-Za-z])", re.I)))
    return table


def split_sections(text):
    """Yield (heading_path, body) tuples from Wikimedia plaintext."""
    lines = text.split("\n")
    path, buf = [], []
    for line in lines:
        m = HEADING.match(line.strip())
        if m:
            level = len(m.group(1)) - 2
            title = m.group(2).strip()
            if buf and "".join(buf).strip():
                yield " > ".join(path) or "(lead)", "\n".join(buf)
            path = path[:level] + [title]
            buf = []
            continue
        stripped = line.strip()
        if stripped and is_caps_heading(stripped):
            if buf and "".join(buf).strip():
                yield " > ".join(path) or "(lead)", "\n".join(buf)
            path = [stripped]
            buf = []
            continue
        buf.append(line)
    if buf and "".join(buf).strip():
        yield " > ".join(path) or "(lead)", "\n".join(buf)


def cut(text, limit=MAXLEN):
    """Split over-long text on paragraph, then sentence, boundaries."""
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for para in text.split("\n\n"):
        if len(current) + len(para) + 2 <= limit:
            current = (current + "\n\n" + para).strip()
            continue
        if current:
            parts.append(current)
        if len(para) <= limit:
            current = para
            continue
        for sent in re.split(r"(?<=[.!?])\s+", para):
            if len(current) + len(sent) + 1 <= limit:
                current = (current + " " + sent).strip()
            else:
                if current:
                    parts.append(current)
                current = sent
    if current:
        parts.append(current)
    return parts


def soft_split(body):
    """Emit ~TARGET windows with overlap, never mid-sentence when avoidable."""
    body = re.sub(r"\n{3,}", "\n\n", body.strip())
    if len(body) <= MAXLEN:
        return [body]
    windows, i = [], 0
    while i < len(body):
        end = min(i + MAXLEN, len(body))
        if end < len(body):
            cut_at = body.rfind(". ", i + TARGET // 2, end)
            cut_at = cut_at + 1 if cut_at > 0 else body.rfind(" ", i + TARGET // 2, end)
            if cut_at > 0:
                end = cut_at
        windows.append(body[i:end].strip())
        if end >= len(body):
            break
        # Start the next window at a sentence boundary, not a fixed byte offset.
        # A fixed overlap produced 713 chunks that began mid-word ("g on the
        # central drum"), which the agent then quotes as if it were a sentence.
        resume = max(end - OVERLAP, i + 1)
        nxt = re.search(r"(?<=[.!?])\s+", body[resume:end + 120])
        if nxt:
            resume = resume + nxt.end()
        i = resume
    return [w for w in windows if w]


def symptom_table(tax):
    """Symptoms are how a failing part is described in diagnostic writing.
    A chunk headed "ENGINE PINGS OR KNOCKS" is about pistons even when it never
    says the word, and a failure question will never find it by part name alone.
    """
    rows = []
    for sysx in tax["systems"]:
        for c in sysx["components"]:
            for phrase in c.get("symptoms", []):
                rows.append((c["id"], phrase.lower()))
    return rows


def main():
    tax = load_taxonomy()
    aliases = alias_table(tax)
    symptoms = symptom_table(tax)
    group_of = {x["id"]: x.get("group", "") for x in tax["systems"]}
    overview_of = {x["id"]: x.get("overview", {}).get("id", "") for x in tax["systems"]}
    manifest = read_jsonl(os.path.join(KB, "manifest.jsonl"))
    with open(os.path.join(KB, "scope.json"), encoding="utf-8") as f:
        scope = json.load(f)
    excluded = {d["title"] for d in scope.get("wrong_subject", [])}
    excluded |= set(scope.get("out_of_scope_powertrain", []))
    docs = [dict(m, tier="shippable") for m in manifest
            if m["type"] == "article" and m["title"] not in excluded]

    # Personal-study build: the research tier is now chunked into the same index
    # so retrieval can see it. The tier field keeps it separable, and the app can
    # cite it by link instead of quoting it.
    ref_manifest = os.path.join(KB, "reference", "manifest.jsonl")
    ref_added = 0
    if os.path.exists(ref_manifest):
        for r in read_jsonl(ref_manifest):
            sys_id = r.get("system")
            if sys_id in (None, "", "unclassified"):
                continue
            docs.append({
                "doc_id": r.get("doc_id") or ("ref-" + r["url"].rstrip("/").split("/")[-1][:40]),
                "path": r["path"], "title": r["title"], "type": "article",
                "systems": [sys_id], "publisher": r.get("host", "unknown"),
                "license": r.get("license", "all-rights-reserved"),
                "url": r["url"], "wordcount": r.get("words", 0), "tier": "reference",
                "attribution": r.get("attribution") or f'{r.get("host","")} — {r["title"]}',
            })
            ref_added += 1
        print(f"reference tier: {ref_added} documents added to the index")
    skipped_docs = [m["title"] for m in manifest
                    if m["type"] == "article" and m["title"] in excluded]
    ov_path = os.path.join(CHUNKS, "overrides.jsonl")
    overrides = {}
    if os.path.exists(ov_path):
        for line in open(ov_path, encoding="utf-8"):
            if line.strip():
                o = json.loads(line)
                overrides[o["sha_section"]] = o
        print(f"overrides: {len(overrides)} loaded")

    if skipped_docs:
        print(f"scope: excluded {len(skipped_docs)} documents -> {', '.join(skipped_docs[:6])}")
    chunks, stats = [], {"docs": 0, "short_dropped": 0, "noise_sections": 0, "dupes": 0}
    seen = set()

    for doc in docs:
        path = os.path.join(KB, doc["path"])
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        stats["docs"] += 1
        n_before = len(chunks)

        for heading, body in split_sections(text):
            if NOISE.match(heading.split(" > ")[-1].strip()):
                stats["noise_sections"] += 1
                continue
            body = body.replace("From Wikipedia, the free encyclopedia", "").strip()
            for piece in soft_split(body):
                if len(piece) < MINLEN:
                    stats["short_dropped"] += 1
                    continue
                if noise_ratio(piece) > 0.05 or is_boilerplate(piece):
                    stats["noisy_dropped"] = stats.get("noisy_dropped", 0) + 1
                    continue
                digest = hashlib.sha256(re.sub(r"\s+", " ", piece.lower()).encode()).hexdigest()[:16]
                if digest in seen:
                    stats["dupes"] += 1
                    continue
                seen.add(digest)
                comps, comp_systems = [], []
                for cid, cname, sid, rx in aliases:
                    if rx.search(piece):
                        comps.append(cid)
                        comp_systems.append(sid)
                systems = doc["systems"]
                # Every chunk must be reachable from a click. A chunk that names
                # no individual part is still about its system, so it is filed
                # under that system's overview entry and labelled as such.
                tag_source = "alias"
                low = piece.lower()
                for cid, phrase in symptoms:
                    if phrase in low and cid not in comps:
                        comps.append(cid)
                        if tag_source == "alias":
                            tag_source = "alias+symptom"
                if not comps:
                    tag_source = "system-overview"
                    comps = [overview_of[systems[0]]] if systems[0] in overview_of else []
                primary = systems[0]
                # A multi-system source (the Army manual) would otherwise file
                # every chunk under its first system. Let the matched parts vote.
                if len(systems) > 2 and comp_systems:
                    votes = [s for s in comp_systems if s in systems]
                    if votes:
                        primary = max(set(votes), key=votes.count)
                else:
                    # A chunk that only mentions another system's parts is better filed there.
                    for sid in comp_systems:
                        if sid in systems:
                            primary = sid
                            break
                chunks.append({
                    "chunk_id": f"{doc['doc_id']}#{len(chunks):05d}",
                    "doc_id": doc["doc_id"],
                    "title": doc["title"],
                    "url": doc["url"],
                    "publisher": doc["publisher"],
                    "license": doc["license"],
                    "attribution": doc["attribution"],
                    "system": primary,
                    "all_systems": systems,
                    "components": comps[:8],
                    "component_sources": tag_source,
                    "group": group_of.get(primary, ""),
                    "heading": heading,
                    "text": piece,
                    "chars": len(piece),
                    "sha_section": digest,
                    "tier": doc.get("tier", "shippable"),
                })
                ov = overrides.get(digest)
                if ov:
                    if ov["op"] == "drop":
                        chunks.pop()
                        stats["overrides_dropped"] = stats.get("overrides_dropped", 0) + 1
                        continue
                    if ov["op"] == "replace" and ov.get("text"):
                        chunks[-1]["text"] = ov["text"]
                        chunks[-1]["chars"] = len(ov["text"])
                        chunks[-1]["edited"] = True
                        stats["overrides_replaced"] = stats.get("overrides_replaced", 0) + 1
        if len(chunks) == n_before:
            print(f"  ! no chunks from {doc['title']}")

    write_jsonl(os.path.join(CHUNKS, "chunks.jsonl"), chunks)
    summary = {
        "documents": stats["docs"],
        "chunks": len(chunks),
        "avg_chars": round(sum(c["chars"] for c in chunks) / max(len(chunks), 1)),
        "short_dropped": stats["short_dropped"],
        "noise_sections": stats["noise_sections"],
        "duplicate_chunks": stats["dupes"],
        "noisy_chunks_dropped": stats.get("noisy_dropped", 0),
        "overrides_applied": {"dropped": stats.get("overrides_dropped", 0),
                              "replaced": stats.get("overrides_replaced", 0)},
        "chunks_with_components": sum(1 for c in chunks if c["components"]),
    }
    with open(os.path.join(CHUNKS, "chunk_stats.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
