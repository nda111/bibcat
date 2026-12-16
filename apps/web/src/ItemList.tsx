import { ActionMenu, type MenuItem } from '@corecat/ui/components/action-menu'
import { ButtonMenu } from '@corecat/ui/components/button-menu'
import { Checkbox } from '@corecat/ui/components/checkbox'
import { ChangingText } from '@corecat/ui/components/changing-text'
import { ScrollArea, type ScrollAreaHandle } from '@corecat/ui/components/scroll-area'
import { startBoxing } from '@corecat/ui/lib/marquee'
import { press } from '@corecat/ui/lib/press'
import { Appear, SectionHead } from './online'
import { live, sharedIn } from './shares'
import { sharedWithOthers, useShareLive } from '@corecat/ui/share'
import { transitions } from '@corecat/ui/motion'
import { cn } from 'cn'
import { ArrowUp, Check, ChevronRight, Columns3, Folder, Link2, MoreVertical, MoveHorizontal, Paperclip, Users } from 'lucide-react'
import { VERDICTS } from './verify/check'
import { checkedOf } from './verify/store'
import { LOOKS } from './verify/verdicts'
import { useKept } from './kept'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import { isCoarse } from './compact'
import { FadeText } from './FadeText'
import { useItemTip } from './ItemTip'
import { drag, dropOf, type Drop } from './drag'
import { t, type TextKey } from './i18n'
import { authorsOf, changedElsewhere, rankOf, reorder, yearOf, type Collection, type Item } from './library'

// ---- the columns: which are shown, how wide, kept in this browser
export type Col = 'num' | 'check' | 'shared' | 'title' | 'authors' | 'year' | 'source' | 'tags' | 'type' | 'added' | 'files'
const COLS: { id: Col; label: TextKey; width: number; min: number; value: (i: Item, n: number) => string | number }[] = [
  { id: 'num', label: 'colNum', width: 0, min: 22, value: (_, n) => n },
  { id: 'check', label: 'colCheck', width: 16, min: 16, value: (i) => { const v = checkedOf(i); return v ? VERDICTS.indexOf(v.own ?? v.result.verdict) : VERDICTS.length } },
  // (in a collection shared with someone else: a mark, as the check's, in a column of its own; the titles all start where they do)
  { id: 'shared', label: 'colShared', width: 16, min: 16, value: (i) => (i.share ? 0 : 1) },
  { id: 'title', label: 'colTitle', width: 0, min: 160, value: (i) => (i.csl.title ?? '').toLowerCase() },
  { id: 'authors', label: 'colAuthors', width: 180, min: 80, value: (i) => authorsOf(i.csl).toLowerCase() },
  { id: 'year', label: 'colYear', width: 60, min: 48, value: (i) => Number(yearOf(i.csl)) || 0 },
  { id: 'source', label: 'colSource', width: 180, min: 80, value: (i) => (i.csl['container-title'] ?? i.csl.publisher ?? '').toLowerCase() },
  { id: 'tags', label: 'tags', width: 140, min: 70, value: (i) => i.tags.join(' ').toLowerCase() },
  { id: 'type', label: 'type', width: 110, min: 70, value: (i) => i.csl.type },
  { id: 'added', label: 'colAdded', width: 100, min: 70, value: (i) => i.added },
  { id: 'files', label: 'attachments', width: 32, min: 32, value: (i) => i.files.length },
]
export type Columns = { shown: Col[]; widths: Partial<Record<Col, number>>; seen?: Col[] }
const KEY = 'bibcat:columns', DEFAULT_SEEN: Col[] = ['num', 'title', 'authors', 'year', 'source', 'tags', 'type', 'added', 'files'], DEFAULT: Columns = { shown: ['num', 'check', 'shared', 'title', 'authors', 'year', 'source', 'tags', 'files'], widths: {} }
function useColumns() {
  const [cols, set] = useState<Columns>(() => {
    try {
      const kept = { ...DEFAULT, ...JSON.parse(localStorage.getItem(KEY) ?? '{}') } as Columns & { seen?: Col[] }
      // (a column that's come since they were chosen: shown, once)
      const fresh = DEFAULT.shown.filter((c) => !(kept.seen ?? DEFAULT_SEEN).includes(c) && !kept.shown.includes(c))
      return { ...kept, shown: COLS.map((c) => c.id).filter((c) => kept.shown.includes(c) || fresh.includes(c)), seen: COLS.map((c) => c.id) }
    } catch { return DEFAULT }
  })
  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify(cols)) } catch { /* not kept */ } }, [cols])
  return [cols, set] as const
}

export type Sort = { by: Col; down: boolean }
/** In the order asked for; the same by it in the library's own order */
export function sorted(items: Item[], sort: Sort, numbers: Map<string, number>) {
  const def = COLS.find((c) => c.id === sort.by) ?? COLS[0]!, way = sort.down ? -1 : 1
  const of = (i: Item) => def.value(i, numbers.get(i.id) ?? 0)
  return [...items].sort((a, b) => { const x = of(a), y = of(b); return (x < y ? -1 : x > y ? 1 : 0) * way || rankOf(a) - rankOf(b) })
}

const typeName = (type: string) => { try { return t(`type_${type}` as TextKey) } catch { return type } }
// (one going: it fades, and the room it had closes up as it goes, not at once after: those after it come up, or, scrolled to the end,
// those before it down, smoothly; the list's height and so where it's scrolled to change little by little)
// One coming (back, as Ctrl+Z brings it) opens its room the same way, so the rows around it move over rather than jump.
const COME = { initial: { opacity: 0, y: -6, height: 0 }, animate: { opacity: 1, y: 0, height: 'auto' } }
const GONE = { opacity: 0, height: 0, transition: { ...transitions.base, opacity: transitions.fast, x: transitions.fast } }
const FADE = 'overflow-hidden whitespace-nowrap [mask-image:linear-gradient(to_right,black_calc(100%-20px),transparent)]'

