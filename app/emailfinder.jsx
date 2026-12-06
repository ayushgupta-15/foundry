'use client'
import {useState} from 'react'
import {api} from './lib'

export default function EmailFinder({sid, idx}) {
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const go = async () => {
    setBusy(true); setErr('')
    try { setRes(await api(`email-find/${sid}/${idx}`, 'POST')) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="finder">
      <button className="link" onClick={go} disabled={busy}>{busy ? 'Checking domain…' : 'Find email'}</button>
      {err && <p className="note bad small">{err}</p>}
      {res && (
        <div className="found">
          <p className="small"><span className="mono">{res.domain}</span> —{' '}
            {res.mx.ok ? `receives mail (${res.mx.provider})` : 'no mail servers: do not use'}</p>
          <ul>
            {res.candidates.slice(0, 5).map(c => (
              <li key={c.email}><span className="mono">{c.email}</span>
                <span className="muted small"> {c.smtp ? c.confidence : `pattern prior ${Math.round(c.prior * 100)}%`}</span></li>
            ))}
          </ul>
          {res.notes.map(n => <p key={n} className="muted small">{n}</p>)}
          <p className="muted small">These are guesses, not confirmed addresses. Status: {res.smtp === 'run' ? 'mailbox-checked' : 'unverified'}.</p>
        </div>
      )}
    </div>
  )
}
