#!/usr/bin/env python3
"""Step 13 — Validate authored panels.

Three tests before any authored text is allowed near the app:

  1. Length and register. ~150 words, short sentences, plain wording.
  2. Originality. No 8-word run may appear in any reference or shippable source.
     A shared 8-gram is copying; a shared 5-gram is usually a stock phrase.
  3. Provenance. Every panel names at least two independent sources.

Copied text is the one failure that cannot be undone after shipping, so this
check runs on every panel, every time.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CHUNKS, KB, REPORTS, read_jsonl  # noqa: E402

REF = os.path.join(KB, "reference")
PANELS = os.path.join(KB, "authored", "panels.json")
N_HARD = 8
N_SOFT = 5


def shingles(words, n):
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


def build_corpus_sets():
    """8-gram and 5-gram sets from every text we did not write."""
    hard, soft = set(), set()
    for r in read_jsonl(os.path.join(REF, "manifest.jsonl")):
        p = os.path.join(KB, r["path"])
        if not os.path.exists(p):
            continue
        words = re.findall(r"[a-z0-9']+", open(p, encoding="utf-8").read().lower())
        hard |= shingles(words, N_HARD)
        soft |= shingles(words, N_SOFT)
    for c in read_jsonl(os.path.join(CHUNKS, "chunks.jsonl")):
        words = re.findall(r"[a-z0-9']+", c["text"].lower())
        hard |= shingles(words, N_HARD)
        soft |= shingles(words, N_SOFT)
    return hard, soft


def syllables(word):
    w = word.lower()
    return max(1, len(re.findall(r"[aeiouy]+", w)))


def check(panel, hard, soft):
    text = panel["text"]
    words = re.findall(r"[a-z0-9']+", text.lower())
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
    sents = [len(re.findall(r"[a-z0-9']+", s.lower())) for s in sentences]
    long_words = sum(1 for w in words if syllables(w) >= 4)
    panel_hard = shingles(words, N_HARD)
    panel_soft = shingles(words, N_SOFT)
    hard_hits = panel_hard & hard
    soft_hits = panel_soft & soft
    return {
        "component": panel["component_id"],
        "system": panel["system"],
        "words": len(words),
        "sentences": len(sentences),
        "avg_sentence_words": round(sum(sents) / max(len(sents), 1), 1),
        "longest_sentence": max(sents) if sents else 0,
        "long_word_share": round(long_words / max(len(words), 1), 3),
        "sources": len(panel.get("sources", [])),
        "hosts": len({s["host"] for s in panel.get("sources", [])}),
        "copied_8gram": len(hard_hits),
        "shared_5gram": len(soft_hits),
        "examples": sorted(hard_hits)[:3] + sorted(soft_hits)[:3],
        "pass_length": 120 <= len(words) <= 185,
        "pass_original": len(hard_hits) == 0,
        "pass_provenance": len({s["host"] for s in panel.get("sources", [])}) >= 2,
        "pass_sentences": (sum(sents) / max(len(sents), 1)) <= 22,
    }


def main():
    panels = json.load(open(PANELS, encoding="utf-8"))
    hard, soft = build_corpus_sets()
    print(f"corpus shingles: {len(hard):,} distinct {N_HARD}-grams, {len(soft):,} distinct {N_SOFT}-grams")

    results = [check(p, hard, soft) for p in panels]
    out = ["# Authoring check\n",
           f"Reference + shippable shingles: {len(hard):,} at {N_HARD} words, {len(soft):,} at {N_SOFT}.\n",
           "| Component | Words | Avg sentence | Longest | Sources (hosts) | Copied 8-gram | Shared 5-gram | Verdict |",
           "|---|---:|---:|---:|---:|---:|---:|---|"]
    worst = 0
    for r in results:
        verdict = "PASS" if all([r["pass_length"], r["pass_original"], r["pass_provenance"],
                                 r["pass_sentences"]]) else "REVIEW"
        worst = max(worst, r["copied_8gram"])
        out.append(f"| {r['component']} | {r['words']} | {r['avg_sentence_words']} | "
                   f"{r['longest_sentence']} | {r['sources']} ({r['hosts']}) | "
                   f"{r['copied_8gram']} | {r['shared_5gram']} | {verdict} |")
    out.append("")
    for r in results:
        if r["examples"]:
            out.append(f"**{r['component']} overlaps:** " + "; ".join(f"`{e}`" for e in r["examples"]))
    path = os.path.join(REPORTS, "AUTHORING_REPORT.md")
    open(path, "w", encoding="utf-8").write("\n".join(out))

    for r in results:
        print(f"\n{r['component']:14s} {r['words']:3d}w  avg {r['avg_sentence_words']:4.1f}  "
              f"sources {r['sources']} ({r['hosts']} hosts)  copied8 {r['copied_8gram']}  "
              f"shared5 {r['shared_5gram']}  "
              f"{'PASS' if all([r['pass_length'], r['pass_original'], r['pass_provenance'], r['pass_sentences']]) else 'REVIEW'}")
        for e in r["examples"][:4]:
            print(f"     overlap: {e}")
    print(f"\nwrote {path}")


if __name__ == "__main__":
    main()