type Props = {
  items: Item[]; /** each one's place in the library's own order, in what's shown */ numbers: Map<string, number>
  /** the collections in what's shown (a collection's own): above the references, as folders */ folders: { collection: Collection; count: number }[]
  onFolder: (id: string) => void
  picked: Set<string>; onPick: (ids: Set<string>, focus?: string) => void
  /** a phone, picking: a tap picks one more, or one less. Else it opens the one tapped (`onOpen`) */ selecting: boolean; onOpen: (id: string) => void
  sort: Sort; onSort: (to: Sort) => void
  menu: (ids: Set<string>) => MenuItem[][]; folderMenu: (c: Collection) => MenuItem[][]; compact: boolean; empty: ReactNode
  /** they can be put in order by hand (the trash's can't) */ ordered: boolean
  /** dropped on a collection, a folder, "not in a collection" or the trash */ onDrop: (ids: string[], on: Drop) => void
  /** searched for: those of one's own under a heading of their own, and below them what's found online */ online?: ReactNode
}

/** The references of what's shown, as a table: clicked to pick one (Shift, Ctrl: several; or dragged over, from their numbers or from
 * where there are none); dragged by the pointer to a collection or a folder, or, in the library's own order, to another place there;
 * a right click for what can be done. A click where there are none picks none. On a phone, a finger's: see touch(). */
