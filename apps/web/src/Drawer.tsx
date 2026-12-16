import { Button } from '@corecat/ui/components/button'
import { useFollow } from '@corecat/ui/components/drawer'
import { cn } from 'cn'
import { X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { t } from './i18n'
import { Logo } from './icons'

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
