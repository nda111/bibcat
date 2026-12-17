// References offered to bibcat by an address (#add=…: from pdfcat, or any link): asked about before anything's added, as any site
// could make such a link. What they are (looked up, as they are), where they'd go (this browser, or an account on a server), into which
// collection; those already there left out to begin with. Added, the page that opened this one (pdfcat) is told how many.
import { relatedTo } from './handed'
import { Button } from '@corecat/ui/components/button'
import { Checkbox } from '@corecat/ui/components/checkbox'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { Select } from '@corecat/ui/components/select'
import { Spinner } from '@corecat/ui/components/spinner'
import { cn } from 'cn'
import { Cloud, Monitor } from 'lucide-react'
import { useEffect, useMemo, useState, useSyncExternalStore } from 'react'
import { toast } from 'sonner'
import { t } from './i18n'
import { addItems, apply, authorsOf, byRank, clean, libraryStore, useLibrary, yearOf, type Csl, type Item } from './library'
import { asRegistered, identify, idKey, idOf, lookUp, tidy, unstamped } from './lookup'
import { appOrigin, family } from '@corecat/client'
import { hubOrigin, startHub, useAccountWhere } from './hub'

/** As many as are taken from one address; more are left out, and that's said */
export const MOST = 500
/** One offered: what identifies it, or a reference as told (CSL-JSON) */
export type Offer = { what: string } | { csl: Csl; /** its title was only read off the page (pdfcat says so) */ guessed?: boolean }
/** `from`: sent by another account (bibcat's mailbox: messages.ts), with its note; `taken`: told once they're added */
type Offered = { offers: Offer[]; cut: number; from?: { name: string; note: string }; taken?: () => void; dropped?: () => void }

// (one address after another, each asked about in turn)
let queue: Offered[] = []
const listeners = new Set<() => void>()
const tell = () => listeners.forEach((l) => l())
export function offer(offers: Offer[], more: Pick<Offered, 'from' | 'taken' | 'dropped'> = {}) {
  queue = [...queue, { offers: offers.slice(0, MOST), cut: Math.max(0, offers.length - MOST), ...more }]
  tell()
}
const useOffered = () => useSyncExternalStore((l) => { listeners.add(l); return () => void listeners.delete(l) }, () => queue[0] ?? null)
const next = () => { queue = queue.slice(1); tell() }

/** Whether the one that sent it only guessed its title (agreed with pdfcat: CSL's `custom`, { guessed: ['title'] }) */
const guessedIn = (x: Record<string, unknown>) => { const g = (x.custom as { guessed?: unknown } | undefined)?.guessed; return Array.isArray(g) && g.includes('title') }
/** What an address says is offered: identifiers one a line, a reference as CSL-JSON, or several as an array of them */
export function offersIn(text: string): Offer[] {
  const s = text.trim()
  if (s.startsWith('[') || s.startsWith('{')) {
    const data = JSON.parse(s) as unknown
    return (Array.isArray(data) ? data : [data]).filter((x): x is Record<string, unknown> => !!x && typeof x === 'object').map((x) => ({ csl: unstamped(clean(tidy(x))), guessed: guessedIn(x) }))
  }
  return s.split(/\n+/).map((l) => l.trim()).filter(Boolean).map((what) => ({ what }))
}

// (the pages that may be told what came of it: pdfcat's, at its own address or at the server's own site this page is at; and pdfcat's own
// while it's made)
const TOLD = new Set(['https://pdfcat.ghyeok.com', ...(import.meta.env.DEV ? ['http://localhost:5173'] : [])])
void hubOrigin().then((h) => (h && !['localhost', '127.0.0.1'].includes(location.hostname) ? appOrigin('pdfcat') : null)).then((at) => { if (at) TOLD.add(at) }, () => {})

const norm = (s = '') => s.toLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const firstOf = (c: Csl) => norm(c.author?.[0]?.family ?? c.author?.[0]?.literal ?? '')
/** It's in the library already: its DOI or arXiv number, or its title with its first author */
function already(c: Csl, items: Item[]) {
  const id = idKey(c), title = norm(c.title)
  return items.some((i) => !i.trashed && ((id && idKey(i.csl) === id) || (title && norm(i.csl.title) === title && firstOf(i.csl) === firstOf(c))))
}

type Row = { offer: Offer; csl: Csl | null; state: 'looking' | 'found' | 'missing' | 'given' }

