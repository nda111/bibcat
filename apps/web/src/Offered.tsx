// References offered to bibcat by an address (#add=…: from pdfcat, or any link): asked about before anything's added, as any site
// could make such a link. What they are (looked up, as they are), where they'd go (this browser, or an account on a server), into which
// collection; those already there left out to begin with. Added, the page that opened this one (pdfcat) is told how many.
import { AddToDialog, lastPlaces, type Where } from './AddTo'
import { Button } from '@corecat/ui/components/button'
import { Checkbox } from '@corecat/ui/components/checkbox'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { ChangingWord } from '@corecat/ui/components/select'
import { Spinner } from '@corecat/ui/components/spinner'
import { cn } from 'cn'
import { ChevronDown, Cloud, Folder, Library, Monitor, Paperclip } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { toast } from 'sonner'
import { t } from './i18n'
import { addFound, apply, authorsOf, clean, keepFile, libraryStore, useLibrary, yearOf, type Csl, type Item } from './library'
import { asRegistered, identify, idKey, idOf, lookUp, tidy, unstamped } from './lookup'
import { appOrigin } from '@corecat/client'
import { hubOrigin, useAccountWhere } from './hub'
import { sendFiles } from './sync'

/** As many as are taken from one address; more are left out, and that's said */
export const MOST = 500
/** One offered: what identifies it, or a reference as told (CSL-JSON) */
export type Offer = { what: string } | { csl: Csl; /** its title was only read off the page (pdfcat says so) */ guessed?: boolean; /** it comes with its PDF, which the page that opened this one has */ file?: string }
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
export const guessedIn = (x: Record<string, unknown>) => { const g = (x.custom as { guessed?: unknown } | undefined)?.guessed; return Array.isArray(g) && g.includes('title') }
const fileIn = (x: Record<string, unknown>) => { const f = (x.custom as { file?: { name?: unknown } } | undefined)?.file; return f && typeof f.name === 'string' ? f.name || 'paper.pdf' : undefined }
/** What an address says is offered: identifiers one a line, a reference as CSL-JSON, or several as an array of them */
export function offersIn(text: string): Offer[] {
  const s = text.trim()
  if (s.startsWith('[') || s.startsWith('{')) {
    const data = JSON.parse(s) as unknown
    return (Array.isArray(data) ? data : [data]).filter((x): x is Record<string, unknown> => !!x && typeof x === 'object').map((x) => ({ csl: unstamped(clean(tidy(x))), guessed: guessedIn(x), file: fileIn(x) }))
  }
  return s.split(/\n+/).map((l) => l.trim()).filter(Boolean).map((what) => ({ what }))
}

// (the pages that may be told what came of it: pdfcat's, at its own address or at the server's own site this page is at; and pdfcat's own
// while it's made)
const TOLD = new Set(['https://pdfcat.ghyeok.com', ...(import.meta.env.DEV ? ['http://localhost:5173'] : [])])
void hubOrigin().then((h) => (h && !['localhost', '127.0.0.1'].includes(location.hostname) ? appOrigin('pdfcat') : null)).then((at) => { if (at) TOLD.add(at) }, () => {})

const norm = (s = '') => s.toLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const firstOf = (c: Csl) => norm(c.author?.[0]?.family ?? c.author?.[0]?.literal ?? '')
/** Those in the library that are the same work: its DOI or arXiv number, or its title with its first author */
export function matching(c: Csl, items: Item[]) {
  const id = idKey(c), title = norm(c.title).replace(/ /g, '')
  return items.filter((i) => !i.trashed && ((id && idKey(i.csl) === id) || (title && norm(i.csl.title).replace(/ /g, '') === title && firstOf(i.csl) === firstOf(c))))
}

const already = (c: Csl, items: Item[]) => matching(c, items).length > 0