export function ItemList({ items, numbers, folders, onFolder, picked, onPick, selecting, onOpen, sort, onSort, menu, folderMenu, compact, empty, ordered, onDrop, online }: Props) {
  const shownOnce = useRef(false), scroller = useRef<ScrollAreaHandle>(null)
  useEffect(() => { shownOnce.current = true }, [])
  const last = useRef<string | null>(null), anchor = useRef<string | null>(null), list = useRef<HTMLDivElement>(null), [cols, setCols] = useColumns()
  // (each turn of the arrow clockwise: the way it points, as many half turns as it's been turned)
  const [turns, setTurns] = useState(sort.down ? 1 : 0), [covering, setCovering] = useState<ReadonlySet<string> | null>(null), box$ = useRef<HTMLDivElement>(null), [moving, setMoving] = useState(false)
  useEffect(() => { if (turns % 2 !== (sort.down ? 1 : 0)) setTurns((n) => n + 1) }, [sort.down])
  // (a column shown or hidden: there, at no width and unseen, while it widens and fades in, or narrows and fades out; the others slide)
  const [fading, setFading] = useState<ReadonlyMap<Col, 'in' | 'out'>>(new Map())
  const ids = items.map((i) => i.id), shown = COLS.filter((c) => cols.shown.includes(c.id) || fading.get(c.id) === 'out')
  // (the numbers' only as wide as the most digits there are, with the arrow when it's sorted by them)
  const numWidth = Math.ceil(Math.max(textWidth(String(Math.max(9, items.length)), '12px'), textWidth('#', '500 12px') + (sort.by === 'num' ? 16 : 0)))
  // (fitted: each column as wide as the widest of what's shown in it now, and its heading; the title has what's left)
  const [fit, setFit] = useKept<'fit' | 'set'>('columns-fit', 'set'), [room, setRoom] = useState(0), fitted = useMemo(() => (fit === 'fit' && !compact && room ? fittedWidths(items, shown.map((c) => c.id), room - numWidth - (shown.some((c) => c.id === 'check') ? 16 : 0) - (shown.some((c) => c.id === 'shared') ? 16 : 0) - (shown.some((c) => c.id === 'files') ? 32 : 0) - 12 * (shown.length - 1)) : null), [fit, compact, items, cols.shown.join(), room, numWidth])
  // (the title's, while it goes from one kind of width to the other (a fraction of what's left, which can't be glided from or to): in px)
  const [titleHeld, setTitleHeld] = useState<number | null>(null)
  // (fitted: the title has what the others leave, in px, so that all of them glide as they change)
  const titleFitted = () => Math.max(COLS[2]!.min, Math.floor(room - shown.filter((c) => c.id !== 'title').reduce((sum, c) => sum + (fading.has(c.id) ? 0 : parseFloat(widthOf(c)) + (c.id === shown.at(-1)?.id ? 0 : 12)), 0) - 12))
  const widthOf = (c: (typeof COLS)[number]): string => (c.id === 'title' ? (titleHeld !== null ? `${titleHeld}px` : fitted ? `${titleFitted()}px` : cols.widths.title ? `${cols.widths.title}px` : `minmax(${c.min}px,1fr)`) : c.id === 'num' ? `${numWidth}px` : c.id === 'check' || c.id === 'shared' ? '16px' : `${fitted?.[c.id] ?? cols.widths[c.id] ?? c.width}px`)
  const [easing, setEasing] = useState(false), [menuFor, setMenuFor] = useState<Set<string> | null>(null)
  const tip = useItemTip(compact || moving)
  // (fitted anew: the columns glide to their new widths)
  const fittedKey = fitted ? JSON.stringify(fitted) : '', firstFit = useRef(true)
  useEffect(() => { if (firstFit.current) return void (firstFit.current = false); setEasing(true); const done = setTimeout(() => setEasing(false), 320); return () => clearTimeout(done) }, [fittedKey])
  // (sorted by another column: the numbers' room, which has the arrow or not, changes: the columns glide to it)
  const sortedBy = useRef(sort.by)
  useEffect(() => {
    if (sortedBy.current === sort.by) return
    sortedBy.current = sort.by
    setEasing(true)
    const done = setTimeout(() => setEasing(false), 320)
    return () => clearTimeout(done)
  }, [sort.by])
  // (each column's room and the gap after it, but the last's: one that's gone has no gap left either)
  const lastCol = shown.at(-1)?.id, gone = (c: (typeof COLS)[number]) => fading.has(c.id)
  const trackOf = (c: (typeof COLS)[number]) => {
    if (gone(c)) return '0px'
    const w = widthOf(c), gap = c.id === lastCol ? 0 : 12
    return !gap ? w : w.startsWith('minmax(') ? w.replace(/^minmax\((\d+)px,/, (_, min: string) => `minmax(${Number(min) + gap}px,`) : `${parseFloat(w) + gap}px`
  }
  const grid = compact ? undefined : { gridTemplateColumns: shown.map(trackOf).join(' ') }
  const cellStyle = (c: (typeof COLS)[number]) => (compact ? undefined : { paddingRight: c.id === lastCol || gone(c) ? 0 : 12, opacity: gone(c) ? 0 : 1, transition: 'opacity .2s ease' })
  // (on or off: the title from as wide as it is to as wide as it'll be, in px; then as it's to be)
  function toggleFit() {
    const now = e$.current?.querySelector<HTMLElement>('[data-col=title]')?.getBoundingClientRect().width
    if (now === undefined) return setFit(fit === 'fit' ? 'set' : 'fit')
    // (a fraction of what's left and px can't be glided between: put in px as it is, at once (no glide, nothing seen to change); then the
    // glide, px to px; then, turned off, back to a fraction of what's left, again at once)
    const turningOff = fit === 'fit', frame = (then: () => void) => requestAnimationFrame(() => requestAnimationFrame(then))
    setResizing(true); setTitleHeld(Math.round(now) - 12)
    frame(() => {
      setResizing(false)
      if (!turningOff) { setFit('fit'); setTitleHeld(null); return } // (fitted: in px already)
      setFit('set')
      // (as wide as it'll be: what the others leave it, as they'll be)
      const others = COLS.filter((c) => cols.shown.includes(c.id) && c.id !== 'title').reduce((sum, c, k, all) => sum + (c.id === 'num' ? numWidth : c.id === 'check' || c.id === 'shared' ? 16 : (cols.widths[c.id] ?? c.width)) + (k === all.length - 1 ? 0 : 12), 0)
      setTitleHeld(cols.widths.title ?? Math.max(COLS[2]!.min, Math.floor(room - others - 12)))
      setTimeout(() => { setResizing(true); setTitleHeld(null); frame(() => setResizing(false)) }, 330)
    })
  }
  function toggleColumn(id: Col) {
    if (cols.shown.includes(id) && fading.get(id) !== 'in') {
      setFading((m) => new Map(m).set(id, 'out'))
      setTimeout(() => { setCols((now) => ({ ...now, shown: now.shown.filter((x) => x !== id) })); setFading((m) => { const n = new Map(m); n.delete(id); return n }) }, 320)
    } else {
      setFading((m) => new Map(m).set(id, 'in'))
      setCols((now) => ({ ...now, shown: COLS.map((x) => x.id).filter((x) => x === id || now.shown.includes(x)) }))
      requestAnimationFrame(() => requestAnimationFrame(() => setFading((m) => { const n = new Map(m); n.delete(id); return n })))
    }
  }
  const e$ = useRef<HTMLDivElement>(null), [resizing, setResizing] = useState(false)
  useEffect(() => {
    const head = e$.current
    if (!head) return
    const look = () => { const css = getComputedStyle(head); setRoom(head.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight)) }
    look()
    const seen = new ResizeObserver(look)
    seen.observe(head)
    return () => seen.disconnect()
  }, [compact])
  const latest = useRef({ picked, ids, ordered, sort, numbers, onDrop, selecting })
  useEffect(() => { latest.current = { picked, ids, ordered, sort, numbers, onDrop, selecting } })
  // Where references carried would go (corecat's drag: see drag.ts): what takes them in the sidebar or a folder here (a collection,
  // "not in a collection", the trash: lit), or, in the library's own order, between two rows of the list (a line there)
  useEffect(() => drag.addResolver((p, at, el) => {
    if (p.kind !== 'items') return null
    const target = el.closest<HTMLElement>('[data-drop]'), d = dropOf(target?.dataset.drop)
    if (target && d) return { key: `drop ${target.dataset.drop}`, into: target, run: () => latest.current.onDrop(p.ids, d) }
    const box = list.current, s = latest.current
    if (!box || !s.ordered || s.sort.by !== 'num') return null
    const area = box.closest<HTMLElement>('[data-scroller]')?.getBoundingClientRect()
    if (!area || at.x < area.left || at.x > area.right || at.y < area.top || at.y > area.bottom) return null
    // (the rows as they are, not the copies carried with the pointer: corecat puts those in the list too)
    const rows = [...box.querySelectorAll<HTMLElement>('[data-row]:not(.corecat-lifted) [data-item]')], mine = box.getBoundingClientRect()
    let k = rows.findIndex((row) => { const b = row.getBoundingClientRect(); return at.y < b.top + b.height / 2 })
    if (k < 0) k = rows.length
    const edge = k < rows.length ? rows[k]!.getBoundingClientRect().top : rows.at(-1)?.getBoundingClientRect().bottom ?? mine.top
    const atIds = rows.map((row) => row.dataset.item!), before = (s.sort.down ? atIds[k - 1] : atIds[k]) ?? null
    return {
      key: `at ${k}`, line: { parent: box, left: 8, top: edge - mine.top - 1.5, width: box.clientWidth - 16, height: 3 },
      run: () => reorder([...p.ids].sort((a, b) => (s.numbers.get(a) ?? 0) - (s.numbers.get(b) ?? 0)), before),
    }
  }), [])
  const dragging = drag.useDragging()
  useEffect(() => setMoving(dragging?.kind === 'items'), [dragging])

  // ---- picking
  const toggle = (id: string) => {
    const next = new Set(latest.current.picked)
    if (next.has(id)) next.delete(id); else next.add(id)
    last.current = anchor.current = id
    onPick(next, id)
  }
  /** On a phone or a narrow window: one more picked or one less, while picking; else the one tapped is opened, not picked */
  const tapped = (id: string) => (latest.current.selecting ? toggle(id) : onOpen(id))
  function pickByClick(e: { shiftKey: boolean; ctrlKey: boolean; metaKey: boolean }, id: string) {
    if (compact && !e.shiftKey && !e.ctrlKey && !e.metaKey) return tapped(id)
    if (e.shiftKey && anchor.current && ids.includes(anchor.current)) {
      const [a, b] = [ids.indexOf(anchor.current), ids.indexOf(id)].sort((x, y) => x - y)
      last.current = id
      return onPick(new Set([...(e.ctrlKey || e.metaKey ? picked : []), ...ids.slice(a!, b! + 1)]), id)
    }
    last.current = anchor.current = id
    if (e.ctrlKey || e.metaKey) {
      const next = new Set(picked)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return onPick(next, id)
    }
    onPick(new Set([id]), id)
  }
  function key(e: KeyboardEvent) {
    const step = { ArrowDown: 1, ArrowUp: -1, Home: -Infinity, End: Infinity, PageDown: 10, PageUp: -10 }[e.key]
    if (step === undefined || e.ctrlKey || e.metaKey || e.altKey) return
    e.preventDefault()
    const at = last.current ? ids.indexOf(last.current) : -1, to = ids[Math.max(0, Math.min(ids.length - 1, at + step))]
    if (!to) return
    // (already at the first or the last, and the key would go past it: the list bounces off that end; moving within it, it only scrolls
    // as far as the one picked needs, never bouncing)
    if (to === last.current && at >= 0 && !e.repeat) return void scroller.current?.feel.bounce(step < 0 ? -1 : 1)
    if (e.shiftKey) {
      const from = anchor.current && ids.includes(anchor.current) ? anchor.current : to, [a, b] = [ids.indexOf(from), ids.indexOf(to)].sort((x, y) => x - y)
      anchor.current = from
      onPick(new Set(ids.slice(a!, b! + 1)), to)
    } else { anchor.current = to; onPick(new Set([to]), to) }
    last.current = to
  }
  useEffect(() => { if (last.current) list.current?.querySelector(`[data-item="${CSS.escape(last.current)}"]`)?.scrollIntoView({ block: 'nearest' }) }, [picked])

  // Dragged over, from a row's number or from where there are none, or with Ctrl from a row: a box drawn, and all it touches picked (with Ctrl, besides those
  // already) as it's let go. Until then only the box and the rows it covers are seen to change (`covering`): what's picked, and all that
  // hangs on it (the details, so the columns' widths), stays as it was, however the pointer wanders. Escape: as it was. Only clicked
  // where there are none: none picked.
  function sweep(e: PointerEvent, on?: string) {
    const box = list.current, area = box?.closest<HTMLElement>('[data-scroller]'), before = e.ctrlKey || e.metaKey ? [...picked] : []
    const rows = box ? [...box.querySelectorAll<HTMLElement>('[data-item]')] : [], at0 = box?.getBoundingClientRect()
    // (where it was pressed, in the list: it stays there as the list scrolls)
    const from = { x: e.clientX - (at0?.left ?? 0), y: e.clientY - (at0?.top ?? 0) }
    let hit: string[] = [], said = '', drawn = () => {}
    const pointer = e.pointerId
    press(e, {
      slack: 4, scroller: area,
      click: () => { if (on) onClick(e, () => pickByClick(e, on)); else if (!(e.target as Element).closest('[data-item]')) onPick(new Set()) },
      start: () => { document.documentElement.classList.add('dragging'); drawn = startBoxing(pointer); getSelection()?.removeAllRanges() },
      move: ({ x, y }) => {
        const el = box$.current
        if (!box || !area || !el) return
        const r = box.getBoundingClientRect(), a = area.getBoundingClientRect()
        // (to the pointer, as far as the list is seen; below its last row too)
        const to = { x: Math.max(a.left, Math.min(a.right, x)) - r.left, y: Math.max(a.top, Math.min(a.bottom, y)) - r.top }
        const left = Math.min(from.x, to.x), right = Math.max(from.x, to.x), top = Math.min(from.y, to.y), bottom = Math.max(from.y, to.y)
        Object.assign(el.style, { display: 'block', left: `${left}px`, top: `${top}px`, width: `${right - left}px`, height: `${bottom - top}px` })
        hit = rows.filter((row) => { const b = row.getBoundingClientRect(); return b.bottom > top + r.top && b.top < bottom + r.top && b.right > left + r.left && b.left < right + r.left }).map((row) => row.dataset.item!)
        if (said === (said = `on ${hit.join()}`)) return
        setCovering(new Set([...before, ...hit]))
      },
      drop: () => {
        const all = new Set([...before, ...hit])
        if (hit[0]) anchor.current = hit[0]
        onPick(all, hit.at(-1) ?? [...all][0])
      },
      end: () => { if (box$.current) box$.current.style.display = 'none'; setCovering(null); document.documentElement.classList.remove('dragging'); drawn() },
    })
  }

  // What a tap does, done on the click the browser makes of it, not as the finger lifts: done then, what opened would be under the finger
  // by the time that click came, and be clicked itself (a reference opened, and its "Move to trash" pressed, by one tap). The click goes no
  // further. (A mouse's comes to where it was pressed: done at once)
  const clicks = useRef<() => void>(undefined)
  function onClick(e: PointerEvent, act: () => void) {
    if (e.pointerType === 'mouse') return act()
    clicks.current?.()
    const click = (c: MouseEvent) => { off(); c.preventDefault(); c.stopPropagation(); act() }
    const off = () => { clearTimeout(timer); removeEventListener('click', click, { capture: true }); removeEventListener('pointerdown', off, { capture: true }) }
    const timer = setTimeout(off, 1000)
    clicks.current = off
    addEventListener('click', click, { capture: true })
    addEventListener('pointerdown', off, { capture: true })
  }

  // A finger on a phone (dbcat's, the same): held a moment, it's picked (and from then each tap picks one more, or one less); tapped, it's
  // opened. Moved, it's the list that's scrolled: nothing is carried by a finger here
  function touch(e: PointerEvent, id: string) {
    const from = { x: e.clientX, y: e.clientY }
    let held = false
    const timer = setTimeout(() => { held = true; navigator.vibrate?.(12); toggle(id) }, 450)
    const stop = () => { clearTimeout(timer); removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('pointercancel', stop) }
    const move = (m: globalThis.PointerEvent) => { if (Math.hypot(m.clientX - from.x, m.clientY - from.y) > 10) stop() }
    // (held: picked already; a click that came of it is nothing's)
    const up = () => { stop(); onClick(e, held ? () => {} : () => tapped(id)) }
    addEventListener('pointermove', move); addEventListener('pointerup', up); addEventListener('pointercancel', stop)
  }

  // A row pressed: clicked, it's picked; dragged, those picked (it among them) are carried along, to wherever they're let go
  function grab(e: PointerEvent, id: string) {
    if (e.button !== 0) return
    e.stopPropagation()
    if (compact && e.pointerType !== 'mouse') return touch(e, id)
    // (Ctrl held: what it's dragged over is picked, besides those already; clicked, as ever)
    if (e.ctrlKey || e.metaKey) return sweep(e, id)
    const box = list.current!
    let going: string[] = [id]
    drag.start(e, () => {
      const now = latest.current
      if (!now.picked.has(id)) onPick(new Set([id]), id)
      going = now.picked.has(id) ? now.ids.filter((x) => now.picked.has(x)) : [id]
      return { kind: 'items', ids: going }
    }, {
      label: t('dragging'), count: () => going.length, scroller: box.closest<HTMLElement>('[data-scroller]'), click: () => onClick(e, () => pickByClick(e, id)),
      // (the rows themselves, the one pressed first: each by its box, whose class stays as it is (the row's changes as it's picked, and
      // would lose the mark that hides it where it was); and while they're carried, no row glides by motion's layout, only by the drag's)
      // (the opacity motion left on each as it came in taken off first: its copy is then corecat's, see-through, and fades in as it lands)
      carry: () => [...box.querySelectorAll<HTMLElement>('[data-row]:not(.corecat-lifted)')].filter((row) => going.includes(row.dataset.row!)).sort((a, b) => Number(b.dataset.row === id) - Number(a.dataset.row === id))
        .map((row) => { row.style.removeProperty('opacity'); return row }),
    })
  }

  // Columns: widened or narrowed by their edge (the title's too, then as wide as it's made); double-clicked, as they were
  function resize(e: PointerEvent, c: (typeof COLS)[number]) {
    e.preventDefault(); e.stopPropagation()
    // (by hand: no longer fitted, from the widths it has)
    // (fitted till now: each as wide as it is, from there; the title (what the others leave it) the same, as it's had unless it's the one
    // widened, which goes on from as wide as it is now, not as it was before)
    const shownWidth = (e.currentTarget.parentElement?.getBoundingClientRect().width ?? 312) - 12
    if (fitted) { setCols((now) => { const widths = { ...now.widths, ...fitted }; delete widths.title; return { ...now, widths: c.id === 'title' ? { ...widths, title: Math.round(shownWidth) } : widths } }); setFit('set') }
    const from = e.clientX, was = fitted ? (fitted[c.id] ?? Math.round(shownWidth)) : cols.widths[c.id] ?? (c.id === 'title' ? shownWidth : c.width)
    setResizing(true)
    press(e, { slack: 1, end: () => setResizing(false), move: ({ x }) => setCols((now) => ({ ...now, widths: { ...now.widths, [c.id]: Math.max(c.min, Math.round(was + x - from)) } })) })
  }
  const head = (c: (typeof COLS)[number]) => {
    const on = sort.by === c.id
    // (the check's: no heading, nothing to sort or widen)
    if (c.id === 'check' || c.id === 'shared') return <div key={c.id} data-col={c.id} aria-hidden style={cellStyle(c)} />
    return (
      <div key={c.id} data-col={c.id} style={cellStyle(c)} className="relative flex min-w-0 items-center">
        <button
          type="button" title={t(c.label)} aria-label={t(c.label)} onClick={() => onSort({ by: c.id, down: on ? !sort.down : c.id === 'added' || c.id === 'year' })}
          className={cn('hover:text-foreground flex min-w-0 items-center gap-1 text-left transition-colors', on && 'text-foreground', c.id === 'files' && 'mx-auto')}
        >
          {c.id === 'files' ? <Paperclip className="size-3.5" /> : <span className="truncate">{c.id === 'num' ? '#' : t(c.label)}</span>}
          <AnimatePresence initial={false}>
            {on && (
              <motion.span key="arrow" data-arrow={sort.down ? 'down' : 'up'} initial={{ opacity: 0, scale: 0.6, width: 0 }} animate={{ opacity: 1, scale: 1, rotate: turns * 180, width: 12 }} exit={{ opacity: 0, scale: 0.6, width: 0 }} transition={transitions.base} className="grid shrink-0 place-items-center overflow-visible">
                <ArrowUp className="size-3" />
              </motion.span>
            )}
          </AnimatePresence>
        </button>
        {c.id !== 'files' && c.id !== 'num' && <span aria-hidden data-resize={c.id} onPointerDown={(e) => resize(e, c)} onDoubleClick={() => {
          // (the title's own is what's left: it glides to that from as wide as it is now)
          const box = e$.current?.querySelector<HTMLElement>(`[data-col="${c.id}"]`)?.getBoundingClientRect().width
          setEasing(true)
          // (a fraction of what's left can't be glided to: the px it comes to is, then it's that fraction again, where it already is)
          if (c.id === 'title' && box && e$.current) {
            const head = e$.current, css = getComputedStyle(head), widths = css.gridTemplateColumns.split(' ').map(parseFloat), at = shown.findIndex((x) => x.id === 'title')
            // (the tracks have their gaps in them, the title's 12px too)
            const room = head.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight)
            const to = Math.max(c.min, Math.round(room - widths.reduce((sum, w, k) => (k === at ? sum : sum + w), 0)) - 12)
            setCols((now) => ({ ...now, widths: { ...now.widths, title: Math.round(box) - 12 } }))
            requestAnimationFrame(() => requestAnimationFrame(() => setCols((now) => ({ ...now, widths: { ...now.widths, title: to } }))))
            setTimeout(() => setCols((now) => { const widths = { ...now.widths }; delete widths.title; return { ...now, widths } }), 330)
          }
          else setCols((now) => { const widths = { ...now.widths }; delete widths[c.id]; return { ...now, widths } })
          setTimeout(() => setEasing(false), 320)
        }} className="group/edge absolute inset-y-0 right-0 z-10 flex w-3 cursor-col-resize justify-center"><span className="bg-muted-foreground/35 group-hover/edge:bg-primary/60 my-0.5 w-px rounded-full transition-[width,background-color] duration-150 group-hover/edge:w-[3px]" /></span>}
      </div>
    )
  }
  const cell = (c: (typeof COLS)[number], i: Item): ReactNode => {
    const dash = <span className="text-muted-foreground/60">-</span>
    switch (c.id) {
      case 'num': return <span data-number className="text-muted-foreground w-full cursor-ns-resize text-right text-xs tabular-nums select-none" onPointerDown={(e) => { if (e.button) return; e.stopPropagation(); sweep(e) }}>{numbers.get(i.id)}</span>
      case 'title': return (
        <span className="flex min-w-0 flex-1 items-center">
          {/* (room at its end for the fade: over the room, until it's too long, then over its words) */}
          <span className={cn('min-w-0 pr-5 font-medium', FADE, !i.csl.title && 'text-muted-foreground italic')}><ChangingText text={i.csl.title || t('untitled')} /></span>
          {/* (its address, opened from here) */}
          {i.csl.URL && <a data-url href={i.csl.URL} target="_blank" rel="noopener noreferrer" aria-label={t('openUrl')} onPointerDown={(e) => e.stopPropagation()} onClick={(e) => e.stopPropagation()} className="text-muted-foreground/70 hover:text-primary/70 hover:bg-primary/10 relative z-10 -my-0.5 -ml-3.5 grid size-6 shrink-0 place-items-center rounded-md transition-colors duration-150"><Link2 className="size-3.5" /></a>}
        </span>
      )
      case 'shared': return <SharedMark i={i} />
      case 'check': { const k = checkedOf(i), v = k && (k.own ?? k.result.verdict); if (!v) return <span />; const { icon: Icon, ink } = LOOKS[v]; return <span data-verdict={v} title={t(`ref_${v}`)} className={cn('grid place-items-center', ink)}><Icon className="size-3.5" /></span> }
      case 'authors': return <span className={cn('text-muted-foreground min-w-0 flex-1', FADE)}>{authorsOf(i.csl) ? <ChangingText text={authorsOf(i.csl)} /> : dash}</span>
      case 'year': return <span className="text-muted-foreground tabular-nums">{yearOf(i.csl) || dash}</span>
      case 'source': { const s = i.csl['container-title'] ?? i.csl.publisher ?? ''; return <span className={cn('text-muted-foreground min-w-0 flex-1 italic', FADE)}>{s ? <ChangingText text={s} /> : dash}</span> }
      case 'tags': return <span className={cn('flex min-w-0 flex-1 gap-1', FADE)}>{i.tags.length ? i.tags.map((tg) => <span key={tg} className="bg-secondary shrink-0 rounded-full px-1.5 text-[11px] leading-5">{tg}</span>) : dash}</span>
      case 'type': return <span className="text-muted-foreground truncate text-xs">{typeName(i.csl.type)}</span>
      case 'added': return <span className="text-muted-foreground text-xs tabular-nums">{new Date(i.added).toLocaleDateString()}</span>
      case 'files': return <span className="text-muted-foreground grid w-full place-items-center">{i.files.length > 0 ? <Paperclip className="size-3.5" aria-label={t('hasFiles')} /> : null}</span>
    }
  }
  const rowClass = (on: boolean) => cn('mx-1.5 cursor-default rounded-md select-none py-1.5 pl-2.5 text-sm transition-[background-color,opacity] duration-200', compact ? 'flex items-center py-2.5 pr-1' : 'grid items-center pr-[62px]', on ? 'bg-selected' : 'hover:bg-accent/60')

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {tip.tip}
      {!compact && (
        <div ref={e$} style={grid} data-easing={!resizing || undefined} className="text-muted-foreground relative grid h-8 shrink-0 items-center border-b pr-[68px] pl-4 text-xs font-medium">
          {shown.map(head)}
          <button
            type="button" aria-pressed={fit === 'fit'} aria-label={t('columnsFit')} title={t('columnsFit')} onClick={toggleFit}
            className={cn('absolute right-9 grid size-6 place-items-center rounded-md transition-colors', fit === 'fit' ? 'bg-primary/15 text-primary' : 'hover:bg-accent hover:text-foreground')}
          ><MoveHorizontal className="size-3.5" /></button>
          <ButtonMenu label={t('columns')} items={COLS.filter((c) => c.id !== 'title').map((c) => ({ label: t(c.label), icon: cols.shown.includes(c.id) ? Check : () => <span className="size-4" />, run: () => toggleColumn(c.id) }))}>
            <button type="button" aria-label={t('columns')} title={t('columns')} className="hover:bg-accent hover:text-foreground absolute right-2 grid size-6 place-items-center rounded-md transition-colors"><Columns3 className="size-3.5" /></button>
          </ButtonMenu>
        </div>
      )}
      <MenuOn on={!(compact && isCoarse())} groups={() => menu(menuFor ?? picked)}>
        <div
          data-list-area className="relative flex min-h-0 flex-1 flex-col"
          onContextMenuCapture={(e) => {
            const id = (e.target as Element).closest<HTMLElement>('[data-item]')?.dataset.item
            // (a phone: no menu by holding (holding picks; each row has a button for its menu), nor the browser's own)
            if (compact && isCoarse() && !(e.target as Element).closest('input, textarea, a')) return e.preventDefault()
            // (a narrow window, right-clicked: its menu, for it, without it picked)
            if (compact) return setMenuFor(id && !picked.has(id) ? new Set([id]) : null)
            setMenuFor(null)
            if (id && !picked.has(id)) { last.current = anchor.current = id; onPick(new Set([id]), id) }
          }}
          // (pressed where there are none, below them too: dragged, a range; clicked, none picked)
          onPointerDown={(e) => { if (compact && e.pointerType !== 'mouse') return; if (e.button === 0 && !(e.target as Element).closest('[data-item], [data-folder], [data-found-online], button, input, [data-scroll-thumb]')) sweep(e) }}
        >
          <AnimatePresence mode="wait" initial={false}>
            {items.length || folders.length || online ? (
              <motion.div key="list" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.fast} className="flex min-h-0 flex-1 flex-col">
                <ScrollArea ref={scroller} className="flex-1" label={t('references')}>
                  <AnimatePresence initial={false}>
                    {online && <Appear key="head"><SectionHead count={items.length}>{t('inLibrary')}</SectionHead></Appear>}
                    {online && !items.length && <Appear key="none"><p className="text-muted-foreground px-4 py-1 text-sm">{t('noMatch')}</p></Appear>}
                  </AnimatePresence>
                  <div ref={list} role="listbox" aria-multiselectable aria-label={t('references')} tabIndex={0} onKeyDown={key} className={cn('relative flex flex-col pt-1 outline-none', online ? 'pb-2' : 'min-h-full pb-16')}>
                    <AnimatePresence initial={shownOnce.current}>
                      {folders.map(({ collection: c, count }) => (
                        <motion.div key={`f ${c.id}`} layout="position" {...COME} exit={GONE} className="overflow-hidden" transition={transitions.base}>
                          <MenuOn on={!(compact && isCoarse())} groups={() => folderMenu(c)}>
                            <div
                              data-folder={c.id} data-drop={`collection ${c.id}`} role="button" tabIndex={-1} aria-disabled={selecting || undefined} onClick={() => { if (!selecting) onFolder(c.id) }} style={grid} data-easing={!resizing || undefined}
                              className={cn('hover:bg-accent/60 data-[drop-into]:bg-primary/15 data-[drop-into]:ring-primary/50 mx-1.5 cursor-default items-center rounded-md py-1.5 pl-2.5 text-sm transition-[background-color,box-shadow] duration-200 data-[drop-into]:ring-2', compact ? 'flex gap-2 pr-1 aria-disabled:opacity-50' : 'grid pr-[62px]')}
                            >
                              {/* (its icon in the number's column, at the numbers' right edge: the cell's room after it as theirs) */}
                              {!compact && cols.shown.includes('num') ? <span className="flex justify-end" style={cellStyle(COLS[0]!)}><Folder className="text-primary size-4" /></span> : <Folder className="text-primary size-4 shrink-0" />}
                              {/* (its name where the references' titles are: past the number's column and the check's, if shown) */}
                              <span className="flex min-w-0 items-center gap-2" style={compact ? undefined : { gridColumn: `${Math.max(1, cols.shown.indexOf('title') + 1)} / -1` }}>
                                <FadeText className="flex-1 font-medium">{c.name}</FadeText>
                                <span className="text-muted-foreground text-xs tabular-nums">{count}</span>{!compact && <ChevronRight className="text-muted-foreground size-3.5" />}
                              </span>
                              {compact && <RowMenu label={c.name} items={folderMenu(c).flat()} hidden={selecting} />}
                            </div>
                          </MenuOn>
                        </motion.div>
                      ))}
                      {items.map((i) => {
                        const on = (covering ?? picked).has(i.id), source = i.csl['container-title'] ?? i.csl.publisher ?? ''
                        return (
                          <motion.div key={i.id} data-key={i.id} data-row={i.id} layout={moving ? false : 'position'} {...COME} exit={{ ...GONE, x: -24 }} className="overflow-hidden" transition={{ ...transitions.base, layout: transitions.base }}>
                            <div data-item={i.id} onPointerEnter={(e) => tip.enter(e, i)} onPointerMove={(e) => tip.move(e, i)} onPointerLeave={tip.leave} data-easing={!resizing || undefined} data-elsewhere={changedElsewhere(i.id) ? String(i.modified) : undefined} role="option" aria-selected={on} onPointerDown={(e) => grab(e, i.id)} style={grid} className={rowClass(on)}>
                              {compact ? (
                                <>
                                  {/* (its box comes in from nothing as picking starts; the row's own taps see to it) */}
                                  <Checkbox data-pick-box checked={on} tabIndex={-1} aria-hidden style={{ width: selecting ? 16 : 0, marginRight: selecting ? 10 : 0, opacity: selecting ? 1 : 0, borderWidth: selecting ? undefined : 0 }} className="bg-card pointer-events-none shrink-0 overflow-hidden transition-[width,margin,opacity,background-color] duration-200" />
                                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                                    <span className={cn('line-clamp-2 min-w-0 font-medium', !i.csl.title && 'text-muted-foreground italic')}><SharedMark i={i} inline />{i.csl.title || t('untitled')}</span>
                                    <span className="text-muted-foreground flex min-w-0 items-center gap-1.5 text-xs">
                                      <span className="truncate">{[authorsOf(i.csl), yearOf(i.csl), source].filter(Boolean).join(' · ') || '-'}</span>{i.files.length > 0 && <Paperclip className="size-3 shrink-0" />}
                                    </span>
                                  </span>
                                  <RowMenu label={i.csl.title || t('untitled')} items={menu(new Set([i.id])).flat()} hidden={selecting} />
                                </>
                              ) : shown.map((c) => <span key={c.id} data-cell={c.id} style={cellStyle(c)} className="flex min-w-0 overflow-hidden">{cell(c, i)}</span>)}
                            </div>
                          </motion.div>
                        )
                      })}
                    </AnimatePresence>
                    <div ref={box$} aria-hidden data-box className="corecat-marquee" style={{ position: 'absolute', display: 'none' }} />
                  </div>
                  <AnimatePresence initial={false}>{online && <Appear key="online" className="border-t px-1.5"><div className="pb-16">{online}</div></Appear>}</AnimatePresence>
                </ScrollArea>
              </motion.div>
            ) : empty}
          </AnimatePresence>
        </div>
      </MenuOn>
    </div>
  )
}

