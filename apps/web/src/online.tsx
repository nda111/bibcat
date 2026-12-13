// Searching outside the library: works found by what's typed, where such things are kept (Crossref, Semantic Scholar), and added from
// there. Only the words typed are sent. Beside it, what of one's own library matches the same words, so one there isn't added twice.
import { Button } from '@corecat/ui/components/button'
import { Spinner } from '@corecat/ui/components/spinner'
import { cn } from 'cn'
import { Check, Globe, Plus } from 'lucide-react'
import { transitions } from '@corecat/ui/motion'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { t } from './i18n'
import { addItems, authorsOf, libraryStore, searchable, useLibrary, yearOf, type Csl, type Item } from './library'
import { identify, lookUp } from './lookup'
import type { Found } from './verify/compare'
import type { Kind } from './verify/list'
import { searchAt, SOURCES, together } from './verify/lookup'

const TYPE: Partial<Record<Kind, string>> = { journal: 'article-journal', conference: 'paper-conference', preprint: 'article', arxiv: 'article', book: 'book', thesis: 'thesis', report: 'report', data: 'dataset', software: 'software' }
/** The reference a work found is: as its DOI (or arXiv number) has it where it's registered; else as it was found */
export async function cslOf(f: Found): Promise<Csl> {
  const id = identify(f.url) ?? (f.doi ? identify(f.doi) : null)
  const looked = id && (await lookUp(id).catch(() => null))
  if (looked) return looked
  return {
    type: TYPE[f.kind] ?? 'article-journal', title: f.title,
    author: f.authors.map((a) => { const given = a.name.endsWith(a.family) ? a.name.slice(0, -a.family.length).trim() : ''; return given ? { family: a.family, given } : { literal: a.name || a.family } }),
    ...(f.year ? { issued: { 'date-parts': [[f.year]] } } : {}), ...(f.venue ? { 'container-title': f.venue } : {}), ...(f.doi ? { DOI: f.doi.toLowerCase() } : {}), ...(id?.kind === 'arxiv' ? { number: `arXiv:${id.id}` } : {}), URL: f.url,
  }
}

const bare = (s = '') => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '')
/** One's own that's the work found: the same DOI, or the same title */
function mineOf(f: Found, items: Iterable<Item>) {
  const doi = f.doi.toLowerCase(), title = bare(f.title)
  for (const i of items) if (!i.trashed && ((doi && i.csl.DOI?.toLowerCase() === doi) || (title.length > 8 && bare(i.csl.title) === title))) return i
  return null
}
/** One's own that match the words: each word somewhere in it */
export function matching(text: string, items: Iterable<Item>) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean)
  return words.length ? [...items].filter((i) => !i.trashed && words.every((w) => searchable(i).includes(w))) : []
}

const row = 'flex w-full min-w-0 items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-sm'
/** A reference shown in a list of found ones: its title, and who, when and where */
export function FoundRow({ title, by, also, children, onClick }: { title: string; by: string; also?: React.ReactNode; children?: React.ReactNode; onClick?: () => void }) {
  const inner = (
    <>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="line-clamp-2 font-medium">{title || t('untitled')}</span>
        <span className="text-muted-foreground truncate text-xs">{by || '-'}{also}</span>
      </span>
      {children}
    </>
  )
  return onClick ? <button type="button" onClick={onClick} className={cn(row, 'hover:bg-accent/60')}>{inner}</button> : <div className={row}>{inner}</div>
}

/** What comes and goes in a list of found ones: it opens out into its place, and closes up as it goes (inside AnimatePresence) */
export function Appear({ children, className, ...rest }: { children: React.ReactNode; className?: string } & Record<`data-${string}`, unknown>) {
  return (
    <motion.div
      {...rest} initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0, transition: transitions.fast }}
      transition={transitions.base} className={cn('overflow-hidden', className)}
    >{children}</motion.div>
  )
}

export function SectionHead({ children, count }: { children: React.ReactNode; count?: number }) {
  return <h3 className="text-muted-foreground flex items-center gap-1.5 px-2.5 pt-2 pb-1 text-xs font-medium">{children}{count !== undefined && <span className="tabular-nums">· {count}</span>}</h3>
}

/** Those of one's own that match, up to `most`; a click shows one */
export function MineSection({ text, onShow, most = 5 }: { text: string; onShow: (id: string) => void; most?: number }) {
  const library = useLibrary(), mine = matching(text, library.items.values())
  return (
    <section data-found-mine={mine.length}>
      <SectionHead count={mine.length}>{t('inLibrary')}</SectionHead>
      <AnimatePresence initial={false}>
        {mine.slice(0, most).map((i) => <Appear key={i.id}><FoundRow title={i.csl.title ?? ''} by={[authorsOf(i.csl), yearOf(i.csl)].filter(Boolean).join(' · ')} onClick={() => onShow(i.id)} /></Appear>)}
        {!mine.length && <Appear key="none"><p className="text-muted-foreground px-2.5 py-1 text-sm">{t('noMatch')}</p></Appear>}
        {mine.length > most && <Appear key="more"><p className="text-muted-foreground px-2.5 py-1 text-xs">{t('andMore', { n: String(mine.length - most) })}</p></Appear>}
      </AnimatePresence>
    </section>
  )
}