// The PDFs of works just added, asked of the page that offered them (pdfcat, with no server between: bibcat's task 53), and attached as
// they come: kept in this browser, and sent to the account's files like any other
const coming = new Map<number, string>()
function askFiles(ids: Map<number, string>) {
  const opener = window.opener as Window | null
  if (!ids.size || !opener) return
  for (const [work, id] of ids) {
    coming.set(work, id)
    for (const origin of TOLD) try { opener.postMessage({ source: 'bibcat', type: 'want-file', work }, origin) } catch { /* gone */ }
  }
  setTimeout(() => { const late = [...ids].filter(([work, id]) => coming.get(work) === id); for (const [work] of late) coming.delete(work); if (late.length) toast.error(t('fileNotCome')) }, 20_000)
}
if (typeof window !== 'undefined') window.addEventListener('message', (e: MessageEvent<{ source?: string; type?: string; work?: number; name?: string; data?: unknown }>) => {
  if (!TOLD.has(e.origin) || e.source !== window.opener || e.data?.source !== 'pdfcat' || e.data.type !== 'file' || !(e.data.data instanceof Blob)) return
  const id = coming.get(e.data.work ?? -1), { data, name } = e.data
  if (!id || !data.size) return
  coming.delete(e.data.work!)
  void keepFile(new File([data], String(name || 'paper.pdf').slice(0, 200), { type: 'application/pdf' })).then((a) => {
    const i = libraryStore.get().items.get(id)
    if (!i || i.files.some((f) => f.hash === a.hash)) return
    apply([{ kind: 'item', id, value: { ...i, files: [...i.files, a], modified: Date.now() } }], 'aside')
    void sendFiles()
  }).catch((x) => { console.error(x); toast.error(t('fileNotCome')) })
})

type Row = { offer: Offer; csl: Csl | null; state: 'looking' | 'found' | 'missing' | 'given' }

const fileOf = (r: Row) => ('csl' in r.offer ? r.offer.file : undefined)