/** A right click's menu, where there's one */
function MenuOn({ on, groups, children }: { on: boolean; groups: () => MenuItem[][]; children: ReactNode }) {
  return on ? <ActionMenu groups={groups}>{children}</ActionMenu> : <>{children}</>
}

/** A row's menu on a phone, a press away: what a right click gives elsewhere (gone while picking: the bar has it then) */
function RowMenu({ label, items, hidden }: { label: string; items: MenuItem[]; hidden: boolean }) {
  return (
    <span onPointerDown={(e) => e.stopPropagation()} onClick={(e) => e.stopPropagation()} inert={hidden} className={cn('-my-1 ml-1 shrink-0 transition-opacity duration-200', hidden && 'opacity-0')}>
      <ButtonMenu label={label} items={items}>
        <button type="button" data-row-menu aria-label={t('more')} className="text-muted-foreground active:bg-accent grid size-9 place-items-center rounded-md"><MoreVertical className="size-4" /></button>
      </ButtonMenu>
    </span>
  )
}

/** How wide each column (but the numbers, the check and the attachments') is to be for what's shown in it now, and its heading, in
 * `room`: each as wide as its widest if they all fit (the title has what's left); else none wider than its share of what's left by
 * those narrower, the title as one of them (so a long title doesn't leave the others cramped, nor they it) */
