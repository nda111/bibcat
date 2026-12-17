// Related works, drawn: the few that matter most around a paper (or of a collection), as cards that read without pressing anything. Places
// mean something, always the same: "By time", what came before to what came after, with a line for each step of the way (lineage.ts); "By
// topic", the same cards in named groups (groups.ts). From one to the other, and as another is put in the middle, each card glides to its
// place. The list (Related.tsx, whose window this is in) says the same, for keys and a screen reader.
import { Button } from '@corecat/ui/components/button'
import { CrossFade } from '@corecat/ui/components/cross-fade'
import { Resizes } from '@corecat/ui/components/resizes'
import { RollingNumber } from '@corecat/ui/components/rolling-number'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { Spinner } from '@corecat/ui/components/spinner'
import { transitions } from '@corecat/ui/motion'
import { cn } from 'cn'
import { Check, ChevronLeft, ChevronRight, ExternalLink, Focus, Plus } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { groupsOf } from './groups'
import { t } from './i18n'
import type { Item } from './library'
import { byField, byTime, byTopic, byWindow, choose, chooseAmong, citesAmong, line, MARGIN, SLOTS, startOf, steps, timeline } from './lineage'
import { asShown, find, findAll, more, Trouble, wide, type Work } from './related'
import type { Field } from './strands'
import { byWhom, many, Sorry, type Drawn } from './Related'

/** All that's known of it: the one in the middle, what's before and after it; or, none in the middle, the papers */
type Known = { centre?: Work; refs: Work[]; cites: Work[]; all: Work[]; left: number }
const GLIDE = { duration: 0.6, ease: [0.3, 0.05, 0.1, 1] } as const
/** A year's span, each digit turning on its own as it changes, as a dial (corecat's RollingNumber, one to a digit) */
function Dial({ text }: { text: string }) {
  return <><span className="sr-only">{text}</span><span aria-hidden className="inline-flex">{[...text].map((c, k) => /\d/.test(c) ? <RollingNumber key={k} value={Number(c)} /> : <span key={k} className="whitespace-pre">{c}</span>)}</span></>
}

/** A strand's colour, light and dark (the eighth: Others) */
export const HUES = ['light-dark(#2563eb,#7aa7ff)', 'light-dark(#c2410c,#fb923c)', 'light-dark(#7c3aed,#b69cff)', 'light-dark(#0f766e,#2dd4bf)', 'light-dark(#be185d,#f472b6)', 'light-dark(#a16207,#facc15)', 'light-dark(#4d7c0f,#a3e635)', 'light-dark(#78716c,#a8a29e)']

// The Field's strands, worked out away from the page (strands.worker.ts)
let worker: Worker | null = null, asked = 0
const waiting = new Map<number, { done: (f: Field) => void; fail: (e: Error) => void }>()
function strandsOf(works: (Work & { abstract?: string })[], centre: string, n: number): Promise<Field> {
  worker ??= Object.assign(new Worker(new URL('./strands.worker.ts', import.meta.url), { type: 'module' }), {
    onmessage: (e: MessageEvent<{ id: number; field?: Field; error?: string }>) => { const w = waiting.get(e.data.id); waiting.delete(e.data.id); if (e.data.field) w?.done(e.data.field); else w?.fail(new Error(e.data.error)) },
  })
  const id = ++asked
  return new Promise((done, fail) => { waiting.set(id, { done, fail }); worker!.postMessage({ id, works, centre, n }) })
}
/** The field round a paper: its strands, and those shown, of the year that counts */
async function fieldOf(of: Drawn, lots: boolean, signal: AbortSignal) {
  if (!('source' in of)) return null
  const entry = await find(of.source, signal), all = await wide(entry, signal), field = await strandsOf(all, entry.work.id, lots ? 56 : 36)
  signal.throwIfAborted()
  const at = new Map(all.map((w) => [w.id, w])), shown = await asShown(field.shown.flatMap((id) => at.get(id) ?? []), signal)
  const into = new Map<string, number>(), ids = new Set(all.map((w) => w.id))
  for (const w of all) for (const r of w.refs ?? []) if (ids.has(`W${r}`)) into.set(`W${r}`, (into.get(`W${r}`) ?? 0) + 1)
  return { field, works: shown, centre: entry.work, into }
}

