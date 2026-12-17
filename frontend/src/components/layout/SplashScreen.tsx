import { useEffect, useState } from 'react'

import { LOGO_PARTS } from './logoParts'
import './splash.css'

const DURATION = 3100
const RING_COLORS = ['#e81c2c', '#ffffff', '#184eff', '#ffffff']
const SEGMENTS = 28

function point(radius: number, index: number): string {
  const angle = (index / SEGMENTS) * 2 * Math.PI
  return `${(1200 + radius * Math.sin(angle)).toFixed(2)} ${(1200 - radius * Math.cos(angle)).toFixed(2)}`
}

const RING = Array.from({ length: SEGMENTS }, (_, index) => ({
  color: RING_COLORS[index % RING_COLORS.length],
  path: `M${point(1165, index)}A1165 1165 0 0 1 ${point(1165, index + 1)}L${point(977, index + 1)}A977 977 0 0 0 ${point(977, index)}Z`,
}))

/** Abertura da app: o selo oficial monta-se peça a peça e o ecrã abre a partir do centro. */
export function SplashScreen() {
  const [done, setDone] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => setDone(true), DURATION)
    return () => window.clearTimeout(timer)
  }, [])

  if (done) return null

  return (
    <div className="splash" role="status" aria-label="A abrir O Capitão" onClick={() => setDone(true)}>
      <svg className="splash__seal" viewBox="0 0 2400 2400" aria-hidden="true">
        <defs>
          <mask id="splash-ring"><circle className="splash__sweep" cx="1200" cy="1200" r="1071" pathLength="1" /></mask>
          <clipPath id="splash-disc"><circle cx="1200" cy="1200" r="947" /></clipPath>
          <clipPath id="splash-laurel"><rect className="splash__laurel-window" x="0" y="1000" width="1814" height="760" /></clipPath>
        </defs>
        <circle className="splash__base" cx="1200" cy="1200" r="1200" />
        <g className="splash__ring" mask="url(#splash-ring)">
          {RING.map((segment, index) => <path key={index} d={segment.path} fill={segment.color} />)}
        </g>
        <circle cx="1200" cy="1200" r="947" fill="#ffcc00" />
        <g clipPath="url(#splash-disc)">
          <g transform="translate(465.3 480) scale(0.82)" fill="#08080a" fillRule="evenodd">
            <path className="splash__head" d={LOGO_PARTS.head} />
            <path className="splash__razor" d={LOGO_PARTS.razor} />
            <path className="splash__scissors" d={LOGO_PARTS.scissors} />
            <path clipPath="url(#splash-laurel)" d={LOGO_PARTS.laurel} />
          </g>
        </g>
      </svg>
      <p className="splash__name">O Capitão</p>
    </div>
  )
}
