import { transitions } from '@corecat/ui/motion'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Spinner } from '@corecat/ui/components/spinner'
import { cn } from 'cn'
import { t, type TextKey } from './i18n'
import { checkKey, libraryStore, nameOf, setChecked, useLibrary, yearOf, type Item } from './library'
import { check, type Checked as CheckResult, type Verdict } from './verify/check'
import { authorsOf, outIn } from './verify/compare'
import { SOURCES } from './verify/lookup'
import { referenceOf, remarksOn } from './verify/reference'
import { checkedOf } from './verify/store'
import { LOOKS } from './verify/verdicts'

const WIDTH = 400

/**
 * A reference's details, told when the mouse rests on its row: under the row (over it, near the window's foot), its left by the title,
 * wherever the pointer is in it. Moved to the next row while it's shown, it glides there at once; pressed, scrolled or left, it's gone.
 */
export function useItemTip(off: boolean) {
  const [at, setAt] = useState<{ item: Item; top: number; left: number; under: boolean } | null>(null), timer = useRef(0), shown = useRef(false), box = useRef<HTMLDivElement>(null)
  // (Escape: gone, and not shown again over the same one; another, it's as before)
  const dismissed = useRef<string | null>(null), x = useRef(0)
  // (under the row, or over it near the window's foot; beside the pointer, to its left, or its right where there's no room left of it)
  const place = (item: Item, row: HTMLElement) => {
    // (under it if it fits there, as tall as it is now (or would be); else over it)
    const r = row.getBoundingClientRect(), tall = box.current?.offsetHeight || 200, under = r.bottom + 4 + tall + 8 <= window.innerHeight || r.top - 4 - tall < 8, wide = Math.min(WIDTH, window.innerWidth - 24)
    // (to the pointer's right; where there's no room right of it, its left)
    const left = x.current + 14 + wide <= window.innerWidth - 12 ? x.current + 14 : Math.max(12, x.current - 14 - wide)
    setAt({ item, top: under ? r.bottom + 4 : r.top - 4, left: Math.max(8, left), under })
  }
  const hide = () => { clearTimeout(timer.current); shown.current = false; setAt(null) }
  useEffect(() => {
    if (off) hide()
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape' && shown.current) { e.stopPropagation(); dismissed.current = at?.item.id ?? null; hide() } }
    window.addEventListener('keydown', key, { capture: true })
    const gone = () => hide()
    window.addEventListener('scroll', gone, { capture: true, passive: true })
    window.addEventListener('pointerdown', gone, { capture: true })
    window.addEventListener('wheel', gone, { passive: true })
    return () => { window.removeEventListener('keydown', key, { capture: true }); window.removeEventListener('scroll', gone, { capture: true }); window.removeEventListener('pointerdown', gone, { capture: true }); window.removeEventListener('wheel', gone) }
  }, [off, at?.item.id])
  return {
    enter: (e: React.PointerEvent<HTMLElement>, item: Item) => {
      if (off || e.pointerType !== 'mouse' || e.buttons) return
      x.current = e.clientX
      if (dismissed.current === item.id) return
      dismissed.current = null
      const row = e.currentTarget
      clearTimeout(timer.current)
      if (shown.current) return place(item, row)
      timer.current = window.setTimeout(() => { if (row.isConnected && row.matches(':hover')) { shown.current = true; place(item, row) } }, 700)
    },
    // (the pointer moving along the row: it goes along, sideways)
    move: (e: React.PointerEvent<HTMLElement>, item: Item) => {
      if (e.pointerType !== 'mouse') return
      x.current = e.clientX
      if (shown.current && at?.item.id === item.id) place(item, e.currentTarget)
    },
    leave: (e: React.PointerEvent<HTMLElement>) => {
      clearTimeout(timer.current)
      // (to another row: it's moved there, not gone)
      const to = e.relatedTarget instanceof Element ? e.relatedTarget.closest('[data-item]') : null
      if (!to) timer.current = window.setTimeout(hide, 80)
    },
    tip: createPortal(
      <AnimatePresence>
        {at && (
          <motion.div
            key="tip" role="tooltip" data-item-tip={at.item.id}
            ref={box} initial={{ opacity: 0, y: at.under ? '0%' : '-100%' }} animate={{ opacity: 1, top: at.top, left: at.left, y: at.under ? '0%' : '-100%' }} exit={{ opacity: 0, transition: transitions.fast }}
            transition={{ ...transitions.base, top: { type: 'spring', stiffness: 520, damping: 40 }, y: { type: 'spring', stiffness: 520, damping: 40 }, left: { type: 'spring', stiffness: 520, damping: 40 } }}
            style={{ position: 'fixed', top: at.top, left: at.left, transformOrigin: at.under ? 'top left' : 'bottom left' }}
            className="bg-popover text-popover-foreground pointer-events-none z-50 w-[min(400px,calc(100vw-24px))] overflow-hidden rounded-lg border shadow-lg"
          >
            <Checking id={at.item.id} />
          </motion.div>
        )}
      </AnimatePresence>,
      document.body,
    ),
  }
}

/** What's told of one: its details; checked meanwhile (if it isn't yet), what was found told instead, as pdfcat tells of a citation
 * clicked in a paper (the work, and whether it's there), the one fading into the other as the box takes the other's size */
