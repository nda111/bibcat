import { still } from '@corecat/ui/lib/press'
import { useEffect, useRef } from 'react'

/**
 * A finger swept sideways, at once (held first, it's a drag of something), `way` across (1: rightward): told once it's clearly that. Scrolling
 * comes first: not if the browser scrolls with it, if what it's on can scroll that way itself, or if it's on what a finger draws on.
 */
export function useSwipe(on: boolean, way: 1 | -1, swiped: () => void, within?: () => HTMLElement | null) {
  const latest = useRef(swiped)
  useEffect(() => { latest.current = swiped })
  useEffect(() => {
    if (!on) return
    let start: { x: number; y: number; t: number; target: EventTarget | null; first?: number } | null = null
    // (something under it that would scroll the other way, i.e. with this finger)
    const scrolls = (target: EventTarget | null) => {
      for (let e = target instanceof Element ? target : null; e; e = e.parentElement) {
        if (e.scrollWidth <= e.clientWidth + 1 || !/auto|scroll/.test(getComputedStyle(e).overflowX)) continue
        if (way > 0 ? e.scrollLeft > 0 : e.scrollLeft + e.clientWidth < e.scrollWidth - 1) return true
      }
      return false
    }
    const down = (e: TouchEvent) => {
      const area = within?.()
      start = e.touches.length === 1 && (!area || area.contains(e.target as Node)) && !still(e.target) && !document.querySelector('[role=dialog][data-state=open], [role=menu]')
        ? { x: e.touches[0]!.clientX, y: e.touches[0]!.clientY, t: performance.now(), target: e.target } : null
    }
    const moved = (e: TouchEvent) => {
      if (!start) return
      if (e.touches.length !== 1 || !e.cancelable) return void (start = null) // (two fingers; or the browser's scrolling)
      const dx = (e.touches[0]!.clientX - start.x) * way, dy = Math.abs(e.touches[0]!.clientY - start.y)
      // (it began to move only after a while: it was held, and it's what it's on that's dragged)
      if (start.first === undefined && Math.max(Math.abs(dx), dy) > 8) start.first = performance.now()
      if (start.first !== undefined && start.first - start.t > 250) return void (start = null)
      if (dy > 14 && dy > dx) return void (start = null) // (up or down: a scroll)
      if (dx < 50 || dx < dy * 2) return
      const target = start.target
      start = null
      if (!scrolls(target)) latest.current()
    }
    const up = () => { start = null }
    window.addEventListener('touchstart', down, { passive: true, capture: true })
    window.addEventListener('touchmove', moved, { passive: true, capture: true })
    window.addEventListener('touchend', up, { passive: true, capture: true })
    window.addEventListener('touchcancel', up, { passive: true, capture: true })
    return () => {
      window.removeEventListener('touchstart', down, { capture: true })
      window.removeEventListener('touchmove', moved, { capture: true })
      window.removeEventListener('touchend', up, { capture: true })
      window.removeEventListener('touchcancel', up, { capture: true })
    }
  }, [on, way])
}