function fittedWidths(items: Item[], ids: Col[], room: number): Partial<Record<Col, number>> {
  const some = items.slice(0, 600), wants: { id: Col; min: number; most: number }[] = []
  for (const id of ids) {
    const c = COLS.find((x) => x.id === id)!
    if (id === 'num' || id === 'check' || id === 'shared' || id === 'files') continue
    let most = textWidth(t(c.label), '500 12px') + 16 // (and the arrow, sorted by it)
    for (const i of some) {
      const w = id === 'title' ? textWidth(i.csl.title || t('untitled'), '500 14px') + (i.csl.URL ? 24 : 0) : id === 'authors' ? textWidth(authorsOf(i.csl), '14px') : id === 'year' ? textWidth(yearOf(i.csl) || '-', '14px') : id === 'source' ? textWidth(i.csl['container-title'] ?? i.csl.publisher ?? '-', 'italic 14px')
        : id === 'tags' ? i.tags.reduce((sum, tg, k) => sum + textWidth(tg, '11px') + 12 + (k ? 4 : 0), 0) : id === 'type' ? textWidth(typeName(i.csl.type), '12px') : textWidth(new Date(i.added).toLocaleDateString(), '12px')
      if (w > most) most = w
    }
    // (those that fade out at their end: room for the fade too)
    wants.push({ id, min: c.min, most: Math.ceil(most + (id === 'authors' || id === 'source' || id === 'tags' || id === 'title' ? 22 : 4)) })
  }
  const out: Partial<Record<Col, number>> = {}
  let left = room
  wants.sort((a, b) => a.most - b.most).forEach((w, k, all) => {
    const width = Math.max(w.min, Math.min(w.most, Math.floor(left / (all.length - k))))
    left -= width
    if (w.id !== 'title') out[w.id] = width
  })
  return out
}

