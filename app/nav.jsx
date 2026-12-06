'use client'
import Link from 'next/link'
import {usePathname} from 'next/navigation'
import {useEffect, useState} from 'react'
import {useLoad} from './lib'

const links = [['/', 'Background'], ['/matches', 'People'], ['/tracker', 'Outreach']]

export default function Nav() {
  const path = usePathname()
  const {data} = useLoad('state')
  const [dark, setDark] = useState(false)
  useEffect(() => { setDark(document.documentElement.dataset.theme === 'dark') }, [])
  const toggle = () => {
    const next = dark ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('theme', next) } catch {}
    setDark(!dark)
  }
  const active = href => href === '/' ? path === '/' : path.startsWith(href) ||
    (href === '/matches' && (path.startsWith('/startup') || path.startsWith('/compose') || path.startsWith('/person')))
  const total = data ? Object.values(data.counts).reduce((a, b) => a + b, 0) : 0
  return (
    <header className="nav">
      <Link href="/" className="brand"><span className="mark" aria-hidden="true"><i /><i /><i /></span>Foundry</Link>
      <nav aria-label="Main">
        {links.map(([href, label], n) => (
          <Link key={href} href={href} className={active(href) ? 'on' : ''} aria-current={active(href) ? 'page' : undefined}>
            <span className="step">{n + 1}</span>{label}
            {href === '/tracker' && total > 0 ? <em>{total}</em> : null}
            {href === '/tracker' && data?.due > 0 ? <em className="due" title="Follow-ups due">{data.due} due</em> : null}
          </Link>
        ))}
      </nav>
      <div className="meta" title={data?.llm.available ? `Local model ${data.llm.model} is rewriting drafts` : 'No local model running: drafts use the fact-based template'}>
        {data ? `${data.database.startups} startups · ${data.database.founders} founders` : ''}
      </div>
      <button className="iconbtn" onClick={toggle} aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'} title="Theme">{dark ? '☀' : '☾'}</button>
    </header>
  )
}