export function OfferedDialog() {
  const offered = useOffered(), library = useLibrary(), where = useAccountWhere()
  const [rows, setRows] = useState<Row[]>([]), [fill, setFill] = useState(true), [picked, setPicked] = useState<Set<number>>(new Set()), [into, setInto] = useState(''), [busy, setBusy] = useState(false)
  const items = useMemo(() => [...library.items.values()], [library])

  // Each looked up (four at a time, as the registries would have it): what identifies it, or its DOI (unless it's to be taken as it is)
  useEffect(() => {
    if (!offered) return
    const stop = new AbortController()
    const start: Row[] = offered.offers.map((o) => ('csl' in o ? { offer: o, csl: o.csl, state: fill && idOf(o.csl) ? 'looking' : 'given' } : { offer: o, csl: null, state: 'looking' }))
    setRows(start)
    setPicked(new Set(start.map((r, k) => (r.csl && !already(r.csl, items) ? k : -1)).filter((k) => k >= 0)))
    let at = 0
    const work = async () => {
      while (at < start.length && !stop.signal.aborted) {
        const k = at++, r = start[k]!
        if (r.state !== 'looking') continue
        const id = 'what' in r.offer ? identify(r.offer.what) : null
        const found = 'csl' in r.offer ? await asRegistered(r.offer.csl, stop.signal) : id && (await lookUp(id, stop.signal).catch(() => null))
        if (stop.signal.aborted) return
        // (looked up: what the registry says; a reference given, that over what was told of it)
        const csl = found ?? ('csl' in r.offer ? r.offer.csl : null)
        setRows((now) => now.map((x, j) => (j === k ? { ...x, csl, state: found ? 'found' : 'csl' in r.offer ? 'given' : 'missing' } : x)))
        setPicked((now) => { const n = new Set(now); if (csl && !already(csl, items)) n.add(k); else n.delete(k); return n })
      }
    }
    void Promise.all([work(), work(), work(), work()])
    return () => stop.abort()
  }, [offered, fill])

  if (!offered) return null
  // (closed without adding: told, as one sent by mail waits to be added another time)
  let taken = false
  const done = () => { if (!taken) offered.dropped?.(); setBusy(false); setInto(''); next() }
  const chosen = rows.map((r, k) => (picked.has(k) && r.csl ? r.csl : null)).filter((c): c is Csl => !!c)
  const paths = (() => {
    const out: { value: string; label: string }[] = [], walk = (parent: string | null, before: string) => { for (const c of [...library.collections.values()].filter((x) => x.parent === parent).sort(byRank)) { out.push({ value: c.id, label: before + c.name }); walk(c.id, `${before}${c.name} › `) } }
    walk(null, '')
    return out
  })()
  const take = () => {
    setBusy(true)
    const added = addItems(chosen.map((c) => clean(c)), { collections: into && library.collections.has(into) ? [into] : [] })
    // (a title only guessed, and nothing found to say better: said in its note)
    const chosenRows = rows.filter((r, k) => picked.has(k) && r.csl), unsure = added.filter((_, k) => { const r = chosenRows[k]!; return r.state !== 'found' && 'csl' in r.offer && r.offer.guessed && r.csl!.title })
    if (unsure.length) apply(unsure.map((i) => ({ kind: 'item', id: i.id, value: { ...i, note: t('titleGuessed') } })), 'aside')
    toast.success(t('added', { n: String(added.length) }))
    offered.taken?.()
    taken = true
    // (the page that sent them: told, if it's one that may be)
    const opener = window.opener as Window | null
    for (const origin of TOLD) try { opener?.postMessage({ source: 'bibcat', type: 'added', n: added.length }, origin) } catch { /* gone */ }
    done()
  }
  return (
    <Dialog open onOpenChange={(open) => { if (!open) done() }}>
      <DialogContent data-offered aria-describedby={undefined} className="flex max-h-[calc(100dvh-2rem)] flex-col sm:max-w-xl">
        <DialogHeader className="shrink-0"><DialogTitle>{t('offeredTitle', { n: String(rows.length) })}</DialogTitle></DialogHeader>
        {/* (where they'd go: this browser, or the account this page is signed in to, on its server) */}
        <p data-where className="text-muted-foreground -mt-2 flex shrink-0 items-center gap-1.5 text-xs">
          {where ? <Cloud className="size-3.5" /> : <Monitor className="size-3.5" />}
          {where ? t('offeredServer', where) : t('offeredBrowser')}
        </p>
        {/* (sent by another account: who, and what they said) */}
        {offered.from && <div data-from className="-mt-1 flex shrink-0 flex-col gap-1 rounded-md border px-3 py-2 text-sm">
          <span className="text-muted-foreground text-xs">{t('offeredFrom', { name: offered.from.name })}</span>
          {offered.from.note && <p className="break-keep whitespace-pre-wrap">{offered.from.note}</p>}
        </div>}
        {offered.cut > 0 && <p className="shrink-0 text-xs text-amber-700 dark:text-amber-300">{t('offeredCut', { n: String(offered.cut), most: String(MOST) })}</p>}
        <ScrollArea className="-mx-2 min-h-0 flex-1 *:first:px-2">
          <ul className="flex flex-col gap-1 py-1">
            {rows.map((r, k) => {
              const there = r.csl && already(r.csl, items), on = picked.has(k)
              return (
                <li key={k} data-offer={r.state} data-there={there || undefined}>
                  <label className={cn('flex cursor-pointer items-start gap-2.5 rounded-md px-2 py-1.5 text-sm transition-colors', on ? 'bg-selected' : 'hover:bg-accent/50', !r.csl && 'cursor-default opacity-60')}>
                    <Checkbox className="mt-0.5" checked={on} disabled={!r.csl} onCheckedChange={(to) => setPicked((now) => { const n = new Set(now); if (to === true) n.add(k); else n.delete(k); return n })} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{r.csl?.title || ('what' in r.offer ? r.offer.what : t('untitled'))}</span>
                      <span className="text-muted-foreground block truncate text-xs">{r.csl ? [authorsOf(r.csl), yearOf(r.csl), r.csl['container-title']].filter(Boolean).join(' · ') : r.state === 'missing' ? t('offeredMissing') : ''}</span>
                    </span>
                    {r.state === 'looking' && <Spinner className="mt-0.5 size-3.5 shrink-0" />}
                    {there && <span className="bg-secondary text-muted-foreground shrink-0 rounded-full px-2 py-0.5 text-[11px]">{t('offeredThere')}</span>}
                  </label>
                </li>
              )
            })}
          </ul>
        </ScrollArea>
        <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <label className="flex items-center gap-2"><Checkbox checked={fill} onCheckedChange={(to) => setFill(to === true)} /> {t('offeredFill')}</label>
          <span className="ml-auto flex items-center gap-2"><span className="text-muted-foreground text-xs">{t('offeredInto')}</span><Select label={t('offeredInto')} value={into} onChange={setInto} className="h-8 max-w-56 px-2.5 text-sm font-normal" options={[{ value: '', label: t('offeredNone') }, ...paths]} /></span>
        </div>
        <DialogFooter className="shrink-0">
          <Button variant="outline" onClick={done}>{t('cancel')}</Button>
          <Button data-yes disabled={!chosen.length || busy} onClick={take}>{t('offeredAdd', { n: String(chosen.length) })}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/**
 * Another CSW Studio app asking bibcat to `add` works ({ works: CSL-JSON[] }: pdfcat's references, through the user's server or a bibcat
 * tab here: corecat's family). Asked by an app of the family, not an address any site could make, they're added at once (those already
 * in the library left out), and filled in by their DOIs or arXiv numbers as those are looked up (what's found over what was told). Answered: { ok, added }.
 */
export function answerAdd() {
  // (a paper to show the related works of, not added: as #related= is; handed.ts)
  void startHub().then(() => family.answer('related', (body) => ({ ok: relatedTo((body as { work?: unknown } | null)?.work) })))
  void startHub().then(() => family.answer('add', (body, from) => {
    const works = (body as { works?: unknown } | null)?.works
    if (!Array.isArray(works)) return { ok: false, reason: 'works' }
    const items = [...libraryStore.get().items.values()]
    const fresh = works.slice(0, MOST).filter((x): x is Record<string, unknown> => !!x && typeof x === 'object').map((x) => ({ csl: unstamped(clean(tidy(x))), guessed: guessedIn(x) })).filter((x) => !already(x.csl, items))
    const added = addItems(fresh.map((x) => x.csl))
    if (added.length) toast.success(t('addedFrom', { n: String(added.length), app: String(from ?? 'pdfcat') }))
    void (async () => {
      for (const [k, it] of added.entries()) {
        const found = await asRegistered(it.csl)
        const now = libraryStore.get().items.get(it.id)
        // (what was looked up, not a change made: no step to undo, but sent as the rest)
        if (found && now) apply([{ kind: 'item', id: it.id, value: { ...now, csl: clean({ ...now.csl, ...found }), modified: Date.now() } }], 'aside')
        else if (now && fresh[k]!.guessed && now.csl.title && !now.note) apply([{ kind: 'item', id: it.id, value: { ...now, note: t('titleGuessed'), modified: Date.now() } }], 'aside')
      }
    })()
    return { ok: true, added: added.length }
  }))
}
