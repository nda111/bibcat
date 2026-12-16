import { atEdge, still } from '@corecat/ui/lib/press'
import { useEffect, useRef } from 'react'

/**
 * A finger swept sideways, at once (held first, it's a drag of something), rightward: told once it's clearly that, if `on` as it came down.
 * Scrolling comes first: not if what it's on can scroll that way itself, or if it's on what a finger draws on.
 *
 * Any finger going sideways, to the end of its way, whether or not there's something for it to do: kept from the browser, which
 * takes one that goes far (some 300 px) for its own Back or Forward, and leaves the page. (So it listens all along: what's swiped may
 * turn `on` off, with the same finger still on its way.)
 */
export function useSwipe(on: boolean, swiped: () => void) {
  const latest = useRef({ on, swiped })
  useEffect(() => { latest.current = { on, swiped } })
  useEffect(() => {
    let start: { x: number; y: number; t: number; target: EventTarget | null; first?: number } | null = null
    let acts = false, held = false // (it may still do something; it's this page's, not the browser's)
    // (something under it that would scroll with this finger, going this way)
    const scrolls = (target: EventTarget | null, right: boolean) => {
      for (let e = target instanceof Element ? target : null; e; e = e.parentElement) {
        if (e.scrollWidth <= e.clientWidth + 1 || !/auto|scroll/.test(getComputedStyle(e).overflowX)) continue
        if (right ? e.scrollLeft > 0 : e.scrollLeft + e.clientWidth < e.scrollWidth - 1) return true
      }
      return false
    }
    // (what the finger came down on may go from the page by what's swiped (a folder's list, left): its touches are still told to it, but no
    // more to the window. So it's listened to itself, for then)
    let from: EventTarget | null = null
    const loose = (e: TouchEvent) => { if (from instanceof Node && !from.isConnected) (e.type === 'touchmove' ? moved : up)(e) }
    const follow = (target: EventTarget | null) => {
      for (const type of ['touchmove', 'touchend', 'touchcancel']) {
        from?.removeEventListener(type, loose as EventListener)
        target?.addEventListener(type, loose as EventListener, { passive: type !== 'touchmove' })
      }
      from = target
    }
    const down = (e: TouchEvent) => {
      held = false
      follow(e.target)
      // (a song's or a video's own slider, a field: theirs; the screen's very edge: the system's, whose Back is swiped in from there)
      const its = atEdge(e.touches[0]!.clientX) || still(e.target) || !!(e.target as Element).closest?.('input, textarea, audio, video')
      start = e.touches.length === 1 && !its ? { x: e.touches[0]!.clientX, y: e.touches[0]!.clientY, t: performance.now(), target: e.target } : null
      acts = latest.current.on && !document.querySelector('[role=dialog][data-state=open], [role=menu]')
    }
    const moved = (e: TouchEvent) => {
      if (!start) return
      if (e.touches.length !== 1 || !e.cancelable) return void (start = null) // (two fingers; or the browser's scrolling)
      const dx = e.touches[0]!.clientX - start.x, across = Math.abs(dx), dy = Math.abs(e.touches[0]!.clientY - start.y)
      if (!held) {
        if (dy > 14 && dy > across) return void (start = null) // (up or down: a scroll)
        if (across > 6 && across > dy * 1.5) {
          if (scrolls(start.target, dx > 0)) return void (start = null)
          held = true
        }
      }
      if (held) e.preventDefault()
      // (it began to move only after a while: it was held, and it's what it's on that's dragged)
      if (start.first === undefined && Math.max(across, dy) > 8) start.first = performance.now()
      if (start.first !== undefined && start.first - start.t > 250) acts = false
      if (!acts || !held || dx < 50 || dx < dy * 2) return
      acts = false
      latest.current.swiped()
    }
    const up = (_: TouchEvent) => { start = null; held = false; follow(null) }
    window.addEventListener('touchstart', down, { passive: true, capture: true })
    window.addEventListener('touchmove', moved, { passive: false, capture: true })
    window.addEventListener('touchend', up, { passive: true, capture: true })
    window.addEventListener('touchcancel', up, { passive: true, capture: true })
    return () => {
      follow(null)
      window.removeEventListener('touchstart', down, { capture: true })
      window.removeEventListener('touchmove', moved, { capture: true })
      window.removeEventListener('touchend', up, { capture: true })
      window.removeEventListener('touchcancel', up, { capture: true })
    }
  }, [])
}
