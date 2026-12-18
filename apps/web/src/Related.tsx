// Related works, in a window of their own (as large as the reference check's): a paper, and what it builds on and what followed it, from
// OpenAlex (related.ts), or a collection's papers among themselves. One switch for three ways to see the same: a list, by time, by topic
// (Lineage.tsx draws those two). A title pressed goes on to that paper, the way one came kept above; each step back finds its list as it
// was left. Those in the library already are marked; works are added where the person says (AddTo.tsx).
import { Button } from '@corecat/ui/components/button'
import { ChangingText } from '@corecat/ui/components/changing-text'
import { Checkbox } from '@corecat/ui/components/checkbox'
import { CrossFade } from '@corecat/ui/components/cross-fade'
import { Dialog, DialogContent, DialogTitle } from '@corecat/ui/components/dialog'
import { LongList, LongRow } from '@corecat/ui/components/long-list'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { ChangingWord, Select } from '@corecat/ui/components/select'
import { Spinner } from '@corecat/ui/components/spinner'
import { useBack } from '@corecat/ui/lib/back'
import { transitions } from '@corecat/ui/motion'
import { cn } from 'cn'
import { ArrowLeft, Check, ChevronRight, ExternalLink, List, Plus, RotateCw, Rows3, Shapes, Waypoints } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useMemo, useRef, useState, type ComponentType, type ReactNode, type RefObject } from 'react'
import { toast } from 'sonner'
import { AddToDialog, type Where } from './AddTo'
import { currentLang, t } from './i18n'
import { addFound, authorsOf, lastStep, libraryStore, undo, useLibrary, yearOf, type Csl, type Item } from './library'
import { useKept } from './kept'
import { Picture } from './Lineage'
import { cslOf } from './online'
import { asFound, bySort, find, findAll, more, Trouble, type Entry, type Order, type Page, type Source, type Which, type Work } from './related'
import { letters } from './verify/compare'

export const many = (n: number) => new Intl.NumberFormat(currentLang(), { notation: 'compact', maximumFractionDigits: 1 }).format(n)
const whole = (n: number) => n.toLocaleString(currentLang())
export const byWhom = (w: Work) => (w.people > 1 ? t('relatedOthers', { name: w.authors[0] ?? '' }) : w.authors[0] ?? '')
/** What the window is of: one paper, and what's around it; or some of the library's (a collection's), by their name */
/** `handed`: a paper given from outside, not in the library (pdfcat's): found first, then it can be added */
export type Drawn = { source: Source; handed?: boolean } | { items: Item[]; name: string }
const titleOf = (of: Drawn) => ('items' in of ? of.name : 'item' in of.source ? String(of.source.item.csl.title ?? '') : of.source.work.title) || t('untitled')
type View = 'list' | 'time' | 'topic' | 'field'

/** One's own, by DOI and by title: which of those shown are in the library */
export function useOwn() {
  const { items } = useLibrary()
  return useMemo(() => {
    const at = new Map<string, Item>()
    for (const i of items.values()) {
      if (i.trashed) continue
      const doi = i.csl.DOI?.toLowerCase(), title = letters(String(i.csl.title ?? ''))
      if (doi) at.set(`doi ${doi}`, i)
      if (title.length > 8 && !at.has(`title ${title}`)) at.set(`title ${title}`, i)
    }
    return (w: Work) => (w.doi && at.get(`doi ${w.doi.toLowerCase()}`)) || (w.record && at.get(`doi ${w.record.toLowerCase()}`)) || at.get(`title ${letters(w.title)}`)
  }, [items])
}

/** The reference a work is: as its DOI is registered; of the edition that counts, where that's another than the record's (editions.ts) */
async function referenceOf(w: Work): Promise<Csl> {
  const csl = await cslOf(asFound(w.record ? { ...w, doi: w.record, url: `https://doi.org/${w.record}` } : w))
  if (!w.record && (!w.year || yearOf(csl) === String(w.year))) return csl
  const preprint = /^10\.48550\/arxiv\.(.+)$/i.exec(w.record ?? '')?.[1]
  const { volume: _v, issue: _i, page: _p, publisher: _u, ISSN: _n, ISBN: _b, number: _m, DOI: _d, URL: _l, 'container-title-short': _s, 'event-title': _e, ...rest } = csl
  // (its preprint's address stays, if that's what there is to read)
  return { ...(w.record ? rest : csl), type: w.kind === 'conference' ? 'paper-conference' : w.kind === 'journal' ? 'article-journal' : csl.type, title: csl.title || w.title, issued: { 'date-parts': [[w.year!]] }, ...(w.venue && { 'container-title': w.venue }), ...(w.doi && { DOI: w.doi.toLowerCase() }), ...(w.doi ? {} : { URL: preprint ? `https://arxiv.org/abs/${preprint}` : w.url }) }
}