function Checking({ id }: { id: string }) {
  const library = useLibrary(), item = library.items.get(id)
  const kept = item && checkedOf(item)
  useEffect(() => {
    if (!item || checkedOf(item)) return
    const stop = new AbortController()
    check(referenceOf(item), stop.signal).then((result) => {
      const now = libraryStore.get().items.get(id)
      if (now) setChecked(id, { result, of: checkKey(now.csl), at: Date.now() })
    }, () => {}) // (left, or not answered: it stays as it is)
    return () => stop.abort()
  }, [id])
  if (!item) return null
  return (
    <motion.div layout="size" transition={transitions.base}>
      <AnimatePresence mode="popLayout" initial={false}>
        {kept ? <motion.div key="checked" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.base} className="p-4"><Checked item={item} result={kept.result} own={kept.own} /></motion.div>
          : <motion.div key="details" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.base} className="px-3.5 py-3 text-xs"><Details item={item} /></motion.div>}
      </AnimatePresence>
    </motion.div>
  )
}

/** Its details, all at once (and that it's being checked) */
function Details({ item }: { item: Item }) {
  const c = item.csl, names = (c.author ?? []).map(nameOf), year = yearOf(c)
  const where = [c['container-title'], [c.volume && `${t('volShort')} ${c.volume}`, c.issue && `(${c.issue})`].filter(Boolean).join(' '), c.page && `${t('pagesShort')} ${c.page}`].filter(Boolean).join(', ')
  return (
    <div data-details-tip className="flex flex-col gap-1.5">
      <p className="text-sm leading-snug font-semibold break-words">{c.title || t('untitled')}</p>
      {names.length > 0 && <p className="text-muted-foreground leading-relaxed break-words">{names.length > 8 ? `${names.slice(0, 8).join(', ')} … (${names.length})` : names.join(', ')}</p>}
      <p className="break-words">
        <span className="bg-secondary text-muted-foreground mr-1.5 rounded px-1.5 py-px text-[11px]">{kindOf(c.type)}</span>
        {[year, where, c.publisher].filter(Boolean).join(' · ')}
      </p>
      {(c.DOI || item.tags.length > 0 || item.files.length > 0) && (
        <p className="text-muted-foreground flex flex-wrap gap-x-3 gap-y-0.5">
          {c.DOI && <span className="font-mono text-[11px]">doi:{c.DOI}</span>}
          {item.tags.length > 0 && <span>{item.tags.map((x) => `#${x}`).join(' ')}</span>}
          {item.files.length > 0 && <span>{t('filesN', { n: String(item.files.length) })}</span>}
        </p>
      )}
      {c.abstract && <p className="text-muted-foreground line-clamp-3 leading-relaxed">{c.abstract}</p>}
      <p className="text-muted-foreground mt-0.5 flex items-center gap-1.5"><Spinner className="size-3" /> {t('refChecking')}</p>
    </div>
  )
}

/** What was found (pdfcat's card of a citation clicked): the work as it's there, or as it's written; then whether it's there, a medal if so */
function Checked({ item, result: r, own }: { item: Item; result: CheckResult; own?: Verdict }) {
  const verdict = own ?? r.verdict, look = LOOKS[verdict], found = r.found && r.verdict !== 'missing' ? r.found : null, ref = referenceOf(item)
  const title = found?.title || ref.title, line = found ? [authorsOf(found).split(', ').slice(0, 6).join(', '), outIn(found)].filter(Boolean).join(' · ') : [ref.authors, [ref.venue, ref.year].filter(Boolean).join(' ')].filter(Boolean).join(' · ')
  return (
    <div data-checked-tip={verdict} className="flex flex-col gap-1">
      <p className="leading-snug font-semibold text-balance break-words">{title || t('untitled')}</p>
      {line && <p className="text-primary text-xs font-medium break-words">{line}</p>}
      <div className="mt-2 flex items-start gap-1.5 border-t pt-2 text-xs">
        <motion.span initial={verdict === 'confirmed' ? { scale: 0, rotate: -35 } : false} animate={{ scale: 1, rotate: 0 }} transition={{ type: 'spring', stiffness: 420, damping: 18 }} className={cn('mt-px shrink-0', look.ink)}><look.icon className="size-4" /></motion.span>
        <span className={cn('leading-5', verdict === 'confirmed' || verdict === 'retracted' ? cn('font-medium', look.ink) : 'text-muted-foreground')}>
          {verdict === 'confirmed' && r.found ? t('refConfirmedBy', { name: SOURCES[r.found.source].name })
            : [t(`ref_${verdict}`), [...r.differences.filter((d) => d.field !== 'doi').map((d) => `${t(`refField_${d.field}`)}: ${d.found}`), ...remarksOn(r), ...(verdict === 'missing' ? [t('refNotFoundText')] : [])].join(' ')].filter(Boolean).join(' · ')}
        </span>
      </div>
    </div>
  )
}

/** Its type's name; a type there's no name for, as it is */
const kindOf = (type: string | undefined) => { const name = t(`type_${type}` as TextKey); return name.startsWith('type_') ? (type || '-') : name }
