'use client'
import Link from 'next/link'
import {useState} from 'react'
import {api, useLoad, STATUS_TONE} from '../lib'
import {Avatar} from '../ui'

const COLUMNS = [
  ['Not sent yet', ['Draft', 'Local preview', 'Test sent'], 'Write, review and send these yourself.'],
  ['Contacted', ['Contacted', 'Follow-up due'], 'Waiting for a reply.'],
  ['Responded', ['Replied', 'Meeting booked'], 'They answered.'],
  ['Closed', ['Not interested', 'Closed'], 'Nothing more to do.'],
]
const NEXT = ['Contacted', 'Replied', 'Meeting booked', 'Not interested', 'Follow-up due', 'Closed']

function Update({r, onDone, setErr}) {
  const [status, setStatus] = useState(r.status === 'Contacted' ? 'Replied' : 'Contacted')
  const [note, setNote] = useState('')
  const [date, setDate] = useState('')
  const go = async e => {
    e.preventDefault(); setErr('')
    try { await api(`outreach/${r.startup_id}/${r.founder_idx}/status`, 'PUT', {status, note, follow_up: date}); onDone() }
    catch (x) { setErr(x.message) }
  }
  return (
    <form onSubmit={go}>
      <select value={status} onChange={e => setStatus(e.target.value)} aria-label="New status">{NEXT.map(s => <option key={s}>{s}</option>)}</select>
      <input value={note} maxLength={500} onChange={e => setNote(e.target.value)} placeholder="What happened? e.g. asked for my CV" aria-label="Note" />
      <label className="small muted">Follow up on <input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
      <button className="btn small solid">Save update</button>
    </form>
  )
}

function Card({r, reload, setErr}) {
  const [open, setOpen] = useState(false)
  const unsent = ['Draft', 'Local preview', 'Test sent'].includes(r.status)
  return (
    <article className={'kcard' + (r.overdue ? ' overdue' : '')}>
      <div className="top"><Avatar name={r.founder} size={32} />
        <div><b><Link href={`/person/${r.startup_id}/${r.founder_idx}`}>{r.founder}</Link></b>
          <span className="sub">{r.title} · <Link href={`/startup/${r.startup_id}`}>{r.company}</Link></span></div></div>
      <div className="meta2">
        <span className={`pill ${r.overdue ? 'bad' : STATUS_TONE[r.status]}`}>{r.overdue ? 'Follow up now' : r.status}</span>
        <span>{r.follow_up && !r.overdue ? `Follow up ${r.follow_up}` : r.days_since ? `${r.days_since}d ago` : 'Today'}</span>
      </div>
      <div className="acts">
        <Link className="link small" href={`/compose/${r.startup_id}/${r.founder_idx}`}>{unsent ? 'Open email' : 'View email'}</Link>
        <button className="link small" onClick={() => setOpen(!open)}>{open ? 'Hide' : unsent ? 'History' : 'Update'}</button>
      </div>
      {open && (
        <>
          {!unsent && <Update r={r} setErr={setErr} onDone={() => { setOpen(false); reload() }} />}
          <ul className="timeline">{[...r.events].reverse().map((e, i) => <li key={i}><span className="mono">{e.at.slice(0, 16).replace('T', ' ')}</span>{e.text}</li>)}</ul>
        </>
      )}
    </article>
  )
}

export default function Tracker() {
  const {data: rows, error, reload} = useLoad('outreach')
  const [err, setErr] = useState('')
  const due = (rows || []).filter(r => r.overdue).length
  return (
    <div className="page">
      <p className="kicker">Step 3 · Track outreach</p>
      <h1>Who you’ve contacted, and what happened</h1>
      <p className="lede">Foundry never emails founders for you. After you send a message yourself, mark it <b>Contacted</b>, then log any reply. Anything waiting more than five days is flagged.
        {due > 0 && <b className="bad-text"> {due} follow-up{due > 1 ? 's' : ''} due now.</b>}</p>
      {(error || err) && <p className="note bad" role="alert">{error || err}</p>}
      {rows && !rows.length && (
        <div className="card empty"><h2 style={{marginTop: 0}}>Nothing here yet</h2>
          <p className="muted">Pick someone from the ranked list and write your first email.</p><Link className="btn solid" href="/matches">Find people</Link></div>
      )}
      {!!rows?.length && (
        <div className="board">
          {COLUMNS.map(([title, statuses, hint]) => {
            const items = rows.filter(r => statuses.includes(r.status))
            return (
              <section key={title} className={'bcol' + (items.some(r => r.overdue) ? ' alert' : '')} aria-label={title}>
                <header>{title}<span>{items.length}</span></header>
                {!items.length && <p className="muted small" style={{padding: '4px'}}>{hint}</p>}
                {items.map(r => <Card key={r.id} r={r} reload={reload} setErr={setErr} />)}
              </section>
            )
          })}
        </div>
      )}
    </div>
  )
}
