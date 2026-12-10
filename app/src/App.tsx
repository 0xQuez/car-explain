import { Component, useEffect, useState, type ReactNode } from 'react'
import Showroom from './Showroom'
import Chat from './Chat'
import kb from './data/kb.json'

class Boundary extends Component<{ children: ReactNode }, { err: string | null }> {
  state = { err: null as string | null }
  static getDerivedStateFromError(e: Error) { return { err: e.message } }
  componentDidCatch(e: Error) { console.error('[showroom]', e) }
  render() {
    if (this.state.err) return <div className="loading" style={{ padding: 40, textAlign: 'center' }}>Scene error: {this.state.err}</div>
    return this.props.children
  }
}

const SHORT: Record<string, string> = {
  'fuel-system': 'Fuel & Air', cooling: 'Cooling', transmission: 'Transmission',
  drivetrain: 'Drivetrain', suspension: 'Suspension', 'body-safety': 'Body & Safety',
  'wheels-tires': 'Wheels & Tyres', electrical: 'Electrical',
}

export default function App() {
  const [active, setActive] = useState<string | null>(null)
  const [mode, setMode] = useState<'showroom' | 'cockpit'>('showroom')
  const [hood, setHood] = useState(false)
  const [trunk, setTrunk] = useState(false)
  const [chat, setChat] = useState(false)
  const [part, setPart] = useState<string | null>(null)
  const system = kb.systems.find((s) => s.id === active) ?? null
  const chosen = system?.parts.find((p) => p.id === part) ?? null

  const open = (id: string | null) => { setPart(null); setActive(id) }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setPart(null); setActive(null); setMode('showroom') }
      if (e.key.toLowerCase() === 'c') setMode((m) => (m === 'cockpit' ? 'showroom' : 'cockpit'))
      if (e.key.toLowerCase() === 'h') setHood((v) => !v)
      if (e.key.toLowerCase() === 't') setTrunk((v) => !v)
      if (e.key === '/') { e.preventDefault(); setChat((v) => !v) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <div className="stage">
        <Boundary>
          <Showroom active={active} onSelect={open} panelOffset={!!system || chat}
            mode={mode} hood={hood} trunk={trunk} />
        </Boundary>
      </div>
      <div className="vignette" />

      <header className="topbar">
        <div className="brand">
          <strong>{kb.vehicle.name}</strong>
          <span>{kb.vehicle.chassis} · {kb.vehicle.engine}</span>
        </div>
        <div className="tools">
          <button data-on={hood} onClick={() => setHood((v) => !v)} title="Open the hood (H)">Hood</button>
          <button data-on={trunk} onClick={() => setTrunk((v) => !v)} title="Open the trunk (T)">Trunk</button>
          <button data-on={mode === 'cockpit'} onClick={() => setMode(mode === 'cockpit' ? 'showroom' : 'cockpit')}
            title="Sit in the car (C)">{mode === 'cockpit' ? 'Exit cockpit' : 'Cockpit'}</button>
          <button data-on={chat} onClick={() => setChat((v) => !v)} title="Ask questions (/)">Ask</button>
        </div>
      </header>

      <Chat open={chat} onClose={() => setChat(false)} system={active} />

      <nav className="rail" aria-label="Systems">
        {kb.systems.map((s) => (
          <button key={s.id} className="chip" aria-pressed={active === s.id}
            onClick={() => open(active === s.id ? null : s.id)}>
            {SHORT[s.id] ?? s.name}
          </button>
        ))}
      </nav>

      <aside className="panel" data-open={!!system} aria-hidden={!system}>
        {system && (
          <>
            <button className="panel-close" onClick={() => open(null)} aria-label="Close">×</button>
            {chosen ? (
              <>
                <button className="back" onClick={() => setPart(null)}>Back to {system.name}</button>
                <h2>{chosen.name}</h2>
                <p className="body">{chosen.text}</p>
                <ul className="sources">
                  {chosen.sources.slice(0, 3).map((s) => (
                    <li key={s.url}><a href={s.url} target="_blank" rel="noreferrer">{s.host}</a></li>
                  ))}
                </ul>
              </>
            ) : (
              <>
                <h2>{system.name}</h2>
                <p className="body">{system.overview}</p>
                <ul className="sources">
                  {system.sources.slice(0, 3).map((s) => (
                    <li key={s.url}><a href={s.url} target="_blank" rel="noreferrer">{s.host}</a></li>
                  ))}
                </ul>
                <div className="parts">
                  {system.parts.filter((p) => p.text).map((p) => (
                    <button key={p.id} aria-pressed={false} onClick={() => setPart(p.id)}>{p.name}</button>
                  ))}
                </div>
              </>
            )}
          </>
        )}
      </aside>
    </>
  )
}