export function OfferedDialog() {
  const offered = useOffered(), library = useLibrary(), where = useAccountWhere()
  const [rows, setRows] = useState<Row[]>([]), [fill, setFill] = useState(true), [picked, setPicked] = useState<Set<number>>(new Set()), [busy, setBusy] = useState(false)
  // (where they go: the last choice to begin with, as wherever else works are added)
  const [where$, setWhere] = useState<Where | null>(null), [choosing, setChoosing] = useState(false)
  const into = where$ ?? { collections: lastPlaces(library), made: [] }, names = into.collections.flatMap((id) => library.collections.get(id)?.name ?? into.made.find((c) => c.id === id)?.name ?? [])
  // (one there already isn't added again; it can be put in a collection it isn't in yet, so it's ticked once there's one)
  const wanted = (csl: Csl | null, to = into, file?: string) => { const same = csl ? matching(csl, items) : []; return !!csl && (!same.length || (!!file && !same.some((i) => i.files.length)) || to.collections.some((c) => !same.some((i) => i.collections.includes(c)))) }, want = useRef(wanted)
  want.current = wanted
  const items = useMemo(() => [...library.items.values()], [library])

  // Each looked up (four at a time, as the registries would have it): what identifies it, or its DOI (unless it's to be taken as it is)
  useEffect(() => {
    if (!offered) return
    const stop = new AbortController()
    const start: Row[] = offered.offers.map((o) => ('csl' in o ? { offer: o, csl: o.csl, state: fill && idOf(o.csl) ? 'looking' : 'given' } : { offer: o, csl: null, state: 'looking' }))
    setRows(start)
    setPicked(new Set(start.map((r, k) => (want.current(r.csl, undefined, fileOf(r)) ? k : -1)).filter((k) => k >= 0)))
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
        setPicked((now) => { const n = new Set(now); if (want.current(csl, undefined, fileOf(r))) n.add(k); else n.delete(k); return n })
      }
    }
    void Promise.all([work(), work(), work(), work()])
    return () => stop.abort()
  }, [offered, fill])

  if (!offered) return null
  // (closed without adding: told, as one sent by mail waits to be added another time)
  let taken = false
  const done = () => { if (!taken) offered.dropped?.(); setBusy(false); setWhere(null); next() }
  const chosen = rows.map((r, k) => (picked.has(k) && r.csl ? r.csl : null)).filter((c): c is Csl => !!c)
  const place = names.length > 1 ? t('offeredPlaces', { n: String(names.length) }) : names[0] ?? t('offeredNone')
  const chosenPlace = (to: Where) => {
    setWhere(to); setChoosing(false)
    setPicked((now) => { const n = new Set(now); rows.forEach((r, k) => { if (r.csl && already(r.csl, items)) { if (wanted(r.csl, to, fileOf(r))) n.add(k); else n.delete(k) } }); return n })
  }
  const take = () => {
    setBusy(true)
    const there = new Set<string>(), fresh = rows.filter((r, k) => { if (!picked.has(k) || !r.csl) return false; const same = matching(r.csl, items); if (same[0]) there.add(same[0].id); return !same.length })
    const added = addFound(fresh.map((r) => clean(r.csl!)), [...there], into.collections.filter((id) => library.collections.has(id) || into.made.some((c) => c.id === id)), into.made)
    // (a title only guessed, and nothing found to say better: said in its note)
    const unsure = added.filter((_, k) => { const r = fresh[k]!; return r.state !== 'found' && 'csl' in r.offer && r.offer.guessed && r.csl!.title })
    const now = libraryStore.get().items
    if (unsure.length) apply(unsure.flatMap(({ id }) => { const i = now.get(id); return i ? [{ kind: 'item' as const, id, value: { ...i, note: t('titleGuessed') } }] : [] }), 'aside')
    toast.success(added.length || !there.size ? t('added', { n: String(added.length) }) : names.length === 1 ? t('toFiled', { n: String(there.size), name: names[0]! }) : t('filedFrom', { n: String(there.size) }))
    askFiles(new Map(rows.flatMap((r, k) => {
      const n = fresh.indexOf(r), id = !picked.has(k) || !fileOf(r) ? undefined : n >= 0 ? added[n]?.id : matching(r.csl!, items)[0]?.id
      return id ? [[k, id] as const] : []
    })))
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
                    {fileOf(r) && <span data-with-file title={fileOf(r)} className="text-muted-foreground flex shrink-0 items-center gap-1 text-[11px]"><Paperclip className="size-3" />{t('offeredWithFile')}</span>}
                    {there && <span className="bg-secondary text-muted-foreground shrink-0 rounded-full px-2 py-0.5 text-[11px]">{t('offeredThere')}</span>}
                  </label>
                </li>
              )
            })}
          </ul>
        </ScrollArea>
        <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <label className="flex items-center gap-2"><Checkbox checked={fill} onCheckedChange={(to) => setFill(to === true)} /> {t('offeredFill')}</label>
          <span className="ml-auto flex items-center gap-2"><span className="text-muted-foreground text-xs">{t('offeredInto')}</span><Button type="button" variant="outline" data-into aria-label={`${t('offeredInto')}: ${place}`} title={names.join(', ') || undefined} onClick={() => setChoosing(true)} className="h-8 max-w-56 min-w-0 px-2.5 font-normal">
            {names.length ? <Folder className="text-primary" /> : <Library className="text-primary" />}<ChangingWord text={place.length > 24 ? `${place.slice(0, 22)}…` : place} /><ChevronDown className="text-muted-foreground" />
          </Button></span>
        </div>
        <DialogFooter className="shrink-0">
          <Button variant="outline" onClick={done}>{t('cancel')}</Button>
          <Button data-yes disabled={!chosen.length || busy} onClick={take}>{t('offeredAdd', { n: String(chosen.length) })}</Button>
        </DialogFooter>
        <AddToDialog what={choosing ? { title: t('offeredTitle', { n: String(rows.length) }), n: rows.length, there: 0 } : null} first={[]} now={into} onAdd={async (to) => chosenPlace(to)} onClose={() => setChoosing(false)} />
      </DialogContent>
    </Dialog>
  )
}
