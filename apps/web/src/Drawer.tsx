import { Button } from '@corecat/ui/components/button'
import { cn } from 'cn'
import { X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { t } from './i18n'
import { Logo } from './icons'
import { still } from '@corecat/ui/lib/press'

/** How wide it is: most of a phone's width, with some of what's under it still seen */
const widthNow = () => Math.round(Math.min(320, window.innerWidth - 48))

/**
 * On a small screen, what's beside the pages elsewhere lies over them from the left when asked for: the tools, and the
 * sections or the documents. One of them at a time, picked at its head. It's there all along, out of sight: opened, it only
 * slides in (nothing in it is made then, which would hold the slide up on a phone).
 */
export function Drawer<T extends string>({ open, onOpen, onClose, tab, tabs, onTab, children }: {
  open: boolean; onOpen?: () => void; onClose: () => void; tab: T; tabs: { value: T; label: string }[]; onTab: (tab: T) => void
  children: (width: number) => ReactNode
}) {
  const [width, setWidth] = useState(widthNow), box = useRef<HTMLDivElement>(null), before = useRef<Element | null>(null)
  useEffect(() => {
    const resized = () => setWidth(widthNow())
    window.addEventListener('resize', resized)
    return () => window.removeEventListener('resize', resized)
  }, [])
  // (pulled out from the left by a finger across what's under it, it follows the finger; pushed back the same way; let go, it goes
  // the rest of the way it was going, or back)
  const shade = useRef<HTMLDivElement>(null)
  useFollow(open, width, onOpen, onClose, box, shade)
  // Opened, what's in it has the focus (and Escape closes it); closed, it's back where it was
  useEffect(() => {
    if (!open) return void (before.current instanceof HTMLElement && before.current.focus({ preventScroll: true }))
    before.current = document.activeElement
    box.current?.focus({ preventScroll: true })
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented || document.querySelector('[role=dialog][data-state=open], [role=menu]')) return
      e.preventDefault()
      onClose()
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [open])
  return (
    <>
      <div ref={shade} aria-hidden data-drawer-shade={open || undefined} onClick={onClose} className={cn('fixed inset-0 z-50 bg-black/40 transition-opacity duration-250', open ? 'opacity-100' : 'pointer-events-none opacity-0')} />
      <div
        ref={box} role="dialog" aria-modal aria-label={t('menu')} tabIndex={-1} inert={!open} data-drawer={open ? '' : undefined} style={{ width, transform: open ? 'none' : 'translateX(-105%)' }}
        className="bg-muted ease-out-soft fixed inset-y-0 left-0 z-50 flex flex-col shadow-xl outline-none transition-transform duration-250 will-change-transform"
      >
        <div className="flex h-12 shrink-0 items-center gap-1 border-b px-2">
          <Logo className="text-primary size-7 shrink-0" />
          <div role="tablist" className="ml-1 flex min-w-0 flex-1 gap-1">
            {tabs.length > 1 && tabs.map(({ value, label }) => (
              <button
                key={value} type="button" role="tab" aria-selected={tab === value} onClick={() => onTab(value)}
                className={cn('h-8 rounded-full px-3 text-sm font-medium transition-colors', tab === value ? 'bg-card text-primary shadow-sm' : 'text-muted-foreground')}
              >
                {label}
              </button>
            ))}
          </div>
          <Button variant="ghost" size="icon" aria-label={t('closeMenu')} title={t('closeMenu')} onClick={onClose}><X /></Button>
        </div>
        <div className="flex min-h-0 flex-1 flex-col *:flex-1">{children(width)}</div>
      </div>
    </>
  )
}

/** Following a finger: where it's held, it's put there itself, on the page (nothing in it is drawn again as it moves, which would
 * shake what's in it); let go, it's left to its usual style again, which slides it on from there */
function useFollow(open: boolean, width: number, onOpen: (() => void) | undefined, onClose: () => void, box: React.RefObject<HTMLDivElement | null>, shade: React.RefObject<HTMLDivElement | null>) {
  const latest = useRef({ open, width, onOpen, onClose })
  useEffect(() => { latest.current = { open, width, onOpen, onClose } })
  useEffect(() => {
    let start: { x: number; y: number; from: number } | null = null, following = false, last = { x: 0, t: 0 }, speed = 0, at = 0
    const blocked = () => !!document.querySelector('[role=dialog][data-state=open]:not([data-drawer]), [role=menu]')
    const put = (px: number | null) => {
      const panel = box.current, under = shade.current
      if (!panel || !under) return
      if (px === null) { panel.style.removeProperty('transition'); panel.style.removeProperty('transform'); under.style.removeProperty('transition'); under.style.removeProperty('opacity'); return }
      panel.style.transition = 'none'; panel.style.transform = `translateX(${px - latest.current.width}px)`
      under.style.transition = 'none'; under.style.opacity = String(px / latest.current.width)
    }
    const down = (e: TouchEvent) => {
      const { open, onOpen } = latest.current
      following = false
      start = e.touches.length === 1 && !blocked() && (open || onOpen) && !still(e.target) && !(e.target as Element).closest?.('[data-search=open], input, textarea')
        ? { x: e.touches[0]!.clientX, y: e.touches[0]!.clientY, from: open ? latest.current.width : 0 } : null
      last = { x: e.touches[0]?.clientX ?? 0, t: performance.now() }; speed = 0
    }
    const moved = (e: TouchEvent) => {
      if (!start) return
      if (e.touches.length !== 1) { start = null; if (following) { following = false; put(null) } return }
      const x = e.touches[0]!.clientX, dx = x - start.x, dy = Math.abs(e.touches[0]!.clientY - start.y), now = performance.now()
      if (!following) {
        if (dy > 10 && dy > Math.abs(dx)) return void (start = null) // (a scroll)
        // (out, rightward, when it's in; back, leftward, when it's out)
        if (Math.abs(dx) < 10 || (start.from ? dx > 0 : dx < 0) || Math.abs(dx) < dy * 1.5) return
        following = true; start.x = x
      }
      if (e.cancelable) e.preventDefault()
      speed = (x - last.x) / Math.max(1, now - last.t); last = { x, t: now }
      at = Math.max(0, Math.min(latest.current.width, start.from + (x - start.x)))
      put(at)
    }
    const up = () => {
      if (!start || !following) return void (start = null)
      const { width, open, onOpen, onClose } = latest.current, out = speed > 0.35 ? true : speed < -0.35 ? false : at > width / 2
      start = null; following = false
      // (let go: from where it is, it slides on with its usual ease to where it's going: its transition back first, then the place)
      const panel = box.current, under = shade.current
      if (panel && under) {
        panel.style.removeProperty('transition'); under.style.removeProperty('transition')
        void panel.offsetWidth // (where it is now, taken as where it slides from)
        panel.style.transform = out ? 'none' : 'translateX(-105%)'; under.style.opacity = out ? '1' : '0'
        setTimeout(() => { if (!following) under.style.removeProperty('opacity') }, 400)
      }
      if (out && !open) onOpen?.()
      if (!out && open) onClose()
    }
    window.addEventListener('touchstart', down, { passive: true, capture: true })
    window.addEventListener('touchmove', moved, { passive: false, capture: true })
    window.addEventListener('touchend', up, { passive: true, capture: true })
    window.addEventListener('touchcancel', up, { passive: true, capture: true })
    return () => {
      window.removeEventListener('touchstart', down, { capture: true })
      window.removeEventListener('touchmove', moved, { capture: true })
      window.removeEventListener('touchend', up, { capture: true })
      window.removeEventListener('touchcancel', up, { capture: true })
    }
  }, [])
}