async function know(of: Drawn, signal: AbortSignal): Promise<Known> {
  if ('items' in of) { const { works, left } = await findAll(of.items, signal); return { refs: [], cites: [], all: works, left } }
  const entry = await find(of.source, signal), [refs, cites] = await Promise.all([more(entry, 'refs', 'cited', signal, true), more(entry, 'cites', 'cited', signal, true)])
  return { centre: entry.work, refs: refs.list, cites: cites.list, all: [], left: 0 }
}

/** The drawing of what the window is of (Related.tsx), by time or by topic; `unpick`: what's picked let go of (true: it was) */
export function Picture({ of, view: asked$, unpick, own, onAdd, onShow, onInto }: { of: Drawn; view: 'time' | 'topic' | 'field'; unpick: RefObject<() => boolean>; own: (w: Work) => Item | undefined; onAdd: (works: Work[]) => void; onShow: (id: string) => void; onInto: (work: Work) => void }) {
  const [known, setKnown] = useState<Known | null>(null), [trouble, setTrouble] = useState<Trouble | null>(null), [finding, setFinding] = useState(true), [round, setRound] = useState(0)
  const layoutWas = useRef<'time' | 'topic' | null>(null)
  // (the time view's window over the years: 0 as it opens, < and > a state either way; lineage.ts, startOf)
  const [o, setO] = useState(0), holding = useRef<{ col: number; y: number } | null>(null)
  useEffect(() => setO(0), [of])
  const [lots, setLots] = useState(false), [picked, setPicked] = useState<string | null>(null), [over, setOver] = useState<string | null>(null), [width, setWidth] = useState(0), area = useRef<HTMLDivElement>(null), [born] = useState(() => performance.now()), drawnOnce = useRef<boolean>(null)
  useEffect(() => {
    const stop = new AbortController()
    setFinding(true); setTrouble(null)
    know(of, stop.signal).then((k) => { if (!stop.signal.aborted) { setKnown(k); setPicked(null); setOver(null); setFinding(false) } }, (e) => { if (!stop.signal.aborted) { setTrouble(e instanceof Trouble ? e : new Trouble('failed')); setFinding(false) } })
    return () => stop.abort()
  }, [of, round])
  // (unseen, behind the list: as wide as it was. The window's room, not the drawing's, which may be wider: the Field, through time)
  const room = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const seen = new ResizeObserver(([e]) => { const pad = innerWidth >= 640 ? 64 : 32, w = Math.floor(e!.contentRect.width) - pad; if (w > 0) setWidth(w) })
    seen.observe(room.current!)
    return () => seen.disconnect()
  }, [])
  useEffect(() => { unpick.current = () => { if (picked) setPicked(null); return !!picked } })
  // the Field: asked for only once it's looked at (three questions more), and worked out away from the page
  const [field, setField] = useState<Awaited<ReturnType<typeof fieldOf>> | null>(null), [fieldTrouble, setFieldTrouble] = useState<Trouble | null>(null), [fieldFor, setFieldFor] = useState('')
  const wantField = asked$ === 'field' && 'source' in of, fieldKey = `${round} ${lots}`
  useEffect(() => {
    if (!wantField || fieldFor === fieldKey) return
    const stop = new AbortController()
    setFieldTrouble(null)
    fieldOf(of, lots, stop.signal).then((f) => { if (!stop.signal.aborted) { setField(f); setFieldFor(fieldKey) } }, (e) => { if (!stop.signal.aborted) setFieldTrouble(e instanceof Trouble ? e : new Trouble('failed')) })
    return () => stop.abort()
  }, [wantField, fieldKey, of])
  useEffect(() => { setField(null); setFieldFor('') }, [of])
  // (till the field's there, what's there stays: the cards glide to it as it comes)
  const view = asked$ === 'field' && !field ? (layoutWas.current ?? 'time') : asked$

  const narrow = width < 720
  // which are drawn, who cites whom, the steps, the groups
  const drawn = useMemo(() => {
    if (!known) return null
    if (view === 'field' && field) { const who = citesAmong(field.works); return { works: field.works, who, way: field.field.trunk, groups: [], strands: field.field.strands, more: !lots, left: 0 } }
    const { centre, refs, cites, all } = known
    if (centre) {
      const tied = (works: Work[]) => citesAmong(works, { id: centre.id, refs: new Set(refs.map((w) => w.id)), cites: new Set(cites.map((w) => w.id)) })
      // (by time, on a computer: all the columns the window slides over, eight each way at most)
      if (view === 'time' && !narrow) {
        const per = lots ? 5 : 3, { before, after } = choose(centre, refs, cites, per * 16), b = before.slice(0, per * 8), a = after.slice(0, per * 8), works = [...b, centre, ...a], who = tied(works), way = steps(who)
        return { works, who, way, groups: [], more: refs.length + cites.length > 12, left: 0, line: timeline(centre, b, a, per, who) }
      }
      const { before, after } = choose(centre, refs, cites, lots ? 20 : 10), works = [...before, centre, ...after], who = tied(works)
      return { works, who, way: steps(who), groups: groupsOf(works, [...refs, ...cites]), more: refs.length + cites.length > 10, left: 0 }
    }
    const { some, tied } = chooseAmong(all, lots ? 24 : 12), who = citesAmong(some)
    return { works: some, who, way: steps(who), groups: groupsOf(some, all), more: tied > 12, left: known.left + all.length - tied }
  }, [known, lots, view, field, narrow])
  const centre = view === 'field' && field ? field.centre.id : known?.centre?.id
  const layout = useMemo(() => (drawn?.works.length && width ? (view === 'field' && field ? byField(drawn.works, field.field.strands, drawn.who, field.into, width) : view === 'time' && 'line' in drawn && drawn.line ? byWindow(drawn.line.cols, startOf(o, drawn.line.at, drawn.line.cols.length), width, drawn.way) : view === 'time' ? byTime(drawn.works, drawn.who, drawn.way, width, centre) : byTopic(drawn.works, drawn.groups, width, t('lineageOthers'))) : null), [drawn, width, view, centre, field, o])
  // (in the five columns, where the time view is a window; else all are)
  const seen = (id: string) => { const b = layout?.boxes.get(id); return !b || view !== 'time' || !layout || (b.x + b.w > 0 && b.x < layout.width) }
  const at = over ?? picked, tied = useMemo(() => {
    if (!at || !drawn) return null
    const to = drawn.who.get(at) ?? new Set<string>(), by = new Set([...drawn.who].filter(([, x]) => x.has(at)).map(([id]) => id))
    return { to, by }
  }, [at, drawn])
  const lines: [string, string][] = (!drawn ? [] : at && tied ? [...[...tied.to].map((b): [string, string] => [at, b]), ...[...tied.by].map((a): [string, string] => [a, at])] : []).filter(([a, b]) => seen(a) && seen(b))
  const one = picked ? drawn?.works.find((w) => w.id === picked) : undefined, mine = one && own(one), why = one && drawn && { to: drawn.who.get(one.id)!.size, by: [...drawn.who.values()].filter((x) => x.has(one.id)).length }
  // (cited before it came out, as a preprint: such a line goes back in time)
  const year = new Map(drawn?.works.map((w) => [w.id, w.year ?? 0])), back = (a: string, b: string) => view === 'time' && year.get(b)! > year.get(a)!, backs = !!drawn && view === 'time' && (at ? lines : drawn.way).some(([a, b]) => back(a, b))
  // (known already as it's first looked at: there at once, under the list fading away)
  if (layout && drawnOnce.current === null) drawnOnce.current = performance.now() - born < 200
  const atOnce = !!drawnOnce.current
  // (the places changed: the lines come once the cards are there)
  const places = `${view} ${width} ${lots} ${centre ?? ''} ${drawn?.works.length}`
  const dial = view === 'time' && !!layout && !layout.down
  layoutWas.current = view === 'field' ? layoutWas.current : view
  const getting = asked$ === 'field' && !field && !fieldTrouble
  // (more of the past: the drawing grew at the left; held where it was, then it slides there. More of the future: it slides to the right)
  // (as it slides, what's in the middle keeps its height on the screen: the paper, or once it's gone, the column nearest it)
  // (the window's lines, drawn along the columns as they'd lie unslid, and slid with them)
  const along = useMemo(() => layout?.shift === undefined ? null : { ...layout, boxes: new Map([...layout.boxes].map(([k, b]) => [k, { ...b, x: b.x + layout.shift! }])) }, [layout])
  const strip = drawn && 'line' in drawn ? drawn.line : undefined, start = strip ? startOf(o, strip.at, strip.cols.length) : 0
  const can = (way: -1 | 1) => !!strip && !finding && startOf(o + way, strip.at, strip.cols.length) !== start
  const go = (way: -1 | 1) => {
    if (!strip || !layout) return
    const next = startOf(o + way, strip.at, strip.cols.length), col = Math.max(next, Math.min(strip.at, next + SLOTS - 1))
    holding.current = { col, y: layout.boxes.get(strip.cols[col]![0]!.id)!.y }
    setO(o + way)
  }
  useLayoutEffect(() => {
    const h = holding.current, box = room.current?.querySelector<HTMLElement>('[data-scroller]')
    if (!h || !layout || !strip || !box) return
    holding.current = null
    const by = layout.boxes.get(strip.cols[h.col]![0]!.id)!.y - h.y
    if (Math.abs(by) > 1) box.scrollTo({ top: Math.max(0, box.scrollTop + by), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
  }, [layout])
  // (the Field: scrolled to the paper in the middle as it's first drawn)
  const scrolledTo = useRef('')
  useEffect(() => {
    if (view !== 'field' || !layout || !centre || scrolledTo.current === places) return
    scrolledTo.current = places
    // (once the cards have glided there, and only if it isn't in sight)
    const b = layout.boxes.get(centre), box = room.current?.querySelector<HTMLElement>('[data-scroller]')
    if (!b || !box) return
    const later = setTimeout(() => { const top = b.y + 16, seen = top >= box.scrollTop && top + b.h <= box.scrollTop + box.clientHeight; if (!seen) box.scrollTo({ top: Math.max(0, top + b.h / 2 - box.clientHeight / 2), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' }) }, 650)
    return () => clearTimeout(later)
  }, [view, layout, centre, places])

  return (
    <div ref={room} data-lineage className="relative flex min-h-0 flex-1 flex-col">
      <div className="relative flex min-h-0 flex-1 flex-col">
      <ScrollArea className="min-h-0 flex-1" sideways>
        <div className="w-max min-w-full px-4 py-4 sm:px-8">
          {/* (a phone's: the strands' colours, above) */}
          <AnimatePresence initial={false}>
            {view === 'field' && layout?.down && layout.lanes && (
              <motion.div key="key" data-key initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="max-w-[calc(100vw-2rem)] overflow-hidden">
                <div className="flex flex-wrap gap-x-3 gap-y-1.5 pb-4 text-xs font-medium">{layout.lanes.map((l) => <span key={l.key} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: HUES[l.hue] }} />{l.name ?? t('lineageOthers')}</span>)}</div>
              </motion.div>
            )}
          </AnimatePresence>
          <div ref={area} data-view={view} data-ready={layout && !finding ? places : undefined} className={cn('relative transition-opacity duration-300', ((finding && known) || getting) && 'opacity-50', strip && view === 'time' && 'overflow-x-clip')} style={{ clipPath: strip && view === 'time' ? `inset(-12px ${MARGIN - 6}px)` : undefined, height: layout?.height, width: layout && layout.width > width ? layout.width : undefined }} onClick={(e) => { if (e.target === e.currentTarget) setPicked(null) }}>
            {trouble && !known ? <Sorry trouble={trouble} onAgain={trouble.why === 'nothing' || trouble.why === 'unknown' ? undefined : () => setRound((n) => n + 1)} />
              : !known ? <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2, delay: 0.25 }} className="text-muted-foreground flex items-center justify-center gap-2 py-24 text-sm"><Spinner /> {t('lineageFinding')}</motion.p>
              : drawn!.works.length < 2 ? <p data-nothing className="text-muted-foreground py-24 text-center text-sm break-keep">{t(centre ? 'lineageNone' : 'lineageNoTies')}</p> : null}
            {layout && drawn && drawn.works.length > 1 && (
              <>
                <AnimatePresence initial={!atOnce}>
                  {/* (what the places mean: the years, or the groups' names) */}
                  <motion.div key={places} initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: 0.3, delay: 0.25 } }} exit={{ opacity: 0, transition: { duration: 0.15 } }} className="pointer-events-none absolute inset-0">
                    {(view === 'time' || view === 'field') && !layout.down && <span aria-hidden className="bg-border absolute inset-x-0 top-7 h-px" />}
                    {/* (the Field's lanes: a band each, faintly in its colour) */}
                    {view === 'field' && !layout.down && layout.lanes?.map((l, k) => <span key={l.key} data-lane={l.name ?? ''} className="absolute inset-x-0 rounded-lg" style={{ top: l.y, height: l.h, background: `color-mix(in oklab, ${HUES[l.hue]} ${k % 2 ? 4 : 7}%, transparent)` }} />)}
                    {!dial && layout.heads.map((h) => view === 'time' || view === 'field'
                      ? <span key={h.key} data-head data-text={h.text} className={cn('absolute text-xs tabular-nums', layout.down ? 'text-muted-foreground font-medium' : 'text-center font-semibold')} style={{ left: h.x, top: h.y, width: h.w }}>{h.text}</span>
                      : <span key={h.key} data-head className="absolute flex items-baseline gap-1.5 border-b pb-1.5 text-sm font-semibold" style={{ left: h.x, top: h.y + 8, width: h.w }}><span className="truncate" title={h.text}>{h.text}</span><span className="text-muted-foreground text-xs font-normal tabular-nums">{h.n}</span></span>)}
                    <svg aria-hidden width={layout.width} height={layout.height} className="absolute inset-0 overflow-visible">
                      {/* (the window over the years: only lines among its five columns; each glides with its cards, and fades in or out as a column comes or goes) */}
                      {view === 'time' && strip && along && (
                        <motion.g initial={false} animate={{ x: -(layout.shift ?? 0) }} transition={GLIDE}>
                          {drawn.way.map(([a, b]) => <motion.path key={`${a} ${b}`} data-step data-seen={(seen(a) && seen(b)) || undefined} initial={false} animate={{ opacity: seen(a) && seen(b) ? (at ? 0.15 : 1) : 0 }} transition={{ duration: 0.35 }} d={line(along, b, a)} fill="none" strokeWidth={1.75} strokeDasharray={back(a, b) ? '5 4' : undefined} className="stroke-muted-foreground/60" />)}
                          {lines.map(([a, b]) => <motion.path key={`${a} ${b}`} data-cites initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2 }} d={line(along, b, a)} fill="none" strokeWidth={2} strokeDasharray={back(a, b) ? '5 4' : undefined} className="stroke-primary" />)}
                        </motion.g>
                      )}
                      {(view === 'field' || (view === 'time' && !strip)) && drawn.way.map(([a, b]) => <path key={`${a} ${b}`} data-step d={line(layout, b, a)} fill="none" strokeWidth={1.75} strokeDasharray={back(a, b) ? '5 4' : undefined} className={cn('stroke-muted-foreground/60 transition-opacity duration-200', at && 'opacity-15')} />)}
                      {!(view === 'time' && strip) && lines.map(([a, b]) => <motion.path key={`${a} ${b}`} data-cites initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2 }} d={line(layout, b, a)} fill="none" strokeWidth={2} strokeDasharray={back(a, b) ? '5 4' : undefined} className="stroke-primary" />)}
                    </svg>
                  </motion.div>
                </AnimatePresence>
                {/* (the years at the top, on a computer: each stays with its column, gliding with it; a digit that changes turns as a dial) */}
                {dial && (
                  <AnimatePresence initial={false}>
                    {layout.heads.map((h) => <motion.span key={h.key} data-head data-text={h.text} className="pointer-events-none absolute top-0 left-0 text-center text-xs font-semibold tabular-nums" initial={{ opacity: 0, x: h.x, width: h.w }} animate={{ opacity: 1, x: h.x, width: h.w }} exit={{ opacity: 0, transition: { duration: 0.15 } }} transition={{ ...GLIDE, opacity: { duration: 0.25, delay: 0.2 } }}><Dial text={h.text} /></motion.span>)}
                  </AnimatePresence>
                )}
                {/* (the lanes' names: where it scrolls through time, they stay at the left; on a phone, a key above) */}
                {view === 'field' && layout.lanes && !layout.down && (
                  <div aria-hidden className="bg-background pointer-events-none sticky left-0 z-20 -ml-4 h-full w-[136px] border-r sm:-ml-8 sm:w-[150px]" style={{ height: layout.height }}>
                      {layout.lanes.map((l) => <motion.span key={l.key} data-lane-name initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.3, delay: 0.25 }} className="absolute left-0 flex w-full items-start gap-1.5 py-1.5 pr-2 pl-4 text-xs font-semibold sm:pl-8" style={{ top: l.y + 6 }}><span className="mt-1 size-2 shrink-0 rounded-full" style={{ background: HUES[l.hue] }} /><span className="line-clamp-3 break-words">{l.name ?? t('lineageOthers')}</span></motion.span>)}
                    </div>
                )}
                <AnimatePresence initial={!atOnce}>
                  {drawn.works.map((w) => {
                    const b = layout.boxes.get(w.id)!, out = !!strip && view === 'time' && (b.x + b.w < 0 || b.x > layout.width), mid = w.id === centre, here = own(w), dim = !!at && at !== w.id && !tied!.to.has(w.id) && !tied!.by.has(w.id)
                    return (
                      <motion.button
                        key={w.id} type="button" inert={out || undefined} data-out={out || undefined} data-card={w.id} data-middle={mid || undefined} aria-pressed={picked === w.id} aria-label={[mid && t('lineageHere'), w.title, byWhom(w), w.year, here && t('inLibraryShort')].filter(Boolean).join(', ')} title={w.title}
                        initial={{ opacity: 0, x: b.x, y: b.y + 10, width: b.w, height: b.h }} animate={{ opacity: dim ? 0.4 : 1, x: b.x, y: b.y, width: b.w, height: b.h }} exit={{ opacity: 0, scale: 0.96, transition: transitions.fast }} transition={{ ...GLIDE, opacity: { duration: 0.2 } }}
                        onClick={() => setPicked(picked === w.id ? null : w.id)} onDoubleClick={() => { if (!mid) onInto(w) }}
                        onPointerEnter={(e) => { if (e.pointerType === 'mouse' && matchMedia('(hover: hover)').matches) setOver(w.id) }} onPointerLeave={() => setOver(null)}
                        style={view === 'field' && layout.laneOf ? { boxShadow: `inset 3px 0 0 ${HUES[layout.laneOf.get(w.id) ?? 7]}` } : undefined}
                        className={cn('absolute top-0 left-0 flex flex-col justify-center gap-0.5 rounded-lg border px-3 text-left shadow-xs transition-[background-color,border-color,box-shadow] duration-200',
                          mid ? 'bg-primary text-primary-foreground border-primary z-10' : 'bg-card hover:border-primary/60', picked === w.id && (mid ? 'ring-primary/35 ring-3' : 'border-primary ring-primary/25 ring-3'))}
                      >
                        <span className={cn('text-[13px] leading-[1.25] font-medium', b.h > 100 ? 'line-clamp-4' : b.h > 80 || (view === 'field' && b.h > 70 && !layout.down) ? 'line-clamp-3' : 'line-clamp-2')}>{w.title}</span>
                        <span className={cn('flex w-full min-w-0 items-center gap-1 text-[11px] tabular-nums', mid ? 'text-primary-foreground/85' : 'text-muted-foreground')}>
                          {here && <Check aria-hidden className={cn('size-3 shrink-0', !mid && 'text-primary')} />}
                          <span className="truncate">{[view === 'topic' || layout.down ? w.year : null, view === 'field' && layout.down ? (layout.lanes?.find((l) => l.hue === layout.laneOf?.get(w.id))?.name ?? t('lineageOthers')) : null, byWhom(w), b.w >= 185 && view !== 'field' && t('relatedCited', { n: many(w.cited) })].filter(Boolean).join(' · ')}</span>
                        </span>
                      </motion.button>
                    )
                  })}
                </AnimatePresence>
              </>
            )}
          </div>
        </div>
      </ScrollArea>
      {strip && layout && (['past', 'future'] as const).map((way) => {
        const there = can(way === 'past' ? -1 : 1)
        return (
          <AnimatePresence key={way}>
            {there && (
              <motion.button
                type="button" data-end={way} aria-label={t(way === 'past' ? 'lineageEarlier' : 'lineageLater')} title={t(way === 'past' ? 'lineageEarlier' : 'lineageLater')}
                initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.base}
                onClick={() => go(way === 'past' ? -1 : 1)}
                style={{ width: MARGIN - 4 }}
                className={cn('text-muted-foreground hover:text-foreground hover:bg-foreground/[0.06] focus-visible:ring-ring/50 absolute top-3 bottom-3 z-30 flex items-center justify-center rounded-lg outline-none transition-colors duration-300 focus-visible:ring-3', way === 'past' ? 'left-4 sm:left-8' : 'right-4 sm:right-8')}
              >
                {way === 'past' ? <ChevronLeft className="size-4" /> : <ChevronRight className="size-4" />}
              </motion.button>
            )}
          </AnimatePresence>
        )
      })}
      </div>
      {/* (what's picked, or how to read it: the one fades into the other, the room it takes gliding) */}
      <footer className="bg-card shrink-0 border-t px-4 sm:px-6">
        <Resizes><CrossFade of={one ? one.id : 'how'} className="relative flex min-h-[72px] items-center py-2">
        {one && why ? (
          <div data-picked={one.id} className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-2">
            <div className="flex min-w-0 flex-1 basis-64 flex-col gap-0.5">
              <span className="line-clamp-2 text-sm font-medium">{one.title}</span>
              <span className="text-muted-foreground truncate text-xs">{[byWhom(one), one.year, one.venue].filter(Boolean).join(' · ')}</span>
              <span data-why className="text-muted-foreground text-xs">{t('lineageWhy', { by: String(why.by), to: String(why.to) })}</span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {one.id !== centre && <Button size="sm" variant="outline" disabled={finding} onClick={() => onInto(one)}>{finding ? <Spinner /> : <Focus />} {t('lineageMiddle')}</Button>}
              {mine ? <Button size="sm" variant="ghost" className="text-primary" onClick={() => onShow(mine.id)}><Check /> {t('inLibraryShort')} <ChevronRight /></Button>
                : <Button size="sm" variant="ghost" onClick={() => onAdd([one])}><Plus /> {t('relatedAddTo')}</Button>}
              <Button size="sm" variant="ghost" className="text-muted-foreground" asChild><a href={one.url} target="_blank" rel="noopener noreferrer" aria-label={one.doi ? 'DOI' : t('link')}><ExternalLink /> <span className="max-sm:hidden">{one.doi ? 'DOI' : t('link')}</span></a></Button>
            </div>
          </div>
        ) : (
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-1.5">
            <p data-how className="text-muted-foreground min-w-0 flex-1 basis-64 text-xs break-keep">
              {trouble && known ? <span className="text-destructive">{t(trouble.why === 'offline' ? 'relatedOffline' : trouble.why === 'limit' ? 'relatedLimit' : 'relatedFailed')}</span> : getting ? <span className="flex items-center gap-2"><Spinner className="size-3.5" /> {t('lineageFieldFinding')}</span> : fieldTrouble ? <span className="text-destructive">{t(fieldTrouble.why === 'offline' ? 'relatedOffline' : fieldTrouble.why === 'limit' ? 'relatedLimit' : 'relatedFailed')}</span> : layout && (view === 'field' ? t(layout.down ? 'lineageFieldDown' : 'lineageFieldRight') : view === 'topic' ? t('lineageGroups') : t(layout.down ? 'lineageDown' : 'lineageRight'))}
              {backs && <> {t('lineageBack')}</>}
              {!!drawn?.left && <> {t('lineageLeft', { n: String(drawn.left) })}</>}
            </p>
            {finding && known && <Spinner />}
            {drawn?.more && <Button size="sm" variant="ghost" className="text-muted-foreground" aria-pressed={lots} onClick={() => setLots(!lots)}>{t(view === 'field' ? (lots ? 'lineageNarrower' : 'lineageWider') : lots ? 'lineageFewer' : 'lineageMore')}</Button>}
          </div>
        )}
        </CrossFade></Resizes>
      </footer>
    </div>
  )
}