/** The window. `also`: where one adds to from here (the collection looked at), ticked the first time */
export function RelatedDialog({ of: given, also, onShow, onClose }: { of: Drawn | null; also: Partial<Item>; onShow: (ids: string[]) => void; onClose: () => void }) {
  // (while it closes, what it was of; opened again, anew)
  const last = useRef(given), n = useRef(0), escape = useRef<() => boolean>(() => false)
  if (given && given !== last.current) n.current++
  if (given) last.current = given
  return (
    <Dialog open={!!given} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent
        data-related aria-describedby={undefined} onEscapeKeyDown={(e) => { if (escape.current()) e.preventDefault() }}
        className="flex h-[min(800px,calc(100dvh-2rem))] flex-col gap-0 overflow-hidden p-0 max-sm:h-dvh max-sm:max-w-none max-sm:rounded-none max-sm:border-0 sm:max-w-[min(1000px,94vw)]"
      >
        {last.current && <Window key={n.current} first={last.current} escape={escape} also={also} onShow={onShow} />}
      </DialogContent>
    </Dialog>
  )
}

type Step = { n: number; of: Drawn; /** what was pressed to go on from it */ from?: HTMLElement | null }
function Window({ first, escape, also, onShow }: { first: Drawn; /** Escape: a step back (true: there was one) */ escape: RefObject<() => boolean>; also: Partial<Item>; onShow: (ids: string[]) => void }) {
  const [path, setPath] = useState<Step[]>([{ n: 0, of: first }]), count = useRef(0), box = useRef<HTMLDivElement>(null), unpick = useRef<() => boolean>(() => false)
  const [view, setView] = useKept<View>('related-view', 'list'), [drew, setDrew] = useState(view !== 'list'), [adding, setAdding] = useState<Work[] | null>(null), own = useOwn(), now = path.at(-1)!
  const to = (depth: number) => { const left = path[depth - 1]?.from; setPath(path.slice(0, depth)); requestAnimationFrame(() => left?.isConnected && left.focus({ preventScroll: true })) }
  const into = (work: Work) => {
    // (one come through already: back to it, as it was left, not a second time round)
    const before = path.findIndex(({ of }) => 'source' in of && (('work' in of.source && of.source.work.id === work.id) || letters(titleOf(of)) === letters(work.title)))
    if (before === path.length - 1) return
    if (before >= 0) return to(before + 1)
    setPath([...path.map((p, k) => (k === path.length - 1 ? { ...p, from: document.activeElement as HTMLElement | null } : p)), { n: ++count.current, of: { source: { work } } }])
  }
  useEffect(() => { escape.current = () => { if (view !== 'list' && unpick.current()) return true; if (path.length > 1) { to(path.length - 1); return true } return false } })
  useBack(false, path.length - 1, () => to(path.length - 1), box)
  const see = (v: View) => { if (v !== 'list') setDrew(true); setView(v) }

  async function put(where: Where) {
    const works = adding!, there = works.flatMap((w) => own(w) ?? []), made: (Csl | undefined)[] = [], queue = [...works.filter((w) => !own(w)).entries()]
    await Promise.all(Array.from({ length: 4 }, async () => { for (let next = queue.shift(); next; next = queue.shift()) made[next[0]] = await referenceOf(next[1]) }))
    // (one there after all, under its registered DOI, or the same as another of these: not made twice)
    const at = new Map([...libraryStore.get().items.values()].flatMap((i) => (!i.trashed && i.csl.DOI ? [[i.csl.DOI.toLowerCase(), i.id] as const] : []))), filed = new Set(there.map((i) => i.id)), fresh: Csl[] = []
    for (const c of made) { if (!c) continue; const id = c.DOI && at.get(c.DOI.toLowerCase()); if (id) { if (id !== 'new') filed.add(id) } else { fresh.push(c); if (c.DOI) at.set(c.DOI.toLowerCase(), 'new') } }
    const items = addFound(fresh, [...filed], where.collections, where.made), all = [...items.map((i) => i.id), ...(where.collections.length ? filed : [])], step = lastStep()
    const name = where.collections[0] && libraryStore.get().collections.get(where.collections[0])?.name
    toast.success(!fresh.length && name ? t('toFiled', { n: String(filed.size), name }) : t('toAdded', { n: String(fresh.length) }), {
      duration: 8000, action: { label: t('toShow'), onClick: () => onShow(all.filter((id) => libraryStore.get().items.has(id))) },
      // (undone only while it's the last thing done)
      cancel: { label: t('undo'), onClick: () => { if (lastStep() === step) undo() } },
    })
    setAdding(null)
  }
  const source = 'source' in now.of ? now.of.source : null, handed = 'source' in now.of && !!now.of.handed && source && 'item' in source ? source : null
  // (a paper handed from outside: what it is, once it's found; then it's as any other)
  const [found, setFound] = useState<{ of: unknown; work: Work } | null>(null)
  useEffect(() => {
    if (!handed) return
    const stop = new AbortController()
    find(handed, stop.signal).then((e) => setFound({ of: handed, work: e.work }), () => {})
    return () => stop.abort()
  }, [handed])
  const work = source && 'work' in source ? source.work : handed && found?.of === handed ? found.work : null, mine = work && own(work)
  const facts = handed && work ? [byWhom(work), work.year, work.venue] : source ? ('item' in source ? [authorsOf(source.item.csl), yearOf(source.item.csl), source.item.csl['container-title'], handed && !work && (source.item.csl.DOI || source.item.csl.number)] : [byWhom(source.work), source.work.year, source.work.venue]) : [t('relatedCount', { n: String((now.of as { items: Item[] }).items.length) })]
  return (
    <div ref={box} className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-wrap items-end gap-x-4 gap-y-2.5 border-b px-6 pt-4 pb-3.5 max-sm:px-4">
        <div className="flex min-w-0 flex-1 basis-72 flex-col gap-1">
          {/* (where one is: the way here, or what this is) */}
          <nav aria-label={t('relatedPath')} className="text-muted-foreground -ml-1 flex h-6 min-w-0 items-center pr-9 text-xs">
            <AnimatePresence initial={false} mode="popLayout">
              {path.length > 1 && <motion.span key="back" layout="position" initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -6 }} transition={transitions.base} className="shrink-0"><Button variant="ghost" size="icon-xs" className="max-sm:size-8" aria-label={t('back')} title={`${t('back')} (Esc)`} onClick={() => to(path.length - 1)}><ArrowLeft /></Button></motion.span>}
              <motion.ol key={path.length > 1 ? 'path' : 'what'} data-path={path.length > 1 || undefined} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.fast} className="flex min-w-0 items-center">
                {path.length === 1 ? <li className="px-1 font-medium">{t(source ? 'related' : 'lineageMenuShort')}</li> : path.map((p, k) => (
                  <li key={p.n} className="flex min-w-0 items-center">
                    {k > 0 && <ChevronRight aria-hidden className="size-3 shrink-0" />}
                    {k < path.length - 1 ? <button type="button" title={titleOf(p.of)} className="hover:text-foreground hover:bg-accent/60 block max-w-44 min-w-0 truncate rounded px-1 py-0.5 transition-colors" onClick={() => to(k + 1)}>{titleOf(p.of)}</button>
                      : <span aria-current="page" title={titleOf(p.of)} className="text-foreground block max-w-44 min-w-0 truncate px-1 py-0.5 font-medium">{titleOf(p.of)}</span>}
                  </li>
                ))}
              </motion.ol>
            </AnimatePresence>
          </nav>
          <CrossFade of={String(now.n)} className="relative">
            <DialogTitle className="line-clamp-2 text-base leading-snug font-semibold">{'items' in now.of ? t('lineageIn', { name: now.of.name }) : handed && work ? work.title : titleOf(now.of)}</DialogTitle>
            <div className="mt-0.5 flex min-h-7 flex-wrap items-center gap-x-2">
              <p className="text-muted-foreground min-w-0 truncate text-xs">{facts.filter(Boolean).join(' · ')}</p>
              {work && (
                <span className="flex items-center">
                  {mine ? <Button size="xs" variant="ghost" className="max-sm:h-8 max-sm:px-2.5 text-primary" onClick={() => onShow([mine.id])}><Check /> {t('inLibraryShort')}</Button> : <Button size="xs" variant="ghost" data-add-this={handed ? '' : undefined} className="max-sm:h-8 max-sm:px-2.5" onClick={() => setAdding([work])}><Plus /> {t(handed ? 'relatedAddThis' : 'relatedAddTo')}</Button>}
                  <Button size="xs" variant="ghost" className="max-sm:h-8 max-sm:px-2.5 text-muted-foreground" asChild><a href={work.url} target="_blank" rel="noopener noreferrer"><ExternalLink /> {work.doi ? 'DOI' : t('link')}</a></Button>
                </span>
              )}
            </div>
          </CrossFade>
        </div>
        <Switch value={'items' in now.of && view === 'field' ? 'time' : view} paper={'source' in now.of} onChange={see} />
      </div>
      {/* (the lists and the drawing, both there, the one not looked at unseen: gone back to, it's as it was left) */}
      <CrossFade of={view === 'list' ? 'list' : 'drawn'} className="relative flex min-h-0 flex-1 flex-col">
        <div className={cn('relative min-h-0 flex-1 overflow-hidden', view !== 'list' && 'hidden')}>
          <AnimatePresence initial={false}>
            {path.map((p, k) => (
              <motion.div key={p.n} data-paper={k < path.length - 1 ? 'under' : 'here'} inert={k < path.length - 1} initial={{ opacity: 0, x: 32 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 32, pointerEvents: 'none' }} transition={transitions.base} className="bg-background absolute inset-0 flex flex-col">
                <Lists of={p.of} own={own} onAdd={setAdding} onShow={(id) => onShow([id])} onInto={into} />
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
        {drew && <div className={cn('flex min-h-0 flex-1 flex-col', view === 'list' && 'hidden')}><Picture of={now.of} view={view === 'topic' ? 'topic' : view === 'field' && 'source' in now.of ? 'field' : 'time'} unpick={unpick} own={own} onAdd={setAdding} onShow={(id) => onShow([id])} onInto={into} /></div>}
      </CrossFade>
      <AddToDialog what={adding && { title: adding.length === 1 ? adding[0]!.title : t('toMany', { n: String(adding.length) }), n: adding.length, there: adding.filter((w) => own(w)).length }} first={also.collections ?? []} onAdd={put} onClose={() => setAdding(null)} />
    </div>
  )
}

const VIEWS: { value: View; label: 'relatedList' | 'lineageTime' | 'lineageTopic' | 'lineageField'; icon: ComponentType<{ className?: string }> }[] = [{ value: 'list', label: 'relatedList', icon: List }, { value: 'time', label: 'lineageTime', icon: Waypoints }, { value: 'topic', label: 'lineageTopic', icon: Shapes }, { value: 'field', label: 'lineageField', icon: Rows3 }]
/** Three ways to see the same: what's chosen glides under its name */
function Switch({ value, paper, onChange }: { value: View; /** of a paper: the Field is there too */ paper: boolean; onChange: (to: View) => void }) {
  const id = useId(), views = VIEWS.filter((v) => paper || v.value !== 'field')
  return (
    <div
      role="radiogroup" aria-label={t('lineageView')} className="bg-secondary isolate flex h-8 shrink-0 rounded-full p-0.5 max-sm:w-full"
      onKeyDown={(e) => { const way = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (!way) return; e.preventDefault(); const k = (views.findIndex((v) => v.value === value) + way + views.length) % views.length; onChange(views[k]!.value); e.currentTarget.querySelectorAll<HTMLElement>('[role=radio]')[k]!.focus() }}
    >
      {views.map(({ value: v, label, icon: Icon }) => (
        <button key={v} type="button" role="radio" aria-checked={value === v} tabIndex={value === v ? 0 : -1} data-to={v} onClick={() => onChange(v)} className={cn('relative flex items-center justify-center rounded-full px-3.5 text-xs font-medium max-sm:px-1 transition-colors duration-200 max-sm:flex-1', value === v ? 'text-primary' : 'text-muted-foreground hover:text-foreground')}>
          {value === v && <motion.span layoutId={id} transition={transitions.base} className="bg-card absolute inset-0 rounded-full shadow-sm" />}
          {/* (over the mark as it goes by) */}
          <span className="relative z-10 flex items-center gap-1.5 whitespace-nowrap"><Icon className="size-3.5" />{t(label)}</span>
        </button>
      ))}
    </div>
  )
}

type Both = Partial<Record<Which, Page | Trouble>>
/** One step of the way, as lists: a paper's two, or a collection's one; and what's picked to be added */
function Lists({ of, own, onAdd, onShow, onInto }: { of: Drawn; own: (w: Work) => Item | undefined; onAdd: (works: Work[]) => void; onShow: (id: string) => void; onInto: (work: Work) => void }) {
  const [entry, setEntry] = useState<Entry | null>(null), [trouble, setTrouble] = useState<Trouble | null>(null), [lists, setLists] = useState<Both>({}), [own$, setOwn$] = useState<Work[] | null>(null)
  const [which, setWhich] = useState<Which>('refs'), [order, setOrder] = useKept<Order>('related-order', 'cited'), [round, setRound] = useState({ n: 0, anew: false }), [picked, setPicked] = useState<ReadonlyMap<string, Work>>(new Map()), id = useId()
  const asTrouble = (e: unknown) => (e instanceof Trouble ? e : new Trouble('failed'))
  // (the paper, then both its lists at once: each a page)
  useEffect(() => {
    const stop = new AbortController(), fail = (e: unknown) => { if (!stop.signal.aborted) setTrouble(asTrouble(e)) }
    setEntry(null); setTrouble(null); setLists({}); setOwn$(null)
    if ('items' in of) findAll(of.items, stop.signal).then(({ works }) => { if (!stop.signal.aborted) setOwn$(works) }, fail)
    else find(of.source, stop.signal, round.anew).then((it) => { if (!stop.signal.aborted) setEntry(it) }, fail)
    return () => stop.abort()
  }, [round])
  useEffect(() => {
    if (!entry) return
    const stop = new AbortController()
    for (const w of ['refs', 'cites'] as const) {
      const has = entry.lists[`${w} ${order}`]
      setLists((l) => ({ ...l, [w]: has ?? (w in l && !(l[w] instanceof Trouble) ? l[w] : undefined) }))
      if (!has) more(entry, w, order, stop.signal).then((p) => { if (!stop.signal.aborted) setLists((l) => ({ ...l, [w]: p })) }, (e) => { if (!stop.signal.aborted) setLists((l) => ({ ...l, [w]: asTrouble(e) })) })
    }
    return () => stop.abort()
  }, [entry, order])
  // (added: no longer picked)
  useEffect(() => { setPicked((p) => { const out = new Map([...p].filter(([, w]) => !added.current.has(w.id) || !own(w))); return out.size === p.size ? p : out }) }, [own])
  const added = useRef(new Set<string>())
  const add = (works: Work[]) => { added.current = new Set(works.map((w) => w.id)); onAdd(works) }
  const again = (anew = false) => setRound((r) => ({ n: r.n + 1, anew }))
  const pick = (x: Work) => setPicked((p) => { const out = new Map(p); if (!out.delete(x.id)) out.set(x.id, x); return out })
  const list = lists[which], unsorted = entry?.from === 'semantic' && which === 'cites' && !!list && !(list instanceof Trouble) && list.next !== null, paper = 'source' in of
  const all = own$ && { list: bySort(own$, order), count: own$.length, next: null }
  const works = (page: Page, w: Which) => <Works page={page} which={w} entry={entry} order={order} onPage={(p) => setLists((l) => ({ ...l, [w]: p }))} onAnew={() => again(true)} own={own} picked={picked} onPick={pick} onAdd={(x) => add([x])} onShow={onShow} onInto={onInto} />
  const finding = <p data-finding className="text-muted-foreground flex items-center justify-center gap-2 p-12 text-sm"><Spinner /> {t('relatedFinding')}</p>
  if (trouble) return <Sorry trouble={trouble} onAgain={trouble.why === 'nothing' || trouble.why === 'unknown' ? undefined : () => again()} />
  return (
    <>
      {/* (the order's button is one for both lists, and stays where it is) */}
      <div className="flex shrink-0 flex-wrap items-center gap-x-4 px-6 max-sm:px-4">
        {paper ? (
          <div role="tablist" aria-label={t('related')} className="flex min-w-0 max-sm:w-full">
            {(['refs', 'cites'] as const).map((w) => {
              const page = lists[w], on = which === w
              return (
                <button
                  key={w} type="button" role="tab" id={`${id}-${w}`} aria-selected={on} aria-controls={`${id}-list`} tabIndex={on ? 0 : -1} data-which={w} onClick={() => setWhich(w)}
                  onKeyDown={(e) => { if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return; e.preventDefault(); const to = w === 'refs' ? 'cites' : 'refs'; setWhich(to); document.getElementById(`${id}-${to}`)?.focus() }}
                  className={cn('relative flex h-12 min-w-0 items-center justify-center gap-2 px-3 text-sm transition-colors duration-200 outline-none first:-ml-3 max-sm:h-13 max-sm:flex-1 max-sm:flex-col max-sm:gap-0 max-sm:first:ml-0', on ? 'text-primary font-medium' : 'text-muted-foreground hover:text-foreground')}
                >
                  <span className="max-w-full truncate max-sm:order-2 max-sm:text-xs">{t(w === 'refs' ? 'relatedRefs' : 'relatedCites')}</span>
                  <span data-count className="text-xs tabular-nums max-sm:text-sm max-sm:font-semibold">{page instanceof Trouble ? '–' : page ? whole(page.count) : <Spinner className="size-3.5" />}</span>
                  {on && <motion.span layoutId={`${id}-mark`} transition={transitions.base} className="bg-primary absolute inset-x-2 bottom-0 h-0.5 rounded-full" />}
                </button>
              )
            })}
          </div>
        ) : <span className="text-muted-foreground flex h-12 items-center text-sm tabular-nums">{all ? <ChangingWord text={t('relatedCount', { n: whole(all.count) })} /> : <Spinner className="size-3.5" />}</span>}
        <motion.span layout="position" transition={transitions.base} className={cn('ml-auto transition-opacity duration-200 max-sm:py-2', unsorted && 'pointer-events-none opacity-40')} inert={unsorted}>
          <Select label={t('relatedOrder')} value={order} onChange={setOrder} options={[{ value: 'cited', label: t('relatedMost') }, { value: 'year', label: t('relatedNewest') }]} />
        </motion.span>
      </div>
      <div aria-hidden className={cn(GRID, 'text-muted-foreground shrink-0 border-y px-4 py-1.5 text-xs max-sm:hidden')}><span /><span className="px-1.5">{t('relatedPaper')}</span><span>{t('relatedVenue')}</span><span>{t('relatedYear')}</span><span className="text-right">{t('relatedTimes')}</span><span /></div>
      {/* (one list for the other, and what was looked up for "Looking up…": the one fades away over the other) */}
      <CrossFade of={`${which} ${paper ? (!entry ? 'finding' : lists[which] ? 'there' : 'waiting') : all ? 'there' : 'finding'}`} className="relative flex min-h-0 flex-1 flex-col max-sm:border-t">
        {!paper ? (all ? works(all, 'refs') : finding) : !entry ? finding : (
          <div id={`${id}-list`} role="tabpanel" aria-labelledby={`${id}-${which}`} className="flex min-h-0 flex-1 flex-col">
            {(['refs', 'cites'] as const).map((w) => {
              const page = lists[w]
              // (both there, the one not looked at unseen: gone back to, it's where it was left)
              return <div key={w} className={cn('min-h-0 flex-1 flex-col', which === w ? 'flex' : 'hidden')}>{page instanceof Trouble ? <Sorry trouble={page} onAgain={() => setEntry({ ...entry })} /> : page ? works(page, w) : finding}</div>
            })}
          </div>
        )}
      </CrossFade>
      <AnimatePresence initial={false}>
        {picked.size > 0 && (
          <motion.div key="add" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="bg-muted/50 shrink-0 overflow-hidden border-t">
            <div data-add-picked className="flex items-center gap-2 px-6 py-3 max-sm:px-4">
              <ChangingText className="text-muted-foreground flex-1 text-sm" text={t('relatedPicked', { n: String(picked.size) })} />
              <Button variant="outline" onClick={() => setPicked(new Map())}>{t('cancel')}</Button><Button onClick={() => add([...picked.values()])}><Plus /> {t('relatedAddTo')}</Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}

/** Why there's nothing, in words, and a way to try again where that helps */
export function Sorry({ trouble: { why, until }, onAgain }: { trouble: Trouble; onAgain?: () => void }) {
  const time = until && new Date(until).toLocaleTimeString(currentLang(), { hour: 'numeric', minute: '2-digit' })
  return (
    <div data-sorry={why} role="status" className="flex flex-col items-center gap-3 px-6 py-12 text-center">
      <p className="text-muted-foreground text-sm break-keep">{why === 'limit' ? (time ? t('relatedLimitTill', { time }) : t('relatedLimit')) : t(({ nothing: 'relatedNothing', unknown: 'relatedUnknown', offline: 'relatedOffline', failed: 'relatedFailed' } as const)[why])}</p>
      {onAgain && <Button size="sm" variant="outline" onClick={onAgain}><RotateCw /> {t('relatedAgain')}</Button>}
    </div>
  )
}

/** The works of one list: a page more as its end comes near */
function Works({ page, which, entry, order, onPage, onAnew, own, picked, onPick, onAdd, onShow, onInto }: {
  page: Page; which: Which; /** none: a collection's own */ entry: Entry | null; order: Order; onPage: (page: Page) => void; onAnew: () => void
  own: (w: Work) => Item | undefined; picked: ReadonlyMap<string, Work>; onPick: (w: Work) => void; onAdd: (w: Work) => void; onShow: (id: string) => void; onInto: (w: Work) => void
}) {
  const end = useRef<HTMLDivElement>(null), [asking, setAsking] = useState(false), [failed, setFailed] = useState<Trouble | null>(null), stop = useRef(new AbortController())
  useEffect(() => { const s = (stop.current = new AbortController()); return () => s.abort() }, [])
  const ask = () => {
    if (asking || page.next === null || !entry) return
    const { signal } = stop.current
    setAsking(true); setFailed(null)
    more(entry, which, order, signal).then((p) => { if (!signal.aborted) onPage(p) }, (e) => { if (!signal.aborted) setFailed(e instanceof Trouble ? e : new Trouble('failed')) }).finally(() => { if (!signal.aborted) setAsking(false) })
  }
  const askNow = useRef(ask)
  useEffect(() => { askNow.current = ask })
  useEffect(() => {
    if (page.next === null || failed || asking) return
    const seen = new IntersectionObserver(([e]) => { if (e!.isIntersecting) askNow.current() }, { root: end.current!.closest('[data-scroller]'), rootMargin: '1800px' }) // (early: run into its end, a scroll bounces, and the rest of that gesture is let go by)
    seen.observe(end.current!)
    return () => seen.disconnect()
  }, [page, failed, asking])
  const date = entry && new Date(entry.at).toLocaleDateString(currentLang(), { month: 'long', day: 'numeric' })
  return (
    <ScrollArea className="min-h-0 flex-1">
      {page.mixed && <p data-mixed className="bg-secondary text-muted-foreground mx-6 mt-3 rounded-md px-3 py-2 text-xs break-keep max-sm:mx-4">{page.mixed.by === 'both' ? t('relatedMixedBoth', { n: String(page.list.length), of: String(page.mixed.of) }) : t('relatedMixedGuess')}</p>}
      {page.list.length > 0 ? (
        <div role="list" aria-label={t(entry ? (which === 'refs' ? 'relatedRefs' : 'relatedCites') : 'relatedList')} className="px-4 py-1.5 max-sm:px-2">
          <LongList keys={page.list.map((w) => w.id)} estimate={56}>
            {page.list.map((w) => (
              <LongRow key={w.id} id={w.id} role="listitem" data-work={w.id} far={{ 'aria-label': w.title }}>
                <Row w={w} mine={own(w)} picked={picked.has(w.id)} onPick={() => onPick(w)} onAdd={() => onAdd(w)} onShow={onShow} onInto={() => onInto(w)} />
              </LongRow>
            ))}
          </LongList>
        </div>
      ) : <p className="text-muted-foreground px-6 py-12 text-center text-sm break-keep">{t(page.withheld ? 'relatedWithheld' : !entry ? 'relatedUnknown' : which === 'refs' ? 'relatedNoRefs' : entry.from === 'pdf' ? 'relatedPdfNoCites' : 'relatedNoCites')}</p>}
      <div ref={end} className="flex flex-col items-center">
        {asking ? <span className="p-3"><Spinner /></span> : failed ? <Sorry trouble={failed} onAgain={ask} /> : page.next !== null && <Button size="sm" variant="ghost" className="text-muted-foreground my-1" onClick={ask}>{t('relatedMore')}</Button>}
      </div>
      {entry && (
        <footer className="text-muted-foreground flex flex-wrap items-center gap-x-2 px-6 pt-1 pb-4 text-xs break-keep max-sm:px-4">
          {page.cut && <p className="basis-full">{t('relatedCut', { n: whole(page.list.length) })}</p>}
          <p>{entry.from === 'openalex' ? t('relatedFrom', { date: date! }) : entry.from === 'pdf' ? t('relatedFromPdf') : t(which === 'cites' && page.next !== null ? 'relatedFromUnsorted' : 'relatedFromOther')}</p>
          <Button size="xs" variant="ghost" className="max-sm:h-8 max-sm:px-2.5 text-muted-foreground" onClick={onAnew}><RotateCw /> {t('relatedAnew')}</Button>
        </footer>
      )}
    </ScrollArea>
  )
}

const GRID = 'grid grid-cols-[1.75rem_minmax(0,1fr)_2.25rem] items-center gap-x-2 sm:grid-cols-[1.75rem_minmax(0,1fr)_11rem_2.75rem_3.75rem_2.25rem] sm:gap-x-3'
/** One thing turning into another in its place: the one fades and shrinks a little as the other comes */
const Turns = ({ of, children }: { of: string; children: ReactNode }) => (
  <span className="grid place-items-center *:[grid-area:1/1]"><AnimatePresence initial={false}><motion.span key={of} initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.6, transition: transitions.fast }} transition={transitions.base} className="grid place-items-center">{children}</motion.span></AnimatePresence></span>
)
/** One work: picked, gone into by its title, shown in the library or added to it */
function Row({ w, mine, picked, onPick, onAdd, onShow, onInto }: { w: Work; mine?: Item; picked: boolean; onPick: () => void; onAdd: () => void; onShow: (id: string) => void; onInto: () => void }) {
  const title = w.title || t('untitled'), where = 'text-muted-foreground text-xs max-sm:hidden'
  return (
    <div className={cn(GRID, 'mb-0.5 rounded-md transition-colors duration-200', picked ? 'bg-selected' : 'hover:bg-accent/40')}>
      <span className="grid place-items-center"><Checkbox className="relative after:absolute after:-inset-x-2 after:-inset-y-2.5" /* (more of it to press than is seen) */ checked={picked} aria-label={t('relatedPick', { title })} onCheckedChange={onPick} /></span>
      <button type="button" data-into onClick={onInto} className="group/into flex min-w-0 flex-col gap-0.5 rounded-md px-1.5 py-2 text-left outline-none focus-visible:bg-accent">
        <span className="group-hover/into:text-primary line-clamp-2 text-sm leading-snug font-medium transition-colors duration-150">{title}</span>
        <span className="text-muted-foreground w-full truncate text-xs tabular-nums sm:hidden">{[byWhom(w), w.year, t('relatedCited', { n: many(w.cited) }), w.venue].filter(Boolean).join(' · ')}</span>
        <span className="text-muted-foreground w-full truncate text-xs max-sm:hidden">{w.authors.slice(0, 3).join(', ')}{w.people > 3 ? ' …' : ''}</span>
      </button>
      <span data-venue title={w.venue} className={cn(where, 'line-clamp-2')}>{w.venue || '–'}</span><span data-year className={cn(where, 'tabular-nums')}>{w.year ?? '–'}</span><span className={cn(where, 'text-right tabular-nums')}>{many(w.cited)}</span>
      <Turns of={mine ? 'there' : 'add'}>
        {mine ? <Button variant="ghost" size="icon-sm" className="text-primary" aria-label={t('relatedShow', { title })} title={`${t('inLibraryShort')}: ${t('toShow')}`} onClick={() => onShow(mine.id)}><Check /></Button>
          : <Button variant="ghost" size="icon-sm" className="text-muted-foreground" aria-label={`${t('add')}: ${title}`} title={t('add')} onClick={onAdd}><Plus /></Button>}
      </Turns>
    </div>
  )
}
