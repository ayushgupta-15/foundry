'use client'
import Link from 'next/link'
import {useParams} from 'next/navigation'
import {useState} from 'react'
import {api, useLoad, STATUS_TONE} from '../../../lib'
import EmailFinder from '../../../emailfinder'
import {Avatar, Logo} from '../../../ui'

import {KIND} from '../../../ui'

function Facts({label, items}) {
  if (!items.length) return null
  return (
    <div className="factrow">
      <dt>{label}</dt>
      <dd>{items.map(i => <span key={i.name} className="fact" title={i.evidence}>{i.name}</span>)}</dd>
    </div>
  )
}

export default function Person() {
  const {id, idx} = useParams()
  const {data: p, error, reload} = useLoad(`person/${id}/${idx}`)
  const [vErr, setVErr] = useState('')
  const toggleVerified = async undo => { setVErr(''); try { await api(`person/${id}/${idx}/verify?undo=${undo}`, 'PUT'); reload() } catch (e) { setVErr(e.message) } }
  if (error) return <div className="page narrow"><p className="note bad">{error}</p></div>
  if (!p) return <div className="page narrow"><p className="muted">Loading…</p></div>
  const b = p.background, c = p.company
  const facts = [b.years && {name: `${b.years.n}+ years of experience`, evidence: b.years.evidence}].filter(Boolean)
  const nothing = !b.schools.length && !b.employers.length && !b.ventures.length && !facts.length

  return (
    <div className="page">
      <Link href="/matches" className="back">← All people</Link>
      <header className="phead">
        <Avatar name={p.name} size={72} />
        <div>
          <h1>{p.name}</h1>
          <p className="lede tight">{p.title} at <Link href={`/startup/${c.id}`}>{c.name}</Link></p>
          <p className="small links">
            {p.linkedin && <a href={p.linkedin} target="_blank" rel="noreferrer">LinkedIn</a>}
            {p.twitter && <a href={p.twitter} target="_blank" rel="noreferrer">Twitter</a>}
            {b.confirmed_on_site && <a href={b.confirmed_on_site} target="_blank" rel="noreferrer" className="ok">Named on {c.name}’s own site ↗</a>}
          </p>
        </div>
        {p.match && <div className="bigscore"><b>{p.match.pct}</b><span>match</span></div>}
      </header>

      <div className="cols">
        <section>
          {p.match && (
            <>
              <h2>Why you two</h2>
              <ul className="reasons">
                {p.match.reasons.map((r, n) => (
                  <li key={n} className={'k-' + r.kind}><span className="tag">{KIND[r.kind]}</span> {r.text}
                    {r.evidence && <q className="evidence">{r.evidence}</q>}</li>
                ))}
              </ul>
            </>
          )}

          <h2>Background</h2>
          {!b.has_bio && (
            <p className="note">No public bio on record for {p.name.split(' ')[0]}, so there is nothing reliable to show here yet.
              {p.linkedin ? <> Their <a href={p.linkedin} target="_blank" rel="noreferrer">LinkedIn</a> is the best place to read more.</> : null}</p>
          )}
          {b.has_bio && (
            <>
              {nothing
                ? <p className="muted small">No schools, past employers or ventures are named in the bio. Their own words are below.</p>
                : <dl className="facts">
                    <Facts label="Education" items={b.schools} />
                    <Facts label="Past employers" items={b.employers} />
                    <Facts label="Also founded" items={b.ventures} />
                    <Facts label="Experience" items={facts} />
                    {!!b.topics.length && <div className="factrow"><dt>Works on</dt><dd>{b.topics.map(t => <span key={t} className="fact plain">{t}</span>)}</dd></div>}
                  </dl>}
              <p className="muted small">Hover a fact to see the sentence it came from.</p>
              <h2>In their words</h2>
              {Object.entries(b.sections).map(([head, lines]) => (
                <div key={head} className="bio-group">
                  <h3>{head}</h3>
                  {lines.map((l, i) => <p key={i} className="prose">{l}</p>)}
                </div>
              ))}
              <p className="muted small">Source: {b.source_url ? <a href={b.source_url} target="_blank" rel="noreferrer">{b.source}</a> : b.source}
                {b.extra_source_url && <> · <a href={b.extra_source_url} target="_blank" rel="noreferrer">team page</a></>}
                {b.source === 'Wikipedia' && ' (CC BY-SA). First sentence only; check the article before relying on it.'}</p>
            </>
          )}
        </section>

        <section>
          <div className="card">
            <div className="split"><h2 className="flush" style={{display: 'flex', gap: 10, alignItems: 'center'}}><Logo name={c.name} />{c.name}</h2>
              {p.outreach_status && <span className={`pill ${STATUS_TONE[p.outreach_status]}`}>{p.outreach_status}</span>}</div>
            <p className="prose">{c.one_liner}</p>
            <p className="small muted">{[c.batch, c.location, c.team_size && `${c.team_size} people`, c.hiring ? 'Hiring now' : null].filter(Boolean).join(' · ')}</p>
            <p className="chips">{c.tags.map(t => <span key={t}>{t}</span>)}</p>
            <ul className="plain small">{c.why_work_here.map(w => <li key={w}>{w}</li>)}</ul>
            <p className="small"><a href={c.website} target="_blank" rel="noreferrer">Website</a>{' · '}
              <a href={c.source_url} target="_blank" rel="noreferrer">Source</a></p>
          </div>

          <div className="card">
            <div className="split"><h2 className="flush">Is this person real?</h2>
              <span className={`pill ${p.verification.level === 'confirmed' ? 'good' : 'idle'}`}>{p.verification.level === 'confirmed' ? '✓ Confirmed' : p.verification.level === 'listed' ? 'Listed' : 'Unverified'}</span></div>
            <ul className="plain small">
              {p.verification.sources.map(s => <li key={s.name}><a href={s.url} target="_blank" rel="noreferrer">{s.name}</a></li>)}
              {p.verification.manual && <li>You confirmed them yourself</li>}
              {!p.verification.sources.length && !p.verification.manual && <li className="muted">No source on record.</li>}
            </ul>
            {p.verification.level !== 'confirmed' && <p className="muted small">One source so far. Open their LinkedIn yourself, and if the name and company match, confirm them.</p>}
            <p className="small">
              {p.linkedin && <a href={p.linkedin} target="_blank" rel="noreferrer">Open LinkedIn ↗</a>}{' '}
              {p.verification.manual ? <button className="link small" onClick={() => toggleVerified(true)}>Undo my confirmation</button>
                : <button className="link small" onClick={() => toggleVerified(false)}>I checked, mark confirmed</button>}
            </p>
            {vErr && <p className="note bad">{vErr}</p>}
          </div>

          <div className="card actions">
            <Link className="btn solid" href={`/compose/${p.startup_id}/${p.idx}`}>{p.outreach_status ? 'Open email' : `Write email to ${p.name.split(' ')[0]}`}</Link>
            <EmailFinder sid={p.startup_id} idx={p.idx} />
          </div>

          {!!p.cofounders.length && (
            <div className="card">
              <h2 className="flush">Also at {c.name}</h2>
              <ul className="plain">
                {p.cofounders.map(x => <li key={x.idx}><Link href={`/person/${p.startup_id}/${x.idx}`}>{x.name}</Link> <span className="muted small">{x.title}</span></li>)}
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
