'use client'
import Link from 'next/link'
import {useRouter, useSearchParams} from 'next/navigation'
import {Fragment, Suspense, useEffect, useRef, useState} from 'react'
import {useLoad, STATUS_TONE} from '../lib'
import {Avatar, Logo, Match, KIND} from '../ui'

// The one-glance "Connection" column: the strongest thing you share with this person.
function connection(p) {
  const r = p.reasons.find(x => ['school', 'employer', 'topic'].includes(x.kind))
  if (!r) return {text: 'Company fit', hot: false}
  const d = r.data || {}
  const text = r.kind === 'school' ? d.mine : r.kind === 'employer' ? d.name : d.term
  return {text: text || KIND[r.kind], hot: r.kind !== 'topic', label: KIND[r.kind]}
}

const STEP = 50

function People() {
  // list state lives in the URL, so Back from a profile returns to the same filters and list size
  const router = useRouter(), sp = useSearchParams()
  const q = sp.get('q') || '', hiring = sp.get('hiring') === '1', bioOnly = sp.get('bio') === '1', confirmed = sp.get('ok') === '1'
  const limit = Number(sp.get('n')) || STEP
  const [open, setOpen] = useState(null)
  const set = (patch, resetSize = true) => {
    const next = new URLSearchParams(sp.toString())
    for (const [k, v] of Object.entries({...patch, ...(resetSize ? {n: ''} : {})})) v ? next.set(k, v) : next.delete(k)
    router.replace('/matches' + (next.size ? '?' + next : ''), {scroll: false})
  }
  const {data, error} = useLoad(`people?limit=${limit}&hiring=${hiring}&bio_only=${bioOnly}&confirmed_only=${confirmed}&q=${encodeURIComponent(q)}`)

  const restored = useRef(false)
  const keep = () => sessionStorage.setItem('peopleScroll', JSON.stringify({q: location.search, y: window.scrollY}))
  useEffect(() => {
    if (data && !restored.current) {
      restored.current = true
      let saved = null
      try { saved = JSON.parse(sessionStorage.getItem('peopleScroll')) } catch {}
      sessionStorage.removeItem('peopleScroll')  // one-shot: only a Back from a profile restores, a fresh visit starts at the top
      if (saved && saved.q === location.search && saved.y) requestAnimationFrame(() => window.scrollTo(0, saved.y))
    }
  }, [data])

  if (error && /profile/i.test(error)) return (
    <div className="page narrow empty"><h1>Add your background first</h1>
      <p className="lede" style={{margin: '0 auto 20px'}}>People are ranked against your profile.</p><Link className="btn solid" href="/">Add background</Link></div>)

  return (
    <div className="page">
      <p className="kicker">Step 2 · Find the right people</p>
      <div className="split head">
        <h1>{data ? <>{data.total} people <span className="muted" style={{fontWeight: 400}}>ranked for you</span></> : 'Ranking…'}</h1>
      </div>
      <div className="toolbar">
        <input aria-label="Search people" placeholder="Search name, company or topic" value={q} onChange={e => set({q: e.target.value})} />
        <button className={'toggle' + (hiring ? ' on' : '')} aria-pressed={hiring} onClick={() => set({hiring: hiring ? '' : '1'})}>Hiring now</button>
        <button className={'toggle' + (bioOnly ? ' on' : '')} aria-pressed={bioOnly} onClick={() => set({bio: bioOnly ? '' : '1'})}>Has a public bio</button>
        <button className={'toggle' + (confirmed ? ' on' : '')} aria-pressed={confirmed} onClick={() => set({ok: confirmed ? '' : '1'})}
          title="Founders backed by two independent public sources, or confirmed by you">Confirmed only</button>
        <span className="muted small">Click a row to see why they ranked here.</span>
      </div>
      {error && !/profile/i.test(error) && <p className="note bad" role="alert">{error}</p>}
      <div className="tablewrap">
        <table className="tbl">
          <thead><tr><th>Rank</th><th>Person</th><th>Role</th><th>Company</th><th>Location</th><th>Connection</th><th>Match</th></tr></thead>
          <tbody>
            {data?.items.map((p, i) => {
              const c = connection(p), isOpen = open === p.id
              return (
                <Fragment key={p.id}>
                  <tr className={'row-main' + (isOpen ? ' open' : '')} onClick={() => setOpen(isOpen ? null : p.id)} aria-expanded={isOpen}>
                    <td className="rk">{i + 1}</td>
                    <td><div className="who"><Avatar name={p.name} />
                      <div><b>{p.name}{p.verification.level === 'confirmed' && <span className="vmark" title={`Confirmed: ${p.verification.manual ? 'by you' : p.verification.sources.map(s => s.name).join(' + ')}`}>✓</span>}</b><span>{p.outreach_status ? <span className={`pill ${STATUS_TONE[p.outreach_status]}`}>{p.outreach_status}</span> : p.has_bio ? 'Public bio' : 'No public bio'}</span></div></div></td>
                    <td>{p.title}</td>
                    <td><div className="co"><Logo name={p.company} /><span>{p.company}{p.hiring && <> <span className="pill good">Hiring</span></>}</span></div></td>
                    <td className="muted">{(p.location || '').split(',')[0] || '—'}</td>
                    <td><span className={'conn' + (c.hot ? ' hot' : '')} title={c.label}>{c.text}</span></td>
                    <td><Match pct={p.match_pct} /></td>
                  </tr>
                  {isOpen && (
                    <tr className="detail"><td colSpan={7}>
                      <ul className="reasons">
                        {p.reasons.slice(0, 4).map((r, n) => (
                          <li key={n} className={'k-' + r.kind}><span className="tag">{KIND[r.kind]}</span>{r.text}
                            {r.evidence && <q className="evidence">{r.evidence}</q>}</li>
                        ))}
                      </ul>
                      {!p.has_bio && <p className="small muted">No public bio, so this rank rests on their company only.</p>}
                      <div className="actions">
                        <Link className="btn solid small" onClick={keep} href={`/compose/${p.startup_id}/${p.idx}`}>Write email</Link>
                        <Link className="btn small" onClick={keep} href={`/person/${p.startup_id}/${p.idx}`}>Full profile</Link>
                      </div>
                    </td></tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
      {data && (
        <div className="row" style={{justifyContent: 'center', marginTop: 20}}>
          <span className="muted small">Showing {data.items.length} of {data.total}</span>
          {data.items.length < data.total && <>
            <button className="btn" onClick={() => set({n: String(limit + STEP)}, false)}>Show 50 more</button>
            <button className="link" onClick={() => set({n: String(data.total)}, false)}>Show all {data.total}</button>
          </>}
        </div>
      )}
    </div>
  )
}

export default function Page() { return <Suspense fallback={<div className="page"><p className="muted">Loading…</p></div>}><People /></Suspense> }