/**
 * Works found online for `text` (asked once it's set: null, not yet, and it's said to be on its way); each added to the library (with `also`), or,
 * one that's there already, shown. A section of its own, under a heading.
 */
export function OnlineSection({ text, also, onShow, onAdded }: { text: string | null; also: Partial<Item>; onShow: (id: string) => void; onAdded?: (items: Item[]) => void }) {
  const library = useLibrary()
  // (each shown as it answers: Semantic Scholar, shared by all without a key, is often slow to)
  type Said = Found[] | 'failed' | undefined
  const [got, setGot] = useState<{ text: string; crossref: Said; semantic: Said } | null>(null), [adding, setAdding] = useState<Set<string>>(new Set())
  useEffect(() => {
    if (!text?.trim()) return
    const stop = new AbortController()
    setGot({ text, crossref: undefined, semantic: undefined })
    for (const source of ['crossref', 'semantic'] as const) {
      searchAt(source, text, stop.signal).then((found) => found, () => 'failed' as const).then((said) => { if (!stop.signal.aborted) setGot((g) => g && g.text === text ? { ...g, [source]: said } : g) })
    }
    return () => stop.abort()
  }, [text])
  const mine = got && got.text === text ? got : null, list = (s: Said) => (Array.isArray(s) ? s : [])
  const failed = mine ? (['crossref', 'semantic'] as const).filter((s) => mine[s] === 'failed') : []
  const now = mine && (mine.crossref !== undefined || mine.semantic !== undefined) ? { found: together(list(mine.semantic), list(mine.crossref)), failed, waiting: mine.crossref === undefined || mine.semantic === undefined } : null
  // (while the next is on its way, the last found stay, faded; then those that aren't found again close up, and the new open out)
  const last = useRef<Found[]>([])
  if (now) last.current = now.found
  const rows = now?.found ?? last.current, stale = !now || now.waiting
  async function add(f: Found) {
    setAdding((s) => new Set(s).add(f.url))
    try {
      const csl = await cslOf(f), there = mineOf({ ...f, doi: csl.DOI ?? f.doi }, libraryStore.get().items.values())
      if (there) return onShow(there.id)
      const made = addItems([csl], also)
      toast.success(t('added', { n: '1' }))
      onAdded?.(made)
    } finally {
      setAdding((s) => { const out = new Set(s); out.delete(f.url); return out })
    }
  }
  return (
    <section data-found-online={now && !now.waiting ? now.found.length : undefined}>
      <SectionHead count={now?.found.length}><Globe className="size-3.5" />{t('online')}</SectionHead>
      <AnimatePresence initial={false}>
        {rows.map((f) => {
          const there = mineOf(f, library.items.values()), busy = adding.has(f.url)
          return (
            <Appear key={f.url}><div className={cn('transition-opacity duration-300', stale && !now?.found.includes(f) && 'opacity-50')}>
              <FoundRow title={f.title} by={[f.authors.slice(0, 3).map((a) => a.name).join(', ') + (f.authors.length > 3 ? ' …' : ''), f.year, f.venue].filter(Boolean).join(' · ')}>
                {there
                  ? <Button variant="ghost" size="sm" className="text-muted-foreground shrink-0" aria-label={t('inLibraryShort')} title={t('inLibraryShort')} onClick={() => onShow(there.id)}><Check /> <span className="max-sm:hidden">{t('inLibraryShort')}</span></Button>
                  : <Button variant="outline" size="sm" className="shrink-0" disabled={busy} aria-label={`${t('add')}: ${f.title}`} onClick={() => void add(f)}>{busy ? <Spinner /> : <Plus />} {t('add')}</Button>}
              </FoundRow>
            </div></Appear>
          )
        })}
        {stale ? <Appear key="waiting"><p className="text-muted-foreground flex items-center gap-2 px-2.5 py-1 text-xs"><Spinner /> {t('searchingOnline')}</p></Appear>
          : !now.found.length && <Appear key="none"><p className="text-muted-foreground px-2.5 py-1 text-sm">{now.failed.length === 2 ? t('onlineFailed') : t('noMatch')}</p></Appear>}
        {!stale && now.failed.length === 1 && <Appear key="partly"><p className="text-muted-foreground px-2.5 py-1 text-xs">{t('onlinePartly', { name: SOURCES[now.failed[0]!].name })}</p></Appear>}
        {rows.length > 0 && <Appear key="from"><p className="text-muted-foreground px-2.5 pt-1 text-xs break-keep">{t('onlineFrom')}</p></Appear>}
      </AnimatePresence>
    </section>
  )
}
