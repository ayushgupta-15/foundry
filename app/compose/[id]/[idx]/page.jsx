'use client'
import Link from 'next/link'
import {useParams} from 'next/navigation'
import {useEffect, useState} from 'react'
import {api} from '../../../lib'
import {Avatar, Logo, KIND} from '../../../ui'

export default function Compose() {
  const {id, idx} = useParams()
  const [p, setP] = useState(null)
  const [row, setRow] = useState(null)
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [flags, setFlags] = useState([])
  const [inbox, setInbox] = useState(null)

  const load = r => { setRow(r); setSubject(r.subject); setBody(r.body) }
  useEffect(() => {
    api(`person/${id}/${idx}`).then(setP).catch(e => setError(e.message))
    api(`outreach/${id}/${idx}/draft`, 'POST').then(load).catch(e => setError(e.message))
  }, [id, idx])
  useEffect(() => {
    if (!row) return
    const h = setTimeout(() => api(`outreach/${id}/${idx}/check`, 'POST', {subject, body}).then(r => setFlags(r.flags)).catch(() => {}), 400)
    return () => clearTimeout(h)
  }, [subject, body, row, id, idx])
  useEffect(() => { api(`outreach/${id}/${idx}/inbox`).then(setInbox).catch(() => {}) }, [id, idx, row?.status])

  const locked = row && row.status !== 'Draft'
  const act = fn => async () => {
    setBusy(true); setError(''); setMsg('')
    try { setMsg(await fn()) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const save = act(async () => { await api(`outreach/${id}/${idx}`, 'PUT', {subject, body}); return 'Saved.' })
  const regen = act(async () => {
    if (!confirm('Replace your edits with a fresh draft?')) return ''
    load(await api(`outreach/${id}/${idx}/draft?regenerate=true`, 'POST')); return 'New draft generated.'
  })
  const send = act(async () => {
    const r = await api(`outreach/${id}/${idx}/test-send`, 'POST', {subject, body})
    setRow(x => ({...x, status: r.status}))
    return r.status === 'Test sent' ? 'Sent to your test inbox.' : 'Saved as a local preview. See “Your test inbox” below.'
  })

  const b = p?.background
  const words = body.trim() ? body.trim().split(/\s+/).length : 0
  return (
    <div className="page">
      <Link href={p ? `/person/${id}/${idx}` : '/matches'} className="back">← {p?.name || 'Back'}</Link>
      <p className="kicker">Step 3 · Review and send</p>
      <h1>{p ? `Email to ${p.name}` : 'Email'}</h1>
      {error && <p className="note bad" role="alert">{error}</p>}
      {row && (
        <div className="compose">
          <section className="card mail">
            {row.hook && (
              <p className="hook"><b>Why it opens this way · </b>{row.hook.text}
                {row.hook.evidence && <q className="evidence">{row.hook.evidence}</q>}</p>
            )}
            <label className="field">To
              <input value={`${p?.name} · ${p?.company.name} (test sends go to your own inbox only)`} readOnly />
            </label>
            <label className="field">Subject
              <input value={subject} onChange={e => setSubject(e.target.value)} readOnly={locked} maxLength={200} />
            </label>
            <label className="field">Message <span className="muted small">{words} words · aim for under 120</span>
              <textarea rows={13} value={body} onChange={e => setBody(e.target.value)} readOnly={locked} />
            </label>
            <div className="notes">
              {flags.length > 0 && !locked && (
                <div className="note bad" role="status">
                  <b>Not found in your profile or their public record:</b>
                  <ul className="plain small">{flags.map(f => <li key={f.text}><b>{f.text}</b> <span className="muted">{f.context}</span></li>)}</ul>
                  Keep it only if it is true and you can back it up.
                </div>
              )}
              {flags.length === 0 && !locked && <p className="muted small">✓ Every name and number here comes from your profile or their public record.</p>}
              {msg && <p className="note" role="status">{msg}</p>}
              {locked && <p className="note">Status: <b>{row.status}</b>. This message is locked; update it in Outreach.</p>}
            </div>
            <div className="foot">
              {!locked ? <>
                <button className="btn solid" onClick={send} disabled={busy}>Send test to myself</button>
                <button className="btn" onClick={save} disabled={busy}>Save draft</button>
                <button className="link" onClick={regen} disabled={busy}>Regenerate</button>
              </> : <Link className="btn solid" href="/tracker">Track it →</Link>}
              <span className="muted small" style={{marginLeft: 'auto'}}>Drafted by {row.method}</span>
            </div>
          </section>

          {p && (
            <aside className="card sidecard" aria-label={`About ${p.name}`}>
              <div className="pp-head">
                <Avatar name={p.name} size={48} />
                <div><h2 style={{margin: 0}}><Link href={`/person/${id}/${idx}`}>{p.name}</Link></h2>
                  <span className="muted small">{p.title} · {p.company.name}</span></div>
              </div>
              {p.match && <p style={{margin: '12px 0 0'}}>{p.match.reasons.filter(r => r.kind !== 'company' && r.kind !== 'hiring').slice(0, 3).map((r, n) =>
                <span key={n} className={'conn' + (r.kind !== 'topic' ? ' hot' : '')} style={{marginRight: 6}}>{r.data?.term || r.data?.mine || r.data?.name || KIND[r.kind]}</span>)}</p>}

              <h3>Background</h3>
              {b?.has_bio ? (
                <>
                  {!!b.schools.length && <p className="small"><b>Studied</b> {b.schools.map(s => s.name).join(', ')}</p>}
                  <ul className="tl">
                    {b.employers.map(e => <li key={e.name}>Worked at <b>{e.name}</b></li>)}
                    {b.ventures.map(v => <li key={v.name}>Also founded <b>{v.name}</b></li>)}
                    {b.years && <li>{b.years.n}+ years of experience</li>}
                    {!b.employers.length && !b.ventures.length && !b.years && <li className="muted">{p.bio.slice(0, 160)}{p.bio.length > 160 ? '…' : ''}</li>}
                  </ul>
                </>
              ) : <p className="muted small">No public bio on record.</p>}

              <h3>{p.company.name}</h3>
              <p className="small" style={{display: 'flex', gap: 10}}><Logo name={p.company.name} /><span>{p.company.one_liner}</span></p>
              <p className="small muted">{[p.company.batch, p.company.location, p.company.hiring ? 'Hiring now' : null].filter(Boolean).join(' · ')}</p>
              <p className="small muted">Every claim in the email must trace to your <Link href="/">profile</Link> or this panel.</p>
            </aside>
          )}
        </div>
      )}
      {inbox && (
        <section className="card inbox">
          <h2 style={{marginTop: 0}}>Your test inbox</h2>
          <p className="muted small">What the test send produced. It went only to your own address, never to {p?.name}.</p>
          <dl className="facts">
            <div className="factrow"><dt>To</dt><dd>{inbox.to}</dd></div>
            <div className="factrow"><dt>From</dt><dd>{inbox.from}</dd></div>
            <div className="factrow"><dt>Subject</dt><dd>{inbox.subject}</dd></div>
          </dl>
          <pre className="mailbody">{inbox.body}</pre>
          <p className="muted small">{inbox.delivered ? 'Delivered via SMTP.' : 'Not delivered by SMTP (no SMTP settings): this is a local copy.'}</p>
        </section>
      )}
    </div>
  )
}
