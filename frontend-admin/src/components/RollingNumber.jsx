import { useEffect, useState } from 'react'

const DIGIT_LOOPS = 2
const DIGIT_STRIP = Array.from({ length: 10 * (DIGIT_LOOPS + 1) }, (_, i) => i % 10)

export default function RollingNumber({ value = 0, prefix = '', decimals = 0 }) {
  const [ready, setReady] = useState(false)
  const text = Number(value ?? 0).toFixed(decimals)

  useEffect(() => {
    setReady(false)
    let cancelled = false
    const id = requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        if (!cancelled) setReady(true)
      })
    })
    return () => {
      cancelled = true
      cancelAnimationFrame(id)
    }
  }, [text])

  return (
    <span className="rolling-number" aria-label={`${prefix}${text}`}>
      {prefix ? <span className="rolling-prefix">{prefix}</span> : null}
      {text.split('').map((ch, i) => {
        if (ch === '.') {
          return (
            <span className="rolling-dot" key={`${i}-dot`} aria-hidden>
              .
            </span>
          )
        }
        const digit = Number(ch)
        const offset = ready ? DIGIT_LOOPS * 10 + digit : 0
        return (
          <span className="rolling-digit" key={`${i}-d`} aria-hidden>
            <span
              className="rolling-strip"
              style={{
                transform: `translateY(${-offset}em)`,
                transitionDuration: `${900 + i * 140}ms`,
                transitionDelay: `${i * 60}ms`,
              }}
            >
              {DIGIT_STRIP.map((n, idx) => (
                <span key={idx}>{n}</span>
              ))}
            </span>
          </span>
        )
      })}
    </span>
  )
}

