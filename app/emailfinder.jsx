'use client'
import {useState} from 'react'
import {api} from './lib'

const LABEL = {
  published: 'Published by the company',
  confirmed: 'Confirmed by a public key',
  likely: 'Likely',
  guess: 'Guess',
  unusable: 'Unusable',
}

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
      <button className="link" onClick={go} disabled={busy}>{busy ? 'Reading their public pages…' : 'Find email'}</button>
      {err && <p className="note bad small">{err}</p>}
      {res && (
        <div className="found">
          <p className="small"><span className="mono">{res.domain}</span> —{' '}
            {res.mx.ok ? `receives mail (${res.mx.provider})` : 'no mail servers: do not use'}</p>
          {res.best && (
            <p className="small"><span className="mono">{res.best}</span>{' '}
              <span className="muted">{LABEL[res.status]}</span></p>
          )}
          <p className="muted small">{res.why}.</p>
          {res.candidates.length > 1 && (
            <ul>
              {res.candidates.slice(0, 4).map(c => (
                <li key={c.email}><span className="mono">{c.email}</span>
                  <span className="muted small"> {c.smtp ? c.confidence : `pattern prior ${Math.round(c.prior * 100)}%`}{c.gravatar ? ' · public Gravatar' : ''}</span></li>
              ))}
            </ul>
          )}
          {res.notes.map(n => <p key={n} className="muted small">{n}</p>)}
          <p className="muted small">
            Read {res.pages_read.length} public page{res.pages_read.length === 1 ? '' : 's'} on their site.
            {res.status === 'guess' || res.status === 'likely' ? ' This is not a confirmed address.' : ''}
            {' '}Mailbox check: {res.smtp === 'run' ? 'run' : res.smtp === 'blocked' ? 'blocked on this network' : 'not run'}.
          </p>
        </div>
      )}
    </div>
  )
}