// (how wide a text is in the list's font)
let pen: CanvasRenderingContext2D | null = null
function textWidth(text: string, font: string) {
  pen ??= document.createElement('canvas').getContext('2d')!
  pen.font = `${font} ${getComputedStyle(document.body).fontFamily}`
  return pen.measureText(text).width
}

/** A reference in a shared collection's bundle (the others in it have it too, unlike one of the account's own, a copy of it, say): a small
 *  people mark before its title, naming the shared collection (its tooltip) */
function SharedMark({ i, inline }: { i: Item; inline?: boolean }) {
  // (in its column (a row's cell); on a phone, before its title)
  // (only while it's shared with someone else, in it or asked, as the sidebar's mark and the heading's people button: everyone let go,
  // or gone, it's the account's alone again, unmarked)
  const rows = useShareLive(live).rows
  const root = i.share ? sharedIn(i) : undefined
  if (!i.share || !sharedWithOthers(rows.find((r) => r.id === i.share))) return null
  return (
    <span data-shared={i.share} title={t('sharedIn', { name: root?.name ?? '' })} aria-label={t('sharedIn', { name: root?.name ?? '' })}
      className={cn('text-primary/75 shrink-0', inline ? 'mr-1 inline-grid align-[-2px]' : 'grid w-full place-items-center')}>
      <Users className="size-3.5" />
    </span>
  )
}
