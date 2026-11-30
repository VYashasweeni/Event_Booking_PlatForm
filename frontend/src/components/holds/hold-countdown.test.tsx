import { act, cleanup, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { HoldCountdown } from "./hold-countdown"

describe("HoldCountdown", () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date("2026-11-28T12:00:00.000Z"))
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
  })

  it("counts down from the server supplied expiration timestamp", () => {
    render(<HoldCountdown expiresAt="2026-11-28T12:01:05.000Z" />)
    expect(screen.getByRole("timer")).toHaveTextContent("Expires in 1:05")

    act(() => vi.advanceTimersByTime(5_000))
    expect(screen.getByRole("timer")).toHaveTextContent("Expires in 1:00")
  })

  it("announces expiry once and stops its interval", () => {
    const onExpire = vi.fn()
    render(<HoldCountdown expiresAt="2026-11-28T12:00:02.000Z" onExpire={onExpire} />)

    act(() => vi.advanceTimersByTime(2_000))

    expect(screen.getByRole("timer")).toHaveTextContent("EXPIRED")
    expect(onExpire).toHaveBeenCalledTimes(1)
    expect(vi.getTimerCount()).toBe(0)
  })

  it("clears its interval when the countdown unmounts", () => {
    const view = render(<HoldCountdown expiresAt="2026-11-28T12:01:00.000Z" />)
    expect(vi.getTimerCount()).toBe(1)
    view.unmount()
    expect(vi.getTimerCount()).toBe(0)
  })
})
