/* Serverless answer route for the deployed build.
 *
 * The local app talks to the FastAPI RAG service. On Vercel there is no such service,
 * so this function does the same two steps against the exported knowledge base:
 *   1. retrieve - score every authored panel against the question and keep the best two
 *   2. compose  - answer from those panels only, one fact per sentence, with [n] citations
 * If NOUS_API_KEY is present it composes with the model; otherwise it returns the
 * source sentences unchanged, so the route never breaks.
 */
const kb = require('../app/src/data/kb.json')

const STOP = new Set(('a an the is are was were be been being of to in on at for with from by as it its this that these those ' +
  'does do did how what why when where which who whom car cars vehicle work works working job jobs ' +
  'happen happens when fails fail failed failure role function').split(' '))

function tokens(s) {
  return (String(s).toLowerCase().match(/[a-z0-9]+/g) || []).filter((w) => w.length > 2 && !STOP.has(w))
}

function score(qt, text, weight) {
  const tt = new Set(tokens(text))
  let hit = 0
  for (const w of qt) if (tt.has(w)) hit++
  return hit * weight
}

function collect(question, systemId) {
  const qt = tokens(question)
  const rows = []
  for (const sys of kb.systems || []) {
    if (sys.overview) {
      rows.push({ kind: 'system', system: sys.id, title: `${sys.name} system`, text: sys.overview,
        sources: sys.sources || [], s: score(qt, sys.name, 3) + score(qt, sys.overview, 1) })
    }
    for (const p of sys.parts || []) {
      rows.push({ kind: 'part', system: sys.id, title: p.name, text: p.text, sources: p.sources || [],
        s: score(qt, p.name, 3) + score(qt, p.text, 1) })
    }
  }
  rows.sort((a, b) => b.s - a.s)
  const known = (kb.systems || []).some((sys) => sys.id === systemId)
  /* Same rule as server/rag.py: when the chat is focused on a system, its passages come first. */
  const scored = rows.filter((r) => r.s > 0)
  const ranked = known
    ? [...scored.filter((r) => r.system === systemId), ...scored.filter((r) => r.system !== systemId)]
    : scored
  if (!ranked.length && known) {
    const overview = rows.find((r) => r.kind === 'system' && r.system === systemId)
    return overview ? [overview] : []
  }
  const best = ranked[0]
  if (!best) return []
  const out = []
  if (best.kind === 'part') {
    const sys = rows.find((r) => r.kind === 'system' && r.system === best.system)
    if (sys) out.push(sys)
  }
  out.push(best)
  for (const r of ranked) {
    if (out.length >= 3) break
    if (!out.includes(r)) out.push(r)
  }
  return out
}

function sentences(t, n) {
  return (String(t).match(/[^.!?]+[.!?]/g) || [String(t)]).map((s) => s.trim()).filter(Boolean).slice(0, n)
}

async function compose(question, passages) {
  const key = process.env.NOUS_API_KEY
  const base = (process.env.NOUS_BASE_URL || 'https://inference-api.nousresearch.com/v1').replace(/\/$/, '')
  const model = process.env.NOUS_MODEL || 'deepseek/deepseek-v4.1-flash-1017'
  const facts = passages
    .flatMap((p, i) => sentences(p.text, 6).map((s) => ({ n: i + 1, s })))
    .slice(0, 16)
  if (!key) {
    return { answer: facts.slice(0, 5).map((f) => `${f.s} [${f.n}]`).join(' '), mode: 'extractive' }
  }
  const listing = facts.map((f) => `- ${f.s} [${f.n}]`).join('\n')
  const body = {
    model,
    temperature: 0,
    max_tokens: 700,
    messages: [
      { role: 'system', content:
        'Write the answer from these facts, in plain English. 4 to 6 short sentences, one fact per sentence. ' +
        'Put the citation [n] just before the full stop. Add nothing that is not in the facts. ' +
        'Write in your own words: never copy more than eight consecutive words from a passage. No preamble.' },
      { role: 'user', content: `Question: ${question}\n\nFacts:\n${listing}` },
    ],
  }
  const r = await fetch(`${base}/chat/completions`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`upstream ${r.status}`)
  const d = await r.json()
  const text = (d.choices && d.choices[0] && d.choices[0].message && d.choices[0].message.content || '').trim()
  if (!text) throw new Error('empty completion')
  return { answer: text, mode: `llm:${model}` }
}

module.exports = async function handler(req, res) {
  const t0 = Date.now()
  if (req.method !== 'POST') {
    res.status(405).json({ error: 'POST only' })
    return
  }
  let body = req.body
  if (typeof body === 'string') { try { body = JSON.parse(body) } catch { body = {} } }
  const question = String((body && body.question) || '').trim()
  if (!question) {
    res.status(400).json({ error: 'question required' })
    return
  }
  const systemId = typeof (body && body.system) === 'string' ? body.system : ''
  const found = collect(question, systemId)
  if (!found.length) {
    res.status(200).json({ answer: 'No part in the library matches that question.', mode: 'none', ms: Date.now() - t0, passages: [] })
    return
  }
  const passages = found.map((p, i) => ({
    n: i + 1,
    title: p.title,
    heading: '',
    url: (p.sources[0] && p.sources[0].url) || '',
    publisher: (p.sources[0] && p.sources[0].host) || '',
    system: p.system,
    snippet: String(p.text).slice(0, 900),
  }))
  try {
    const out = await compose(question, found)
    res.status(200).json({ answer: out.answer, mode: out.mode, ms: Date.now() - t0, passages })
  } catch (err) {
    res.status(200).json({
      answer: sentences(found[0].text, 5).map((s) => `${s} [1]`).join(' '),
      mode: 'extractive-fallback',
      ms: Date.now() - t0,
      passages,
    })
  }
}
