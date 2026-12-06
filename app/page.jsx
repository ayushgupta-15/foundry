'use client'
import {useEffect, useRef, useState} from 'react'
import {useRouter} from 'next/navigation'
import {api} from './lib'

const SAMPLE = `Aarav Mehta
aarav@example.com | +91 98765 43210 | github.com/aaravm

Education
B.Tech Computer Science, IIT Roorkee, 2023 – 2027

Experience
Backend Intern at Acme Pay, Bengaluru (Jun 2025 – Aug 2025)
• Built UPI reconciliation APIs in Python and FastAPI
• Cut settlement mismatches by 40% with a nightly matching job

Projects
HireLens — Resume Screener [GitHub]
Python, FastAPI, PostgreSQL, Docker
• Built an LLM-powered resume screener using RAG for a campus hiring club

Skills
Languages: Python, SQL, TypeScript
Tools: FastAPI, React, PostgreSQL, Docker`

const STAGES = [['early', 'Early', 'under 30 people'], ['growth', 'Growth', '30–300'], ['scaled', 'Scaled', '300+'], ['any', 'No preference', '']]
const LOOKING = ['Internship', 'Full-time', 'Contract']
const blankAnswers = {looking_for: [], stage: 'any', location: '', goal: ''}

function Chips({items, onChange, placeholder}) {
  const [draft, setDraft] = useState('')
  const add = () => {
    const name = draft.trim()
    if (name && !items.some(i => i.name.toLowerCase() === name.toLowerCase()))
      onChange([...items, {name, source: 'stated', evidence: 'Added by you'}])
    setDraft('')
  }
  return (
    <div>
      <ul className="chiplist">
        {items.map((i, n) => (
          <li key={i.name + n} title={i.evidence ? `From: ${i.evidence}` : ''} className={i.source === 'inferred' ? 'inferred' : ''}>
            {i.name}{i.source === 'inferred' && <em>inferred</em>}
            <button type="button" aria-label={`Remove ${i.name}`} onClick={() => onChange(items.filter((_, k) => k !== n))}>×</button>
          </li>
        ))}
      </ul>
      <div className="row tight">
        <input aria-label={placeholder} placeholder={placeholder} value={draft} onChange={e => setDraft(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); add() } }} />
        <button type="button" className="btn small" onClick={add}>Add</button>
      </div>
    </div>
  )
}

function Block({title, hint, children}) {
  return <section className="block"><h2>{title}</h2>{hint && <p className="muted small hint">{hint}</p>}{children}</section>
}

function Input({label, value, onChange, wide}) {
  return <label className={'field slim' + (wide ? ' wide' : '')}>{label}<input value={value || ''} onChange={e => onChange(e.target.value)} /></label>
}

