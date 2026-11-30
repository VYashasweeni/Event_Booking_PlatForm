import { useEffect, useRef, useState } from "react"

type HoldCountdownProps = {
  expiresAt: string
  onExpire?: () => void
}

export function HoldCountdown({ expiresAt, onExpire }: HoldCountdownProps) {
  const expireCallback = useRef(onExpire)
  const [remainingMs, setRemainingMs] = useState(() => Math.max(0, Date.parse(expiresAt) - Date.now()))
  const expired = remainingMs === 0

  useEffect(() => {
    expireCallback.current = onExpire
  }, [onExpire])

  useEffect(() => {
    const expiresAtMs = Date.parse(expiresAt)
    let notified = false
    let timer: number | undefined
    const update = () => {
      const next = Math.max(0, expiresAtMs - Date.now())
      setRemainingMs(next)
      if (next === 0 && !notified) {
        notified = true
        expireCallback.current?.()
        if (timer !== undefined) window.clearInterval(timer)
      }
    }

    update()
    if (expiresAtMs > Date.now()) timer = window.setInterval(update, 1000)
    return () => { if (timer !== undefined) window.clearInterval(timer) }
  }, [expiresAt])

  const totalSeconds = Math.ceil(remainingMs / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60

  return (
    <span className={`hold-countdown${expired ? " expired" : ""}`} role="timer" aria-live="polite">
      {expired ? "EXPIRED" : `Expires in ${minutes}:${seconds.toString().padStart(2, "0")}`}
    </span>
  )
}
