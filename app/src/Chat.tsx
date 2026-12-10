import { useEffect, useRef, useState } from 'react'

type Passage = { n: number; title: string; heading: string; url: string; publisher: string; system?: string; snippet?: string }
type Turn = { role: 'you' | 'car'; text: string; passages?: Passage[]; mode?: string; ms?: number }

const SUGGEST = [
  'Why does an engine need a flywheel?',
  'What does the brake booster do?',
  'How does a turbocharger make power?',
]

export default function Chat({ open, onClose, system }: { open: boolean; onClose: () => void; system: string | null }) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [turns, busy])

  const send = async (q: string) => {
    const question = q.trim()
    if (!question || busy) return
    setText('')
    setTurns((t) => [...t, { role: 'you', text: question }])
    setBusy(true)
    try {
      const r = await fetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, k: 6, system }),
      })
      if (!r.ok) throw new Error(`api ${r.status}`)
      const d = await r.json()
      setTurns((t) => [...t, { role: 'car', text: d.answer, passages: d.passages, mode: d.mode, ms: d.ms }])
    } catch {
      setTurns((t) => [...t, { role: 'car', text: import.meta.env.DEV
        ? 'The answer service is not running. Start it with: npm run api'
        : 'The answer service is unavailable right now. Please try again in a moment.' }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <aside className="chat" data-open={open} aria-hidden={!open}>
      <header>
        <span>Ask the car</span>
        <button onClick={onClose} aria-label="Close chat">×</button>
      </header>

      <div className="chat-log" ref={listRef}>
        {turns.length === 0 && (
          <div className="chat-empty">
            <p>Questions are answered from the library, with the passages shown.</p>
            {SUGGEST.map((s) => (
              <button key={s} onClick={() => send(s)}>{s}</button>
            ))}
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className={`turn ${t.role}`}>
            <p>{t.text}</p>
            {t.passages && t.passages.length > 0 && (
              <div className="cite">
                {t.passages.slice(0, 4).map((p) => (
                  <a key={p.n} href={p.url} target="_blank" rel="noreferrer" title={p.title}>
                    <b>{p.n}</b>{p.title.length > 34 ? `${p.title.slice(0, 32)}…` : p.title}
                  </a>
                ))}
              </div>
            )}
            {t.mode && (
              <span className="meta">
                {t.passages?.length ?? 0} passages · {t.ms ?? 0} ms · {t.mode.startsWith('llm') ? 'generated' : 'extracted'}
              </span>
            )}
          </div>
        ))}
        {busy && <div className="turn car thinking"><p>Searching the library…</p></div>}
      </div>

      <form onSubmit={(e) => { e.preventDefault(); send(text) }}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder={system ? `About ${system}…` : 'Ask about any system…'} />
        <button type="submit" disabled={busy || !text.trim()} aria-label="Send">↑</button>
      </form>
    </aside>
  )
}