export default function Profile() {
  const router = useRouter()
  const fileRef = useRef()
  const [text, setText] = useState('')
  const [p, setP] = useState(null)
  const [answers, setAnswers] = useState(blankAnswers)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [over, setOver] = useState(false)

  const load = f => { setP(f); setAnswers({...blankAnswers, ...(f.answers || {})}) }
  useEffect(() => { api('state').then(s => s.profile?.roles && load(s.profile)).catch(() => {}) }, [])

  const run = async (label, fn) => {
    setBusy(label); setError('')
    try { await fn() } catch (e) { setError(e.message) } finally { setBusy('') }
  }
  const upload = file => run('Reading your CV…', async () => { const r = await api('resume', 'POST', file); setText(r.text); load(r.facts) })
  const extract = () => run('Extracting facts…', async () => load(await api('profile/extract', 'POST', {text})))
  const save = e => {
    e.preventDefault()
    run('Saving…', async () => {
      const {warnings, method, ...rest} = p
      await api('profile', 'PUT', {...rest, answers})
      router.push('/matches')
    })
  }
  const set = (k, v) => setP(s => ({...s, [k]: v}))
  const edit = (key, i, patch) => set(key, p[key].map((x, n) => n === i ? {...x, ...patch} : x))
  const drop = (key, i) => set(key, p[key].filter((_, n) => n !== i))
  const colleges = p?.education_items.map((e, i) => [e, i]).filter(([e]) => e.level !== 'school') || []
  const schools = p?.education_items.map((e, i) => [e, i]).filter(([e]) => e.level === 'school') || []

  return (
    <div className="page wideish">
      {p ? (
        <>
          <p className="kicker">Step 1 · Your background</p>
          <h1>Check what we read.</h1>
          <p className="lede">Correct anything wrong. Only what you confirm here can appear in an email.</p>
        </>
      ) : (
        <section className="hero">
          <p className="kicker">Step 1 · Your background</p>
          <h1>Hey, upload your resume.</h1>
          <p className="lede">Foundry reads it, finds the founders you have something in common with, and drafts a short email that only states true things.</p>
          <div className="stage">
            <label className={'drop' + (over ? ' over' : '')} onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
              onDrop={e => { e.preventDefault(); setOver(false); e.dataTransfer.files[0] && upload(e.dataTransfer.files[0]) }}>
              <span className="up" aria-hidden="true">⇪</span>
              <span><b>Drag and drop anywhere</b><span>or click to upload a PDF or text file</span></span>
              <input ref={fileRef} type="file" accept=".pdf,.txt,text/plain,application/pdf" hidden
                onChange={e => e.target.files[0] && upload(e.target.files[0])} />
            </label>
            <details className="paste"><summary className="small">Prefer to paste your CV or a few lines about you?</summary>
              <textarea rows={8} value={text} onChange={e => setText(e.target.value)} aria-label="Paste your CV" placeholder="Education, experience, projects, skills…" />
              <div className="row">
                <button className="btn solid" onClick={extract} disabled={!text.trim() || !!busy}>Extract my facts</button>
                <button className="link" onClick={() => setText(SAMPLE)}>Use a sample CV</button>
              </div>
            </details>
          </div>
          <div className="read-steps"><span><b>1</b>We read your CV</span><span><b>2</b>You correct it</span><span><b>3</b>We rank the people</span></div>
        </section>
      )}

      {busy && <p className="note" role="status">{busy}</p>}
      {error && <p className="note bad" role="alert">{error}</p>}

      {p && (
        <div className="editor">
        <form onSubmit={save}>
          <div className="split">
            <p className="muted small">Read by <b>{p.method || 'your earlier session'}</b>. Hover a skill or interest to see the CV line it came from.</p>
            <button type="button" className="link" onClick={() => { setP(null); setText('') }}>Start over</button>
          </div>
          {p.warnings?.map(w => <p key={w} className="note">{w}</p>)}

          <Block title="You">
            <div className="grid3">
              <Input label="Name" value={p.name} onChange={v => set('name', v)} />
              <Input label="Email (test sends go here)" value={p.email} onChange={v => set('email', v)} />
              <Input label="Phone" value={p.phone} onChange={v => set('phone', v)} />
            </div>
          </Block>

          <Block title={`Experience · ${p.roles.length}`} hint="Newest first. Past companies and roles the emails may mention.">
            {p.roles.map((r, i) => (
              <div className="entry" key={i}>
                <div className="grid3">
                  <Input label="Company" value={r.company} onChange={v => edit('roles', i, {company: v})} />
                  <Input label="Role" value={r.title} onChange={v => edit('roles', i, {title: v})} />
                  <Input label="Dates" value={r.dates} onChange={v => edit('roles', i, {dates: v, start: '', end: v.split(/[–-]/).pop().trim()})} />
                </div>
                <p className="small muted">{r.bullets?.length || 0} achievements captured{r.evidence ? ` · from “${r.evidence.slice(0, 70)}”` : ''}
                  <button type="button" className="link" onClick={() => drop('roles', i)}>Remove</button></p>
              </div>
            ))}
            <button type="button" className="btn small" onClick={() => set('roles', [...p.roles, {company: '', title: '', dates: '', start: '', end: '', bullets: [], evidence: 'Added by you'}])}>+ Add a role</button>
          </Block>

          <Block title="Education">
            {colleges.map(([e, i]) => (
              <div className="entry" key={i}>
                <div className="grid3">
                  <Input label="Institution" value={e.institution} onChange={v => edit('education_items', i, {institution: v})} />
                  <Input label="Degree" value={e.degree} onChange={v => edit('education_items', i, {degree: v})} />
                  <Input label="Field" value={e.field} onChange={v => edit('education_items', i, {field: v})} />
                  <Input label="Years" value={e.dates} onChange={v => edit('education_items', i, {dates: v})} />
                  <Input label="Grade" value={e.grade} onChange={v => edit('education_items', i, {grade: v})} />
                </div>
                <button type="button" className="link small" onClick={() => drop('education_items', i)}>Remove</button>
              </div>
            ))}
            {!colleges.length && <p className="muted small">None found.</p>}
            <button type="button" className="btn small" onClick={() => set('education_items', [...p.education_items, {institution: '', degree: '', field: '', dates: '', grade: '', level: 'college', evidence: 'Added by you'}])}>+ Add education</button>
            {!!schools.length && (
              <details className="muted small"><summary>School ({schools.length}) — not used in emails</summary>
                {schools.map(([e, i]) => <p key={i}>{e.institution} · {e.degree} · {e.dates} · {e.grade}</p>)}
              </details>
            )}
          </Block>

          {!!p.projects.length && (
            <Block title={`Projects · ${p.projects.length}`} hint="The tool picks the most relevant one for each founder.">
              {p.projects.map((pr, i) => (
                <div className="entry" key={i}>
                  <div className="grid2">
                    <Input label="Name" value={pr.name} onChange={v => edit('projects', i, {name: v})} />
                    <Input label="One line" value={pr.tagline} onChange={v => edit('projects', i, {tagline: v})} />
                  </div>
                  <p className="small muted">{pr.tech?.slice(0, 6).join(' · ')}
                    <button type="button" className="link" onClick={() => drop('projects', i)}>Remove</button></p>
                </div>
              ))}
            </Block>
          )}

          <Block title={`Skills · ${p.skills_items.length}`}>
            <Chips items={p.skills_items} onChange={v => set('skills_items', v)} placeholder="Add a skill" />
          </Block>

          <Block title="Interests" hint="This drives the ranking most. Remove any inferred one that isn’t you, and add what you actually care about.">
            <Chips items={p.interests_items} onChange={v => set('interests_items', v)} placeholder="Add an interest, e.g. fintech" />
          </Block>

          <Block title="A few answers" hint="What you want. Matches are ranked for this, not just your CV.">
            <fieldset className="plainset"><legend>Looking for</legend>
              <div className="row tight">
                {LOOKING.map(l => (
                  <label key={l} className="check pillcheck">
                    <input type="checkbox" checked={answers.looking_for.includes(l)}
                      onChange={e => setAnswers(a => ({...a, looking_for: e.target.checked ? [...a.looking_for, l] : a.looking_for.filter(x => x !== l)}))} /> {l}
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset className="plainset"><legend>Company stage</legend>
              <div className="row tight">
                {STAGES.map(([v, label, sub]) => (
                  <label key={v} className="check pillcheck">
                    <input type="radio" name="stage" checked={answers.stage === v} onChange={() => setAnswers(a => ({...a, stage: v}))} />
                    {label}{sub && <span className="muted small"> {sub}</span>}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="field">Where would you work? <span className="muted small">cities, comma separated; remote counts</span>
              <input value={answers.location} onChange={e => setAnswers(a => ({...a, location: e.target.value}))} placeholder="Bengaluru, Remote" />
            </label>
            <label className="field">In a sentence, what do you want to build or learn?
              <textarea rows={2} maxLength={400} value={answers.goal} onChange={e => setAnswers(a => ({...a, goal: e.target.value}))}
                placeholder="e.g. build AI products for hiring and careers" />
            </label>
          </Block>

          <button className="btn solid big" disabled={!!busy || !p.name}>Find my people →</button>
        </form>
        <aside className="card readpanel" aria-label="What Foundry read">
          <h2>What Foundry read</h2>
          <p className="muted small">Updates as you edit. This is everything an email may use about you.</p>
          <dl>
            {[
              ['Name', p.name],
              ['School', colleges[0] && [colleges[0][0].institution, colleges[0][0].degree].filter(Boolean).join(' · ')],
              ['Latest role', p.roles[0] && [p.roles[0].title, p.roles[0].company].filter(Boolean).join(' at ')],
              ['Projects', p.projects.length ? p.projects.slice(0, 3).map(x => x.name).join(', ') : ''],
              ['Skills', p.skills_items.slice(0, 6).map(x => x.name).join(', ') + (p.skills_items.length > 6 ? ` +${p.skills_items.length - 6}` : '')],
              ['Interests', p.interests_items.map(x => x.name).join(', ')],
              ['Looking for', answers.looking_for.join(', ')],
              ['Goal', answers.goal],
            ].map(([k, v]) => <div className="readrow" key={k}><dt>{k}</dt><dd>{v || <span className="muted">—</span>}</dd></div>)}
          </dl>
        </aside>
        </div>
      )}
    </div>
  )
}
