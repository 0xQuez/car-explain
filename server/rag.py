#!/usr/bin/env python3
"""Retrieval-augmented answering over the car knowledge base.

Pipeline: question -> BM25 over 8,100 chunks -> top passages -> grounded answer
(LLM if a credential is available, otherwise extractive) -> answer + citations.

Run:  python3 server/rag.py          (uvicorn on 127.0.0.1:8788)
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from collections import Counter
from typing import Any, Dict, List, Optional

import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHUNKS = os.path.join(ROOT, "kb", "chunks", "chunks.jsonl")
CONFIG = os.path.expanduser("~/.hermes/config.yaml")
AUTH = os.path.expanduser("~/.hermes/auth.json")

def load_env(path: str) -> None:
    """Read KEY=VALUE pairs from .env without adding a dependency."""
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except FileNotFoundError:
        pass


load_env(os.path.join(ROOT, ".env"))

STOP = set("""a an the and or of to in for on with is are was were be been being it its this that these those
what how why when where which who whom do does did can could should would will may might must as at by from into
about over under between during than then there their they you your i we our not no if so but also more most
some any all each other such only own same very just does""".split())


def tokenize(text: str) -> list[str]:
    out = []
    for t in re.findall(r"[a-z0-9]+", text.lower()):
        if t in STOP or len(t) < 2:
            continue
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


class Chunk:
    __slots__ = ("i", "cid", "text", "title", "heading", "url", "publisher", "system", "components", "license",
                 "tier", "tf", "len")

    def __init__(self, i: int, d: dict[str, Any]):
        self.i = i
        self.cid = d.get("chunk_id", "")
        self.text = d.get("text", "")
        self.title = d.get("title", "")
        self.heading = d.get("heading", "")
        self.url = d.get("url", "")
        self.publisher = d.get("publisher", "")
        self.system = d.get("system", "") or ""
        self.components = " ".join(d.get("components") or [])
        self.license = d.get("license", "")
        self.tier = d.get("tier", "")
        # Field weights: a component name in the metadata is a stronger signal than prose.
        body = tokenize(self.text)
        head = tokenize(self.heading) * 2
        title = tokenize(self.title) * 3
        comps = tokenize(self.components) * 3
        toks = body + head + title + comps
        self.tf = Counter(toks)
        self.len = len(toks)


ALIASES: Dict[str, List[str]] = {}


def load_aliases() -> None:
    """Map the words a question is likely to use onto a component id."""
    try:
        tax = json.load(open(os.path.join(ROOT, "pipeline", "taxonomy.json"), encoding="utf-8"))
    except FileNotFoundError:
        return
    for s in tax["systems"]:
        syn = {s["id"]: [s["name"]]}
        for cid, names in syn.items():
            ALIASES[cid] = names
        for c in s["components"]:
            words = [c["id"].replace("-", " "), c["name"]]
            words += c.get("aliases", []) if isinstance(c.get("aliases"), list) else []
            ALIASES[c["id"]] = words


EXTRA = {
    "turbo": ["turbo", "turbocharger"], "ecu": ["ecu", "engine control unit", "engine management"],
    "cvt": ["cvt", "continuously variable"], "lsd": ["lsd", "limited slip"],
    "abs": ["abs", "anti lock"], "tpms": ["tpms", "tire pressure"],
    "maf-sensor": ["maf", "mass airflow"], "o2-sensor": ["o2", "oxygen sensor", "lambda"],
    "anti-roll-bar": ["anti roll", "sway bar", "stabiliser", "stabilizer"],
    "brake-disc": ["brake disc", "rotor"], "brake-pad": ["brake pad"], "damper": ["damper", "shock absorber"],
    "spring": ["coil spring", "spring"], "airbag": ["airbag", "air bag"], "seatbelt": ["seat belt", "seatbelt"],
    "cv-joint": ["cv joint", "constant velocity"], "driveshaft": ["driveshaft", "prop shaft"],
    "torque-converter": ["torque converter"], "gearbox": ["gearbox", "transmission"],
    "catalytic-converter": ["catalytic", "cat converter"], "egr": ["egr", "exhaust gas recirculation"],
    "intake-manifold": ["intake manifold"], "throttle-body": ["throttle body"], "fuel-pump": ["fuel pump"],
    "fuel-tank": ["fuel tank"], "oil-pump": ["oil pump"], "oil-filter": ["oil filter"],
    "master-cylinder": ["master cylinder"], "steering-rack": ["steering rack"], "steering-column": ["steering column"],
    "control-arm": ["control arm", "wishbone"], "wheel-cylinder": ["wheel cylinder"], "distributor": ["distributor"],
}


def detect(query: str) -> Optional[str]:
    """Which component is this question about, if any."""
    q = " " + re.sub(r"[^a-z0-9 ]+", " ", query.lower()) + " "
    best, best_len = None, 0
    table = dict(ALIASES)
    for cid, words in EXTRA.items():
        table[cid] = list(dict.fromkeys(table.get(cid, []) + words))
    for cid, words in table.items():
        for w in words:
            w = w.lower().strip()
            if len(w) > 2 and (" " + w + " ") in q or (" " + w + "s ") in q:
                if len(w) > best_len:
                    best, best_len = cid, len(w)
    return best


class Index:
    def __init__(self, path: str):
        self.chunks: list[Chunk] = []
        with open(path, encoding="utf-8") as f:
            for i, line in enumerate(f):
                self.chunks.append(Chunk(i, json.loads(line)))
        self.N = len(self.chunks)
        self.by_id: Dict[str, Chunk] = {}
        for c in self.chunks:
            if c.tier == "authored" and c.cid:
                self.by_id[c.cid] = c
        self.df: Counter[str] = Counter()
        for c in self.chunks:
            self.df.update(c.tf.keys())
        self.avgdl = sum(c.len for c in self.chunks) / max(1, self.N)
        self.k1, self.b = 1.5, 0.75

    def authored_for(self, key: str) -> Optional["Chunk"]:
        """authored-part-<component> or authored-system-<system>."""
        return self.by_id.get(key) or self.by_id.get("authored-part-" + key) or self.by_id.get("authored-system-" + key)

    def search(self, question: str, k: int = 6) -> list[tuple[float, Chunk]]:
        q = tokenize(question)
        if not q:
            return []
        qcount = Counter(q)
        scored: list[tuple[float, int]] = []
        for c in self.chunks:
            s = 0.0
            for term, qn in qcount.items():
                f = c.tf.get(term)
                if not f:
                    continue
                df = self.df.get(term, 0)
                idf = math.log((self.N - df + 0.5) / (df + 0.5) + 1)
                s += idf * (f * (self.k1 + 1)) / (f + self.k1 * (1 - self.b + self.b * c.len / self.avgdl)) * qn
            if s > 0:
                # Our own vetted prose outranks scraped mentions of the same term.
                if c.tier == "authored":
                    # Mild preference only: a heavy boost pushes a good general chunk above the
                    # chunk that actually answers the specific question.
                    s *= 1.25
                scored.append((s, c.i))
        scored.sort(reverse=True)
        return [(s, self.chunks[i]) for s, i in scored[:k]]


INDEX: Index | None = None


def index() -> Index:
    global INDEX
    if INDEX is None:
        load_aliases()
        INDEX = Index(CHUNKS)
    return INDEX


# --- generation -------------------------------------------------------------

def credential() -> tuple[str, str, str] | None:
    """(base_url, key, model) or None. Env wins; the local Hermes credential is a
    development convenience and will simply fail closed when it is stale."""
    base = os.environ.get("NOUS_BASE_URL") or "https://inference-api.nousresearch.com/v1"
    model = os.environ.get("NOUS_MODEL") or "deepseek/deepseek-v4.1-flash-1017"
    key = os.environ.get("NOUS_API_KEY")
    if key:
        return base, key, model
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"), key, os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    try:
        auth = json.load(open(AUTH, encoding="utf-8"))
        nous = auth.get("providers", {}).get("nous", {})
        key = nous.get("agent_key") or nous.get("access_token")
        if key:
            return (
                nous.get("inference_base_url") or base,
                key,
                os.environ.get("NOUS_MODEL") or "deepseek/deepseek-v4.1-flash-1017",
            )
    except Exception:
        return None
    return None


SYS = (
    "You explain car systems to a curious non-expert, in plain English.\n"
    "Method: silently list every supported fact in the passages, then write 4 to 6 short sentences that state "
    "as many of those facts as answer the question. One sentence per fact. No preamble, no summary line.\n"
    "When the question is about function or role, cover: what the part is, the job it does, and how it does it. "
    "When it asks what happens on failure, cover: the failure modes and the symptom a driver would notice, and "
    "what the repair usually involves.\n"
    "Cite each claim with [n] from the passages. Do not open with a refusal: answer what is supported, then add "
    "at most one short sentence naming what the library does not cover."
)


def compose_passages(hits: list[tuple[float, Chunk]]) -> list[dict[str, Any]]:
    out = []
    for n, (score, c) in enumerate(hits, 1):
        head = c.heading if c.heading and c.heading != "(lead)" else ""
        out.append({
            "n": n,
            "title": c.title,
            "heading": head,
            "url": c.url,
            "publisher": c.publisher,
            "system": c.system,
            "components": c.components.split(),
            "license": c.license,
            "score": round(score, 2),
            "snippet": " ".join(c.text.split())[:900],
        })
    return out


def extractive(question: str, hits: list[tuple[float, Chunk]]) -> str:
    """No model available: answer with the sentences that actually match the question."""
    q = set(tokenize(question))
    picked: list[str] = []
    for score, c in hits[:3]:
        sentences = re.split(r"(?<=[.!?])\s+", " ".join(c.text.split()))
        best = []
        for s in sentences:
            if len(s) < 40:
                continue
            overlap = len(q & set(tokenize(s)))
            if overlap:
                best.append((overlap, s))
        best.sort(reverse=True)
        for _, s in best[:2]:
            if s not in picked:
                picked.append(s)
        if len(picked) >= 4:
            break
    if not picked:
        picked = [" ".join(hits[0][1].text.split())[:400]] if hits else []
    return " ".join(picked[:4])


EXTRACT = (
    "Read the passages and list the atomic facts that help answer the question. "
    "One fact per item, under 20 words, no commentary. Include the passage number as n. "
    "Include facts about what the part is, what it does, how it works, how it fails, the symptom a driver "
    "notices, and what repair involves, when the passages cover them. Up to 14 facts.\n"
    'Return JSON only: {"facts": [{"text": "...", "n": 1}, ...]}'
)

SYSTEM_COMPOSE = (
    "Write the answer from these facts, in plain English.\n"
    "The first sentence must state what the system as a whole does, drawn from passage 1. "
    "Then add 3 to 5 short sentences from the other facts that show the parts doing the work.\n"
    "Rules: 4 to 6 short sentences. Put the citation [n] of the fact after its sentence. "
    "No preamble, no summary. Add nothing that is not in the facts. "
    "Write in your own words: never copy more than eight consecutive words from a passage."
)

COMPOSE = (
    "Write the answer from these facts, in plain English.\n"
    "Rules: 4 to 6 short sentences. One fact per sentence. Use every fact that answers the question. "
    "Put the citation [n] just before the full stop. Add nothing that is not in the facts. "
    "Write in your own words: never copy more than eight consecutive words from a passage. "
    "No preamble. If a whole area is missing, add one short closing sentence naming it."
)


def _chat(messages: list[dict], max_tokens: int = 700, temperature: float = 0.0) -> str:
    base, key, model = credential()  # type: ignore[misc]
    body = json.dumps({"model": model, "temperature": temperature, "max_tokens": max_tokens,
                       "messages": messages}).encode()
    req = requests.post(f"{base.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                        data=body, timeout=45)
    if req.status_code != 200:
        raise RuntimeError("http %s" % req.status_code)
    return (req.json().get("choices") or [{}])[0].get("message", {}).get("content", "").strip()


def _facts(question: str, passages_block: str) -> list[dict]:
    raw = _chat([
        {"role": "system", "content": EXTRACT},
        {"role": "user", "content": f"Passages:\n{passages_block}\n\nQuestion: {question}"},
    ], max_tokens=700, temperature=0.1)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    out = []
    for f in data.get("facts") or []:
        if isinstance(f, dict) and f.get("text"):
            out.append({"text": str(f["text"]).strip(), "n": f.get("n")})
    return out[:16]


RERANK = (
    "You rank library passages for a car question. Keep only passages that would help answer it. "
    "Return the ids best first.\n"
    'Return JSON only: {"order": [<ids>]}'
)


def rerank(question: str, hits: list[tuple[float, Chunk]], k: int) -> list[tuple[float, Chunk]]:
    """Cross-encoder substitute: one cheap model call over the candidate list."""
    if len(hits) <= k or not credential():
        return hits[:k]
    listing = "\n".join("%d. %s — %s" % (i, c.title[:80], " ".join(c.text.split())[:200])
                        for i, (_, c) in enumerate(hits))
    try:
        raw = _chat([{"role": "system", "content": RERANK},
                     {"role": "user", "content": f"Question: {question}\n\nCandidates:\n{listing}"}],
                    max_tokens=220, temperature=0)
        m = re.search(r"\{.*\}", raw, re.S)
        order = json.loads(m.group(0)).get("order") if m else None
        if not order:
            return hits[:k]
        picked = []
        for i in order:
            if isinstance(i, int) and 0 <= i < len(hits):
                picked.append(hits[i])
        for h in hits:
            if h not in picked:
                picked.append(h)
        return picked[:k]
    except Exception:
        return hits[:k]


def longest_run(answer: str, text: str) -> int:
    a = re.findall(r"[a-z0-9]+", answer.lower())
    b = re.findall(r"[a-z0-9]+", text.lower())
    if not a or not b:
        return 0
    best, prev = 0, [0] * (len(b) + 1)
    pos: Dict[str, list[int]] = {}
    for j, w in enumerate(b):
        pos.setdefault(w, []).append(j)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in pos.get(a[i - 1], []):
            cur[j + 1] = prev[j] + 1
            if cur[j + 1] > best:
                best = cur[j + 1]
        prev = cur
    return best


MAX_COPY = 11


def paraphrase(question: str, answer: str, passages: str) -> str:
    """Rewrite an answer that leans on the source wording, keeping every fact and citation."""
    return _chat([
        {"role": "system", "content":
            "Rewrite the answer in your own words. Keep every fact and every citation exactly as it is. "
            "Do not reuse more than eight consecutive words from the passages. Same length, same structure."},
        {"role": "user", "content": f"Question: {question}\n\nPassages:\n{passages[:4000]}\n\nAnswer:\n{answer}"},
    ], max_tokens=700, temperature=0)


def facets_missing(question: str, answer: str) -> list[str]:
    """Cheap check: does a failure question actually get symptoms and repair."""
    q = question.lower()
    a = answer.lower()
    missing = []
    if re.search(r"\b(fail|fails|failed|failure|break|worn|goes wrong)\b", q):
        if not re.search(r"\b(fail|worn|wear|crack|leak|broke|break|damage|seiz|slip|jam|clog)\b", a):
            missing.append("how it fails")
        if not re.search(r"\b(notice|noise|smell|light|rough|vibrat|overheat|loss of|smoke|hard to)\b", a):
            missing.append("the symptom a driver notices")
        if not re.search(r"\b(replace|repair|rebuild|service|regrind|renew|reseal|re-?machine)\b", a):
            missing.append("what the repair involves")
    return missing


def generate(question: str, hits: list[tuple[float, Chunk]], focus_first: bool = False) -> tuple[str, str]:
    cred = credential()
    passages = "\n\n".join(
        f"[{n}] {c.title}" + (f" — {c.heading}" if c.heading and c.heading != "(lead)" else "") + f"\n{c.text[:1200]}"
        for n, (_, c) in enumerate(hits, 1)
    )
    if cred:
        base, key, model = cred
        try:
            facts = _facts(question, passages)
            if facts:
                listing = "\n".join("- %s [%s]" % (f["text"], f["n"] or 1) for f in facts)
                text = _chat([
                    {"role": "system", "content": SYSTEM_COMPOSE if focus_first else COMPOSE},
                    {"role": "user", "content": f"Question: {question}\n\nFacts:\n{listing}"},
                ], max_tokens=700, temperature=0)
                if text and len(text) > 60:
                    # borrowing guard: rewrite once if the answer lifts source wording
                    worst = max((longest_run(text, c.text) for _, c in hits), default=0)
                    if worst > MAX_COPY:
                        try:
                            rewrite = paraphrase(question, text, passages)
                            if rewrite and len(rewrite) > 60 and max(
                                    (longest_run(rewrite, c.text) for _, c in hits), default=0) < worst:
                                text = rewrite
                        except Exception:
                            pass
                    lack = facets_missing(question, text)
                    if lack:
                        # Second pass: search again for the missing facets, then recompose.
                        extra_hits = index().search(f"{question} {' '.join(lack)}", 6)
                        seen = {c.i for _, c in hits}
                        extra = [(sc, c) for sc, c in extra_hits if c.i not in seen][:4]
                        if extra:
                            merged = hits + extra
                            block = "\n\n".join(
                                "[%d] %s\n%s" % (n, c.title, " ".join(c.text.split())[:1200])
                                for n, (_, c) in enumerate(merged, 1))
                            more = _facts(question + " Include how it fails, the symptom and the repair.", block)
                            if more:
                                allfacts = facts + [f for f in more if f["text"] not in {x["text"] for x in facts}]
                                listing2 = "\n".join("- %s [%s]" % (f["text"], f["n"] or 1) for f in allfacts[:22])
                                text2 = _chat([
                                    {"role": "system", "content": COMPOSE},
                                    {"role": "user", "content": f"Question: {question}\n\nFacts:\n{listing2}"},
                                ], max_tokens=800, temperature=0)
                                if text2 and len(facets_missing(question, text2)) < len(lack):
                                    text = text2
                    return text, f"llm+facts:{model}"
        except Exception:
            pass
        try:
            r = requests.post(
                f"{base.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "max_tokens": 560,
                    "messages": [
                        {"role": "system", "content": SYS},
                        {"role": "user", "content": f"Passages:\n{passages}\n\nQuestion: {question}"},
                    ],
                },
                timeout=30,
            )
            if r.status_code == 200:
                data = r.json()
                text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
                if text:
                    return text, f"llm:{model}"
        except Exception:
            pass
    return extractive(question, hits), "extractive"


app = FastAPI(title="Car RAG")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Ask(BaseModel):
    question: str
    k: int = 6
    system: Optional[str] = None


@app.get("/api/health")
def health():
    idx = index()
    return {"chunks": idx.N, "credential": bool(credential())}


@app.post("/api/ask")
def ask(body: Ask):
    t0 = time.time()
    idx = index()
    q = body.question.strip()
    if not q:
        return {"answer": "Ask a question about the car.", "mode": "none", "passages": []}
    hits = rerank(q, idx.search(q, max(24, body.k * 3)), body.k)
    target = body.system or detect(q)
    focus_first = False
    if target:
        panel = idx.authored_for(target)
        if panel is not None:
            focus_first = (panel.cid or "").startswith("authored-system-")
            hits = [((hits[0][0] * 1.05) if hits else 1.0, panel)] + [h for h in hits if h[1].i != panel.i]
    if body.system:
        boosted = [h for h in hits if h[1].system == body.system]
        hits = boosted + [h for h in hits if h[1].system != body.system]
    answer, mode = generate(q, hits, focus_first=focus_first)
    return {
        "answer": answer,
        "mode": mode,
        "ms": int((time.time() - t0) * 1000),
        "passages": compose_passages(hits),
    }


if __name__ == "__main__":
    import uvicorn

    print(f"index: {index().N} chunks | credential: {bool(credential())}")
    uvicorn.run(app, host="127.0.0.1", port=8788, log_level="warning")
