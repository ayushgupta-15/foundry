'use client'
// Small shared visuals: no network images. Colour comes from a hash of the name, so a person looks the same everywhere.
const PALETTE = [['#3b5bfd', '#8fa8ff'], ['#0f9d8a', '#7fd8c6'], ['#d9528b', '#f4a3c5'], ['#e07a1f', '#f6c27e'],
                 ['#7c4dff', '#c1a8ff'], ['#1c8fd1', '#8fd0f5'], ['#5a7d2a', '#b5d97e'], ['#c4423a', '#f2a39c']]
const hash = s => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7)
export const initials = n => (n || '?').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase()

export function Avatar({name, size = 36}) {
  const [a] = PALETTE[hash(name || '') % PALETTE.length]
  return <span className="avatar" aria-hidden="true" style={{width: size, height: size, fontSize: size * 0.38, background: `linear-gradient(135deg, ${a}, color-mix(in srgb, ${a} 62%, #000))`}}>{initials(name)}</span>
}

export function Logo({name, size = 28}) {
  const [a] = PALETTE[hash((name || '') + 'x') % PALETTE.length]
  return <span className="logo" aria-hidden="true" style={{width: size, height: size, fontSize: size * 0.42, background: a + '1f', color: a}}>{(name || '?').slice(0, 2)}</span>
}

export function Match({pct}) {
  return <span className="match" role="img" aria-label={`${pct} percent match`}><i style={{'--w': pct + '%'}} /><b>{pct}</b></span>
}

export const KIND = {school: 'Same school', employer: 'Same employer', topic: 'Shared topic', role: 'Role fit', company: 'Company fit', hiring: 'Hiring'}
