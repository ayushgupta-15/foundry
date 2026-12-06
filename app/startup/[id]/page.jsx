'use client'
import Link from 'next/link'
import {useParams} from 'next/navigation'
import {useLoad, STATUS_TONE} from '../../lib'
import EmailFinder from '../../emailfinder'
import {Avatar, Logo} from '../../ui'

export default function Startup() {
  const {id} = useParams()
  const {data: s, error} = useLoad(`startups/${id}`)
  if (error) return <div className="page narrow"><p className="note bad">{error}</p></div>
  if (!s) return <div className="page narrow"><p className="muted">Loading…</p></div>
  return (
    <div className="page">
      <Link href="/matches" className="back">← All people</Link>
      <div className="split head">
        <div>
          <h1 style={{display: 'flex', gap: 14, alignItems: 'center'}}><Logo name={s.company} size={44} />{s.company}</h1>
          <p className="lede">{s.one_liner}</p>
        </div>
        {s.match && <div className="bigscore"><b>{s.match.match_pct}</b><span>match</span></div>}
      </div>
      <p className="facts small muted">
        {[s.batch, s.industry, s.location, s.team_size && `${s.team_size} people`, s.hiring ? 'Hiring' : null].filter(Boolean).join(' · ')}
        {' · '}<a href={s.website} target="_blank" rel="noreferrer">Website</a>
        {' · '}<a href={s.yc_url} target="_blank" rel="noreferrer">Source</a>
      </p>

      <div className="cols">
        <section>
          <h2>Why this fits you</h2>
          {s.match?.reasons.length ? <ul className="plain">{s.match.reasons.map(r => <li key={r}>{r}</li>)}</ul>
            : <p className="muted">No direct overlap with your profile. Add interests to improve this.</p>}
          <h2>Why we’d want to work here</h2>
          <ul className="plain">{s.why_work_here.map(r => <li key={r}>{r}</li>)}</ul>
          <h2>What they do</h2>
          <p className="prose">{s.description}</p>
          <p className="chips">{s.tags.map(t => <span key={t}>{t}</span>)}</p>
        </section>

        <section>
          <h2>Founders</h2>
          {s.founders.map(f => {
            const o = s.outreach[f.idx]
            return (
              <article className="person" key={f.idx}>
                <div className="split">
                  <div style={{display: 'flex', gap: 12}}><Avatar name={f.name} size={40} /><div><h3><Link href={`/person/${s.id}/${f.idx}`}>{f.name}</Link></h3><p className="muted small">{f.title}</p></div></div>
                  {o && <span className={`pill ${STATUS_TONE[o.status]}`}>{o.status}</span>}
                </div>
                {f.bio ? <p className="prose small">{f.bio}</p> : <p className="muted small">No public bio on record.</p>}
                <p className="small links">
                  {f.linkedin && <a href={f.linkedin} target="_blank" rel="noreferrer">LinkedIn</a>}
                  {f.twitter && <a href={f.twitter} target="_blank" rel="noreferrer">Twitter</a>}
                </p>
                <div className="row">
                  <Link className="btn solid" href={`/compose/${s.id}/${f.idx}`}>{o ? 'Open email' : 'Write email'}</Link>
                </div>
                <EmailFinder sid={s.id} idx={f.idx} />
              </article>
            )
          })}
        </section>
      </div>
    </div>
  )
}
