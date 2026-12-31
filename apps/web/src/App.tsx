import { AskcatMark } from '@corecat/ui/ask'
import { addViews, askAboutItems, BibcatCommand, servePageToolsOnce, useAskReady, type PageNow, type Place } from './ask'
import type { MenuItem } from '@corecat/ui/components/action-menu'
import { Button } from '@corecat/ui/components/button'
import { ButtonMenu } from '@corecat/ui/components/button-menu'
import { ChangingText } from '@corecat/ui/components/changing-text'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { SidePanel } from '@corecat/ui/components/side-panel'
import { Spinner } from '@corecat/ui/components/spinner'
import { Toaster } from '@corecat/ui/components/toaster'
import { Tooltips } from '@corecat/ui/components/tooltips'
import { isTyping } from '@corecat/ui/lib/keys'
import { boxing } from '@corecat/ui/lib/marquee'
import { transitions } from '@corecat/ui/motion'
import { cn } from 'cn'
import { ArrowLeft, CheckCheck, FolderInput, ListFilter, Menu, MoreHorizontal, Plus, Quote, Redo2, RotateCcw, Search, SquareCheck, Trash2, Undo2, Waypoints, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { drawn } from './Crashed'
import { toast } from 'sonner'
import { useBack } from '@corecat/ui/lib/back'
import { OnlineSection } from './online'
import { RelatedDialog, type Drawn } from './Related'
import { COMMANDS, item, pressed } from './commands'
import { useCompact } from './compact'
import { Details, DetailsWidth, openFile } from './Details'
import { attach } from './drive'
import { onPdfcat, openInPdfcat, openPaperInPdfcat, paperAt, pdfcatOpens } from './pdfcat'
import { AddDialog, CiteDialog, Confirm, copyCitation, ExportDialog, ImportDialog, importChosen, IntoDialog, type Importing } from './dialogs'
import type { Drop } from './drag'
import { Drawer } from './Drawer'
import { useSwipe } from './swipe'
import { read } from './formats'
import { takeHanded, takeItem, takeRelated } from './handed'
import { answerFamily } from './added'
import { OfferedDialog } from './Offered'
import { SendDialog } from './SendDialog'
import { ShareHead, SharingDialogs, startSharing, useSharing } from './Sharing'
import { ConfirmHost } from './Confirm'
import { SameHost } from './Same'
import { addAsked, type Incoming } from './same'
import { state as connState } from './hub'
import { currentLang, t, useLang } from './i18n'
import { Logo } from './icons'
import { FadeText } from './FadeText'
import { ItemList, sorted, type Sort } from './ItemList'
import { useKept } from './kept'
import { addCollection, addItems, byRank, libraryStore, changeItems, erase, isReady, keepFile, load, rankOf, redo, renameCollection, restore, searchable, trash, undo, useLibrary, useSteps, type Collection, type Csl, type Item, hasWords } from './library'
import { referenceOfPdf } from './lookup'
import { sectionKey, Sidebar, type Section } from './Sidebar'
import { files as driveFiles, sendFiles, startSync, useStorage } from './sync'
import { DriveHost } from '@corecat/ui/drive'
import { VerifyDialog } from './verify/VerifyDialog'
import { CheckBar } from './verify/CheckBar'
import { forget as forgetCheck, runStore, start as startCheck } from './verify/store'
import { matcher, NO_QUERY, SearchDialog, TidyDialog, type Query } from './tools'

/** Files dropped or chosen: PDFs each a reference of its own (found by the DOI in it, if there is one), added at once; lists of references
 * read (bibcat's own file with its collections too), one added at once, several to be chosen from first (`importing`) */
async function addFiles(files: File[], also: Partial<Item>): Promise<{ added: Item[]; importing: Importing | null }> {
  const pdfs: Incoming[] = [], lists: { name: string; read: ReturnType<typeof read> }[] = []
  for (const file of files) {
    if (/\.pdf$/i.test(file.name) || file.type === 'application/pdf') {
      const a = await keepFile(file)
      pdfs.push({ ...also, csl: await referenceOfPdf(file), files: [a] })
    } else {
      const found = read(await file.text())
      if (!found.items.length) toast.error(t('nothingRead', { name: file.name }))
      else lists.push({ name: file.name, read: found })
    }
  }
  // (several files: one list, their collections each its own)
  const importing: Importing = {
    name: lists.map((l) => l.name).join(', '),
    collections: lists.flatMap((l, k) => l.read.collections.map((c) => ({ ...c, id: `${k} ${c.id}`, parent: c.parent && `${k} ${c.parent}` }))),
    items: lists.flatMap((l, k) => l.read.items.map((i) => ({ ...i, collections: i.collections.map((c) => `${k} ${c}`) }))),
  }
  // (the PDFs, and a list of one: added at once, one already here asked about first; all of it one step)
  const one = importing.items.length === 1 && !importing.collections.length ? importing.items.splice(0, 1)[0]! : null
  const done = pdfs.length || one ? await addAsked([...pdfs, ...(one ? [{ ...one, tags: [...new Set([...(also.tags ?? []), ...one.tags])], collections: one.collections.length ? one.collections : also.collections ?? [] }] : [])]) : null
  if (pdfs.length) void sendFiles()
  told(done)
  return { added: done?.added ?? [], importing: importing.items.length ? importing : null }
}
/** How many were added, and brought up to date */
function told(done: { added: Item[]; updated: number } | null) {
  if (done?.added.length) toast.success(t('added', { n: String(done.added.length) }))
  if (done?.updated) toast.success(t('sameUpdated', { n: String(done.updated) }))
}
/** What's added to a part of the library goes there */
const alsoFor = (s: Section): Partial<Item> => s.kind === 'collection' ? { collections: [s.id] } : s.kind === 'tag' ? { tags: [s.tag] } : {}
const SPRING = { type: 'spring', stiffness: 520, damping: 30, mass: 0.9 } as const

/** A search that's a button until it's wanted: pressed (or Ctrl+F), it stretches into a field, a little past and back (tabcat's search,
 * as it opens); left empty, the words fade at once and it glides back around the glass, not past it, then gives a little squish as it
 * stops. (The glass is home no later than the words are gone.) `onOpen`: told when it opens and closes (a phone has only it then). */
function SearchBox({ query, onQuery, field, onOpen, onEnter }: { query: string; onQuery: (q: string) => void; field: React.RefObject<HTMLInputElement | null>; onOpen: (open: boolean) => void; /** Enter: looked for online too */ onEnter: () => void }) {
  const [open, setOpen] = useState(false), wide = open || !!query, [settle, setSettle] = useState(false), box = useRef<HTMLLabelElement>(null)
  useEffect(() => onOpen(wide), [wide])
  return (
    <label
      ref={box} data-search={wide ? 'open' : 'closed'} data-settle={settle || undefined}
      onClick={() => { setOpen(true); requestAnimationFrame(() => field.current?.focus()) }}
      onTransitionEnd={(e) => { if (e.propertyName === 'width' && e.target === box.current && !wide) setSettle(true) }} onAnimationEnd={() => setSettle(false)}
      className={cn('search-box bg-card ml-auto flex h-8 shrink-0 cursor-text items-center overflow-hidden rounded-full border', wide ? '' : 'hover:bg-accent/60 cursor-pointer border-transparent bg-transparent')}
      title={wide ? undefined : `${t('search')} (Ctrl+F)`}
    >
      <Search className="text-muted-foreground mx-[8px] size-4 shrink-0" />
      <input
        ref={field} type="search" value={query} onChange={(e) => onQuery(e.currentTarget.value)} placeholder={t('search')} aria-label={t('search')} tabIndex={wide ? 0 : -1}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)} onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onQuery(''); e.currentTarget.blur() } else if (e.key === 'Enter' && query.trim()) { e.preventDefault(); onEnter() } }}
        className="search-words min-w-0 flex-1 bg-transparent text-sm outline-none"
      />
      <AnimatePresence>{query && <motion.button key="clear" type="button" aria-label={t('clear')} initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.6 }} onClick={(e) => { e.preventDefault(); onQuery('') }} className="mr-2 shrink-0"><X className="text-muted-foreground size-3.5" /></motion.button>}</AnimatePresence>
    </label>
  )
}

/** What's shown at the head: a collection's name, which a click (or F2) has written anew there: the field fades in over the name, the words
 * where they were, and the count beside slides along as they grow. Too long for the room (a phone's), the name fades out at its end. */
function Heading({ title, count, collection, renaming, onRenaming }: { title: string; count: number; collection: Collection | null; renaming: boolean; onRenaming: (on: boolean) => void }) {
  const [text, setText] = useState(title), editing = renaming && !!collection, since = useRef(0)
  useEffect(() => { if (editing) setText(collection.name); else since.current = 0 }, [editing])
  const done = (name: string | null) => { if (collection && name && name !== collection.name) renameCollection(collection.id, name); onRenaming(false) }
  // (the same box either way: what's written in it, or the name; a field's edge comes and goes around it)
  const box = 'col-start-1 row-start-1 min-w-0 rounded-md border px-1.5 py-0.5 text-sm font-semibold'
  return (
    <h1 className="flex min-w-0 shrink items-center gap-1.5 whitespace-nowrap">
      <span className="-ml-1.5 inline-grid min-w-0 max-w-[min(40vw,28rem)]">
        <span aria-hidden className={cn(box, 'invisible overflow-hidden whitespace-pre border-transparent')}>{editing ? text || ' ' : title}</span>
        <AnimatePresence initial={false}>
          {editing ? (
            <motion.input
              key="field" autoFocus value={text} onChange={(e) => setText(e.currentTarget.value)} aria-label={t('rename')} size={1}
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.fast}
              onFocus={(e) => { const el = e.currentTarget; el.select(); requestAnimationFrame(() => el.select()); if (!since.current) since.current = performance.now() }} // (picked again a frame on: the name's put in just after it's focused)
              // (the focus taken from it just as it came, by something else on its way out (made inert as it goes), with nowhere else to go: back)
              onBlur={(e) => { const field = e.currentTarget; if (since.current < 0) return; if (!e.relatedTarget && performance.now() - since.current < 400) return void requestAnimationFrame(() => { if (field.isConnected) { field.focus(); field.select() } }); done(text.trim()) }}
              onKeyDown={(e) => { e.stopPropagation(); if (e.key === 'Enter') { since.current = -1; e.currentTarget.blur(); done(text.trim()) } if (e.key === 'Escape') { since.current = -1; e.currentTarget.blur(); setText(collection!.name); onRenaming(false) } }}
              className={cn(box, 'bg-card border-primary/60 ring-primary/20 w-full ring-3 outline-none')}
            />
          ) : (
            <motion.button
              key={`name ${title}`} type="button" data-heading disabled={!collection} title={collection ? `${t('rename')} (F2)` : undefined} onClick={() => onRenaming(true)}
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.fast}
              // (no width of its own: the one going doesn't hold the place wide as it fades, so the count glides either way)
              className={cn(box, 'w-0 min-w-full overflow-hidden border-transparent text-left transition-colors', collection && 'hover:bg-accent/70')}
            ><FadeText>{title}</FadeText></motion.button>
          )}
        </AnimatePresence>
      </span>
      <motion.span layout="position" transition={{ layout: SPRING }} className="text-muted-foreground shrink-0 text-sm font-normal tabular-nums"><ChangingText keeps="digits" text={String(count)} /></motion.span>
      {/* (a shared collection: who's in it, and what this account may do in it, as tabcat's workspace heading has them) */}
      {collection && <ShareHead collection={collection} />}
    </h1>
  )
}

/** What was being looked at when bibcat was last open */
function keptSection(): Section {
  try {
    const s = JSON.parse(localStorage.getItem('bibcat:section') ?? 'null') as Section | null
    if (s && ['all', 'unfiled', 'trash', 'collection', 'tag'].includes(s.kind)) return s
  } catch { /* none */ }
  return { kind: 'all' }
}

/** A dialog closed, not gone yet */
const LEAVING = '[data-slot=dialog-content][data-state=closed]'
let late = false // (a key pressed as one was leaving, told now)

export function App() {
  useLayoutEffect(drawn) // (each time it's drawn whole: see Crashed.tsx)
  useLang() // (all of it drawn anew in another language)
  const library = useLibrary(), compact = useCompact(), steps = useSteps()
  const [section, setSection] = useState<Section>(keptSection), [query, setQuery] = useState(''), [advanced, setAdvanced] = useState<Query | null>(null)
  // (what's been looked for online, of what's searched: once the typing stops a moment (or Enter), not each word as it's typed)
  const [online, setOnline] = useState<string | null>(null)
  useEffect(() => {
    const q = query.trim()
    if (q.length < 2) return
    const later = setTimeout(() => setOnline(q), 600)
    return () => clearTimeout(later)
  }, [query])
  const [sort, setSort] = useKept<string>('order', 'num up')
  const [picked, setPicked] = useState<Set<string>>(new Set()), [focus, setFocus] = useState<string | null>(null)
  const [asking, setAsking] = useState<null | { what: 'add'; to: Section } | { what: 'cite'; ids: string[] } | { what: 'export'; ids: string[]; name: string; drive?: boolean } | { what: 'search' } | { what: 'tidy' } | { what: 'verify' } | { what: 'emptyTrash' } | { what: 'send'; ids: string[] } | { what: 'into'; ids: string[] }>(null)
  const [importing, setImporting] = useState<(Importing & { also: Partial<Item> }) | null>(null)
  // (a phone's: the reference looked at, its details over the list, without it picked; and picking, begun by holding one, or by Select)
  const askReady = useAskReady()
  useEffect(() => { if (askReady) servePageToolsOnce(() => libraryStore.get()) }, [askReady])
  const [lookId, setLookId] = useState<string | null>(null), [selectMode, setSelectMode] = useState(false), selecting = compact && (selectMode || picked.size > 0)
  const stopSelecting = () => { setSelectMode(false); setPicked(new Set()) }
  /** One shown: its details, beside the list (picked), or over it on a phone */
  const look = (id: string) => { if (compact) { stopSelecting(); setLookId(id) } else { setPicked(new Set([id])); setFocus(id) } }
  // (the window made narrow or wide: the one looked at still is)
  const wasCompact = useRef(compact)
  useEffect(() => {
    if (wasCompact.current === compact) return
    wasCompact.current = compact
    if (compact) { if (picked.size === 1) { setLookId([...picked][0]!); setPicked(new Set()) } }
    else { setSelectMode(false); setLookId(null); if (lookId) { setPicked(new Set([lookId])); setFocus(lookId) } }
  }, [compact])
  const take = (files: File[], also: Partial<Item>) => void addFiles(files, also).then(({ added, importing }) => { if (added.length) show(added); if (importing) setImporting({ ...importing, also }) })
  const [searching, setSearching] = useState(false)
  // (what's being looked at, kept for the next time it's opened; a collection or tag that's gone since: all of them)
  useEffect(() => { try { localStorage.setItem('bibcat:section', JSON.stringify(section)) } catch { /* not kept */ } }, [section])
  useEffect(() => {
    if (!isReady()) return
    if ((section.kind === 'collection' && !library.collections.has(section.id)) || (section.kind === 'tag' && ![...library.items.values()].some((i) => !i.trashed && i.tags.includes(section.tag)))) setSection({ kind: 'all' })
  }, [library])
  const [related, setRelated] = useState<Drawn | null>(null)
  const [drawer, setDrawer] = useState(false), [dropping, setDropping] = useState(false), [renaming, setRenaming] = useState(false), [detailsWidth, setDetailsWidth] = useState(380)
  const picker = useRef<HTMLInputElement>(null), search = useRef<HTMLInputElement>(null), importTo = useRef<Section>(section), fresh = useRef<string | null>(null)
  useEffect(() => {
    let stop = () => {}
    // (the library first; then followed through the hub (sync.ts), and other apps answered (`add`: Offered.tsx))
    // (a paper handed to show the related works of, not added: as an item of its own that isn't in the library)
    const unrelated = takeRelated((csl) => setRelated({ source: { item: { id: `handed ${Date.now()}`, csl, tags: [], collections: [], files: [], note: '', added: 0, modified: 0 } }, handed: true }))
    const unitem = takeItem((id) => opening.current(id))
    void load().then(() => { stop = takeHanded(() => {}); answerFamily(); return startSync() }).then(() => { startSharing() })
    return () => { stop(); unrelated(); unitem() }
  }, [])

  const order: Sort = { by: sort.split(' ')[0] as Sort['by'], down: sort.endsWith('down') }
  const all = [...library.items.values()], test = advanced ? matcher(advanced, library.collections) : null
  const inSection = all.filter((i) => test ? test(i) : section.kind === 'trash' ? i.trashed : !i.trashed && (
    section.kind === 'all' || (section.kind === 'unfiled' && !i.collections.length) || (section.kind === 'collection' && i.collections.includes(section.id)) || (section.kind === 'tag' && i.tags.includes(section.tag))))
  // (each one's number: its place in the library's own order, among those shown here; the same whichever way they're sorted)
  const numbers = useMemo(() => new Map([...inSection].sort((a, b) => rankOf(a) - rankOf(b)).map((i, k) => [i.id, k + 1])), [library, section, advanced])
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  const shown = useMemo(() => sorted(words.length ? inSection.filter((i) => hasWords(searchable(i), words)) : inSection, order, numbers), [library, section, query, sort, numbers, advanced])
  // (in a collection, those in it: as folders, above its references)
  const collection = section.kind === 'collection' && !advanced ? library.collections.get(section.id) ?? null : null
  const folders = collection && !words.length ? [...library.collections.values()].filter((c) => c.parent === collection.id).sort(byRank).map((c) => ({ collection: c, count: all.filter((i) => !i.trashed && i.collections.includes(c.id)).length })) : []
  const sharing = useSharing(), stored = useStorage(), sharingNow = () => !!connState().hub.server && !!connState().hub.user
  const [pdfcatOpen, setPdfcatOpen] = useState(pdfcatOpens)
  useEffect(() => onPdfcat(() => setPdfcatOpen(pdfcatOpens())), [])
  const one = compact ? (lookId ? library.items.get(lookId) : undefined) : focus && picked.size === 1 && picked.has(focus) ? library.items.get(focus) : undefined
  const title = advanced ? t('advancedSearch') : section.kind === 'all' ? t('all') : section.kind === 'unfiled' ? t('unfiled') : section.kind === 'trash' ? t('trash') : section.kind === 'tag' ? `#${section.tag}` : collection?.name ?? ''
  /** one of one's own, shown: where it is, if it isn't in what's shown */
  const showMine = (id: string) => { if (!shown.some((i) => i.id === id)) { go({ kind: 'all' }); setQuery('') } look(id) }
  // (one asked for by its address, #item=: where it is, picked, and scrolled to)
  const [reveal, setReveal] = useState<{ id: string } | null>(null), opening = useRef((_: string) => {})
  opening.current = (id) => {
    const trashed = !!libraryStore.get().items.get(id)?.trashed
    go({ kind: trashed ? 'trash' : 'all' }); setQuery(''); look(id); setReveal({ id })
  }
  const show = (items: Item[]) => { if (items.length === 1) look(items[0]!.id); else if (!compact) setPicked(new Set(items.map((i) => i.id))) }
  // (where it's been: the mouse's Back and Forward buttons go between them)
  // (a place: the section, and what askcat's view tools change in it too: the search, the filter, those picked, the one open)
  const been = useRef<{ back: Place[]; forth: Place[] }>({ back: [], forth: [] })
  const here = (): Place => ({ section, query, advanced, picked: [...picked], look: compact ? lookId : focus })
  const keep = (p: Place, by?: 'back' | 'forth') => {
    if (by === 'back') been.current.forth.push(p)
    else { been.current.back.push(p); if (by !== 'forth') been.current.forth = [] }
    if (been.current.back.length > 100) been.current.back.shift()
  }
  const go = (to: Section, by?: 'back' | 'forth') => {
    if (sectionKey(to) !== sectionKey(section)) keep(here(), by)
    setSection(to); setAdvanced(null); stopSelecting(); setLookId(null); setFocus(null); setRenaming(false)
  }
  /** Shown as it was there (Back or Forward to a place) */
  const showPlace = (p: Place) => {
    setSection(p.section); setQuery(p.query); setAdvanced(p.advanced); setRenaming(false)
    setSelectMode(compact && p.picked.length > 1); setPicked(new Set(compact && p.picked.length < 2 ? [] : p.picked))
    if (compact) setLookId(p.look); else setFocus(p.look)
  }
  /** askcat's view tool moving the page: where it was kept, so Back comes back to it */
  const goView = (to: Partial<Place>) => { keep(here()); showPlace({ ...here(), ...to }) }
  const there = (p: Place) => p.section.kind !== 'collection' || libraryStore.get().collections.has(p.section.id)
  /** To where it was before (or, forth, after); false: nowhere */
  const stepTo = (by: 'back' | 'forth') => {
    const from = been.current[by]
    let to = from.pop()
    while (to && !there(to)) to = from.pop()
    if (to) { keep(here(), by); showPlace(to) }
    return !!to
  }
  // (askcat's view tools: this page, as drawn last)
  const now = useRef<PageNow | null>(null)
  useEffect(() => askReady ? addViews(() => now.current!) : undefined, [askReady])
  now.current = { library, place: here(), shown, title, move: goView, sortBy: (by, down) => setSort(`${by} ${down ? 'down' : 'up'}`), open: openFile }
  useEffect(() => {
    const step = (e: MouseEvent) => {
      if (e.button !== 3 && e.button !== 4) return
      e.preventDefault() // (not the browser's own Back: this page would be left)
      if (e.type !== 'mouseup') return
      stepTo(e.button === 3 ? 'back' : 'forth')
    }
    window.addEventListener('mousedown', step)
    window.addEventListener('mouseup', step)
    return () => { window.removeEventListener('mousedown', step); window.removeEventListener('mouseup', step) }
  })
  useEffect(() => { if (isReady() && section.kind === 'collection' && !library.collections.has(section.id)) go({ kind: 'all' }) }, [library])
  // (one written by hand, left as it was made, with nothing in it: not kept)
  useEffect(() => {
    const was = fresh.current
    if (!was || was === one?.id) return
    fresh.current = null
    const it = library.items.get(was)
    if (it && !it.csl.title && !it.csl.author?.length && !it.files.length && !it.note) erase([was])
  }, [one?.id])
  const act = {
    add: (to: Section) => { if (sectionKey(to) !== sectionKey(section)) go(to); setAsking({ what: 'add', to }) },
    import: (to: Section) => { importTo.current = to; picker.current?.click() },
    export: (items: Item[], name: string) => setAsking({ what: 'export', ids: items.map((i) => i.id), name }),
    search: () => setAsking({ what: 'search' }),
    related: (items: Item[], name: string) => setRelated({ items, name }),
    tidy: () => setAsking({ what: 'tidy' }),
    // (the same ones as are being checked: that's shown; others: checked instead)
    verify: (items: Item[], name: string) => {
      const ids = items.map((i) => i.id), now = runStore.get()
      if (!(now?.running && now.ids.length === ids.length && now.ids.every((id, k) => id === ids[k]))) startCheck(ids, name)
      setAsking({ what: 'verify' })
    },
    // (from the tools: those of what's open)
    verifyAll: () => act.verify(inSection.filter((i) => !i.trashed), title),
  }
  const dropped = (ids: string[], on: Drop) => {
    if (on.kind === 'trash') return trash(ids)
    if (on.kind === 'unfiled') return changeItems(ids, () => ({ collections: [] }))
    changeItems(ids, (i) => ({ collections: i.collections.includes(on.id) ? i.collections : [...i.collections, on.id] }))
    toast.success(t('filedInto', { n: String(ids.length), name: library.collections.get(on.id)?.name ?? '' }))
  }

  // In pdfcat: its PDF, handed to pdfcat's page; with none, where it's published, by pdfcat where it can be asked (pdfcat.ts)
  const pdfcatOf = (it: Item) => {
    const pdf = it.files.find((f) => /\.pdf$/i.test(f.name)), url = paperAt(it.csl)
    if (pdf) return () => openInPdfcat(pdf, url)
    if (url && pdfcatOpen) return () => void openPaperInPdfcat(url)
  }
  const itemsOf = (ids: Iterable<string>) => [...ids].map((id) => library.items.get(id)).filter((i): i is Item => !!i)
  const menu = (ids: Set<string>): MenuItem[][] => {
    const items = itemsOf(ids), some = items.length > 0, file = items.length === 1 ? items[0]!.files[0] : undefined, inPdfcat = items.length === 1 ? pdfcatOf(items[0]!) : undefined
    const everyone = [item('selectAll', shown.length ? () => setPicked(new Set(shown.map((i) => i.id))) : undefined)]
    if (section.kind === 'trash' && !advanced) return [[item('restore', some ? () => restore(ids) : undefined)], everyone, [item('erase', some ? () => erase(ids) : undefined)]]
    // (by the shared order of every app's menus, csw-studio task 07: open / make, change / copy, send / select / remove)
    const toFile = item('export', some ? () => act.export(items, title) : undefined)
    const toDrive = sharing && stored ? item('exportToDrive', some ? () => setAsking({ what: 'export', ids: [...ids], name: items.length === 1 ? String(items[0]!.csl.title ?? '') || title : title, drive: true }) : undefined, t('exportToDbcat')) : null
    return [
      // (Open in pdfcat only where there's a PDF or a paper to open: else not there at all)
      [item('open', file && (() => void openFile(file))), ...(inPdfcat ? [item('openPdfcat', inPdfcat)] : []), ...(items.length === 1 ? [{ label: t('related'), icon: Waypoints, run: () => setRelated({ source: { item: items[0]! } }) }] : []),
        // (askcat, where it can answer: the command window, about these)
        ...(askReady && some ? [{ label: t('askAbout'), icon: AskcatMark, focuses: true, run: () => askAboutItems(items) }] : [])],
      // (a finger carries nothing to a collection at the side: asked for here)
      [item('cite', some ? () => setAsking({ what: 'cite', ids: [...ids] }) : undefined), item('verify', some ? () => act.verify(items, items.length === 1 ? String(items[0]!.csl.title ?? '') : title) : undefined, items.length === 1 ? t('verifyOne') : undefined), ...(compact ? [item('intoCollection', some ? () => setAsking({ what: 'into', ids: [...ids] }) : undefined)] : [])],
      // (to another account's mailbox: connected only; to dbcat: with My files there, under Export)
      [item('copyCitation', some ? () => void copyCitation(items) : undefined), ...(sharing ? [item('send', some ? () => setAsking({ what: 'send', ids: [...ids] }) : undefined)] : []),
        toDrive ? { label: t('exportMenu'), icon: COMMANDS.export.icon, items: [{ ...toFile, label: t('exportToFile') }, toDrive] } : toFile],
      everyone,
      [...(collection ? [item('outOfCollection', some ? () => changeItems(ids, (i) => ({ collections: i.collections.filter((c) => c !== collection.id) })) : undefined)] : []), item('trash', some ? () => { trash(ids); setPicked(new Set()) } : undefined)],
    ]
  }
  const draws = (items: Item[], name: string): MenuItem => ({ label: t('lineageMenu'), icon: Waypoints, run: items.length > 1 ? () => setRelated({ items, name }) : undefined })
  const folderMenu = (c: Collection): MenuItem[][] => [[{ label: t('open'), icon: ListFilter, run: () => go({ kind: 'collection', id: c.id }) }, draws(all.filter((i) => !i.trashed && i.collections.includes(c.id)), c.name)], [item('export', () => act.export(all.filter((i) => !i.trashed && i.collections.includes(c.id)), c.name), t('exportAll', { name: c.name }))]]

  // Keys, as the menus say. (Escape: what's on top first: a dialog, then what's picked. A dialog or a menu open has its own keys.)
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (boxing.get()) return // (a box being drawn: Escape is its, and nothing's done to what it'd pick yet)
      if (document.querySelector('[role=dialog][data-state=open], [role=menu], [data-drawer]')) return
      // (a dialog still on its way out, which would take the focus back from what the key opens: the key, once it's gone; or, the pointer
      // pressed before that, just then, so that it comes before what that press does. Something else open by then: the key isn't for it)
      if (!late && document.querySelector(LEAVING) && !['Shift', 'Control', 'Alt', 'Meta'].includes(e.key)) {
        e.preventDefault(); e.stopImmediatePropagation()
        const again = { key: e.key, code: e.code, shiftKey: e.shiftKey, ctrlKey: e.ctrlKey, metaKey: e.metaKey, altKey: e.altKey, bubbles: true, cancelable: true }
        let told = false
        const tell = () => {
          if (told) return
          told = true
          window.removeEventListener('pointerdown', tell, { capture: true })
          if (document.querySelector('[role=dialog][data-state=open], [role=menu][data-state=open]')) return
          const at = document.activeElement
          late = true
          try { (!at || at.closest(LEAVING) ? document.body : at).dispatchEvent(new KeyboardEvent('keydown', again)) } finally { late = false }
        }
        window.addEventListener('pointerdown', tell, { capture: true })
        const wait = (n: number) => requestAnimationFrame(() => (!told && document.querySelector(LEAVING) && n < 60 ? wait(n + 1) : tell()))
        return wait(0)
      }
      if (pressed(e, 'undo') || pressed(e, 'redo')) { if (isTyping(e.target)) return; e.preventDefault(); if (pressed(e, 'undo')) undo(); else redo(); return }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f' || (e.ctrlKey || e.metaKey) && e.code === 'KeyF') { e.preventDefault(); search.current?.focus(); search.current?.select(); return }
      if (isTyping(e.target)) return
      const ids = compact && one && !picked.size ? [one.id] : [...picked], items = itemsOf(ids), trashView = section.kind === 'trash' && !advanced
      const run = (fn: () => void) => { e.preventDefault(); fn() }
      if (pressed(e, 'selectAll')) run(() => setPicked(new Set(shown.map((i) => i.id))))
      else if (pressed(e, 'copyCitation') && items.length) run(() => void copyCitation(items))
      else if (pressed(e, 'cite') && items.length) run(() => setAsking({ what: 'cite', ids }))
      else if (pressed(e, 'send') && items.length && sharingNow()) run(() => setAsking({ what: 'send', ids }))
      else if (pressed(e, 'add') && !trashView) run(() => setAsking({ what: 'add', to: section }))
      else if (pressed(e, 'newCollection')) run(() => { const made = addCollection(t('collectionUntitled'), collection?.id ?? null); go({ kind: 'collection', id: made.id }); setRenaming(true) })
      else if (pressed(e, 'import') && !trashView) run(() => act.import(section))
      else if (pressed(e, 'export')) run(() => act.export(items.length ? items : inSection, title))
      else if (pressed(e, 'verify') && items.length) run(() => act.verify(items, items.length === 1 ? String(items[0]!.csl.title ?? '') : title))
      else if (pressed(e, 'rename') && collection) run(() => setRenaming(true))
      else if (pressed(e, 'openPdfcat') && one && pdfcatOf(one)) run(pdfcatOf(one)!)
      else if (pressed(e, 'open') && one?.files[0]) run(() => void openFile(one.files[0]!))
      else if (pressed(e, 'restore') && trashView && items.length) run(() => restore(ids))
      else if (pressed(e, 'outOfCollection') && collection && items.length) run(() => changeItems(ids, (i) => ({ collections: i.collections.filter((c) => c !== collection.id) })))
      else if ((pressed(e, 'trash') || pressed(e, 'erase')) && items.length) run(() => { if (trashView) erase(ids); else trash(ids); setPicked(new Set()) })
      else if (e.key === 'Escape' && ((compact && one) || selecting || picked.size || advanced)) run(() => { if (compact && one) setLookId(null); else if (selecting || picked.size) stopSelecting(); else setAdvanced(null) })
    }
    // (before a dialog's own: one open then, Escape is its)
    window.addEventListener('keydown', key, { capture: true })
    return () => window.removeEventListener('keydown', key, { capture: true })
  })
  // Files dropped anywhere: added (on a reference's details, attached there instead)
  useEffect(() => {
    const over = (e: DragEvent) => { if (e.dataTransfer?.types.includes('Files')) { e.preventDefault(); setDropping(true) } }
    const leave = (e: DragEvent) => { if (!e.relatedTarget) setDropping(false) }
    const drop = (e: DragEvent) => {
      setDropping(false)
      const files = [...(e.dataTransfer?.files ?? [])]
      if (!files.length) return
      e.preventDefault()
      if ((e.target as Element).closest?.('[data-details]') && one) return void attach(one.id, files)
      take(files, alsoFor(section))
    }
    window.addEventListener('dragover', over)
    window.addEventListener('dragleave', leave)
    window.addEventListener('drop', drop)
    return () => { window.removeEventListener('dragover', over); window.removeEventListener('dragleave', leave); window.removeEventListener('drop', drop) }
  })
  // The system's Back (a phone): the drawer, the details, the search (a detailed one's results) first; then where it was before (a collection in one, from it), as
  // the mouse's Back goes, and with nowhere before, all references. Its end is all references: only from there is bibcat left
  // (each held on its own, the latest opened closed first: corecat's rule, every app's)
  // (on a touch screen of any width, and in a narrow window)
  // (the sections gone into: as many Backs as lead back to all references, each to the one before)
  const home = (p: Place) => p.section.kind === 'all' && !p.query && !p.advanced
  const path = been.current.back.filter(there), sinceAll = [...path].reverse().findIndex(home)
  useBack(compact, home(here()) ? 0 : Math.min(40, (sinceAll < 0 ? path.length : sinceAll) + 1), () => { if (!stepTo('back')) go({ kind: 'all' }) })
  useBack(compact, !!advanced, () => setAdvanced(null))
  useBack(compact, searching, () => { setQuery(''); search.current?.blur() })
  useBack(compact, selecting || picked.size > 0, stopSelecting)
  useBack(compact, compact && !!one, () => setLookId(null))
  useBack(compact, renaming, () => setRenaming(false))
  useBack(compact, drawer, () => setDrawer(false))
  // (a swipe from the left, while picking, ends it, as dbcat's does: the drawer isn't pulled out then)
  useSwipe(selecting && !drawer && !one, stopSelecting)

  const empty = (
    <motion.div key="empty" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={transitions.base} className="m-auto flex max-w-sm flex-col items-center gap-3 p-8 text-center">
      {!isReady() ? <Spinner className="size-7" /> : query || advanced ? <p className="text-muted-foreground text-sm">{t('noMatch')}</p> : section.kind === 'trash' ? <p className="text-muted-foreground text-sm">{t('trashEmpty')}</p> : (
        <>
          <Logo className="text-primary size-14" />
          <h1 className="text-lg font-semibold">{t(all.length ? 'emptyHere' : 'emptyTitle')}</h1>
          <p className="text-muted-foreground text-sm whitespace-pre-line break-keep">{t('emptyText')}</p>
          <Button className="mt-2" onClick={() => setAsking({ what: 'add', to: section })}><Plus /> {t('add')}</Button>
        </>
      )}
    </motion.div>
  )
  const asked = asking && (asking.what === 'cite' || asking.what === 'export' || asking.what === 'send') ? itemsOf(asking.ids) : null
  const inTrash = section.kind === 'trash' && !advanced
  const sidebar = (picked?: () => void) => <Sidebar section={advanced ? { kind: 'all' } : section} onSection={go} onPicked={picked} act={act} />
  const step = (what: 'undo' | 'redo') => (
    <motion.span layout="position" transition={{ layout: SPRING }}>
      <Button variant="ghost" size="icon-sm" aria-label={t(what)} title={`${t(what)} (${COMMANDS[what].shortcut})`} disabled={!steps[what]} onClick={() => (what === 'undo' ? undo() : redo())}>{what === 'undo' ? <Undo2 /> : <Redo2 />}</Button>
    </motion.span>
  )

  return (
    <div className="flex h-dvh overflow-hidden">
      <DetailsWidth onWidth={setDetailsWidth} />
      <input ref={picker} type="file" multiple hidden accept=".bib,.bibtex,.ris,.enw,.json,.pdf,application/pdf" onChange={(e) => { const files = [...(e.currentTarget.files ?? [])]; e.currentTarget.value = ''; if (files.length) { const to = importTo.current; importTo.current = section; take(files, alsoFor(to)) } }} />
      {!compact && <aside className="w-60 shrink-0 border-r">{sidebar()}</aside>}
      <main className="relative flex min-w-0 flex-1 flex-col">
        {/* (a phone picking: how many, all of them, what's most done with them, the rest under More; × ends it: dbcat's bar) */}
        <AnimatePresence>
          {selecting && (
            <motion.div key="picked" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={transitions.fast} id="picked-bar" className="bg-background absolute inset-x-0 top-0 z-20 flex h-12 items-center gap-0.5 border-b px-1.5">
              <Button size="icon" variant="ghost" id="picked-close" aria-label={t('close')} onClick={stopSelecting}><X /></Button>
              <span className="min-w-0 flex-1 truncate text-sm font-medium" id="picked-count">{t('selectedN', { n: String(picked.size) })}</span>
              <Button size="icon" variant="ghost" id="picked-all" aria-label={t('selectAll')} title={t('selectAll')} onClick={() => setPicked(new Set(shown.map((i) => i.id)))}><CheckCheck /></Button>
              {inTrash ? <>
                <Button size="icon" variant="ghost" id="picked-restore" aria-label={t('restore')} title={t('restore')} disabled={!picked.size} onClick={() => { restore(picked); stopSelecting() }}><RotateCcw /></Button>
                <Button size="icon" variant="ghost" id="picked-erase" aria-label={t('eraseNow')} title={t('eraseNow')} disabled={!picked.size} onClick={() => { erase(picked); stopSelecting() }}><Trash2 className="text-destructive" /></Button>
              </> : <>
                <Button size="icon" variant="ghost" id="picked-cite" aria-label={t('cite')} title={t('cite')} disabled={!picked.size} onClick={() => setAsking({ what: 'cite', ids: [...picked] })}><Quote /></Button>
                <Button size="icon" variant="ghost" id="picked-into" aria-label={t('intoCollection')} title={t('intoCollection')} disabled={!picked.size} onClick={() => setAsking({ what: 'into', ids: [...picked] })}><FolderInput /></Button>
                <Button size="icon" variant="ghost" id="picked-trash" aria-label={t('toTrash')} title={t('toTrash')} disabled={!picked.size} onClick={() => { trash(picked); stopSelecting() }}><Trash2 /></Button>
                <ButtonMenu label={t('more')} items={menu(picked).flat()}><Button size="icon" variant="ghost" id="picked-more" aria-label={t('more')} disabled={!picked.size}><MoreHorizontal /></Button></ButtonMenu>
              </>}
            </motion.div>
          )}
        </AnimatePresence>
        <header data-searching={compact && searching ? '' : undefined} className="flex h-12 shrink-0 items-center gap-1.5 border-b px-3">
          {compact && <Button variant="ghost" size="icon" aria-label={t('menu')} onClick={() => setDrawer(true)}><Menu /></Button>}
          <Heading title={title} count={shown.length} collection={collection} renaming={renaming} onRenaming={setRenaming} />
          {advanced && <Button variant="ghost" size="icon-xs" aria-label={t('clear')} title={t('clear')} onClick={() => setAdvanced(null)}><X /></Button>}
          <SearchBox query={query} onQuery={setQuery} field={search} onOpen={setSearching} onEnter={() => setOnline(query.trim())} />
          {compact && shown.length > 0 && <Button variant="ghost" size="icon-sm" id="select" aria-label={t('select')} title={t('select')} onClick={() => setSelectMode(true)}><SquareCheck /></Button>}
          {/* (a phone has no room for these two: under More there) */}
          {!compact && <>{step('undo')}{step('redo')}</>}
          {/* (Add, or in the trash, Empty trash: the one button, its size, colour and words going from one to the other; what's before it slides along) */}
          <motion.button
            type="button" layout data-main-action={inTrash ? 'empty' : 'add'} transition={{ layout: SPRING }} title={inTrash ? undefined : `${t('add')} (N)`}
            disabled={inTrash && !inSection.length} onClick={() => inTrash ? setAsking({ what: 'emptyTrash' }) : setAsking({ what: 'add', to: section })}
            className={cn(' ml-1 flex h-8 shrink-0 items-center gap-1.5 overflow-hidden rounded-md px-3 text-sm font-medium whitespace-nowrap transition-[background-color,color,border-color,opacity] duration-300 outline-none disabled:opacity-50',
              inTrash ? 'text-destructive hover:bg-destructive/10 border-destructive/40 border bg-transparent' : 'bg-action text-primary-foreground hover:bg-action-hover border border-transparent shadow-xs')}
          >
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.span key={inTrash ? 'empty' : 'add'} initial={{ opacity: 0, filter: 'blur(2px)' }} animate={{ opacity: 1, filter: 'blur(0px)' }} exit={{ opacity: 0, filter: 'blur(2px)' }} transition={transitions.fast} className="flex items-center gap-1.5">
                {inTrash ? <Trash2 className="size-4" /> : <Plus className="size-4" />}<span className="max-sm:sr-only">{t(inTrash ? 'emptyTrash' : 'add')}</span>
              </motion.span>
            </AnimatePresence>
          </motion.button>
          <motion.span layout="position" transition={{ layout: SPRING }}>
            <ButtonMenu label={t('more')} items={[
              ...(compact ? [item('undo', steps.undo ? undo : undefined), item('redo', steps.redo ? redo : undefined)] : []),
              item('import', inTrash ? undefined : () => act.import(section)),
              item('export', inSection.length && !inTrash ? () => act.export(inSection, title) : undefined, t('exportAll', { name: title })),
              ...(inTrash ? [] : [draws(inSection, title)]),
            ]}>
              <Button variant="ghost" size="icon-sm" aria-label={t('more')} title={t('more')}><MoreHorizontal /></Button>
            </ButtonMenu>
          </motion.span>
        </header>
        {/* (another part of the library: those in both slide to their places, the others fade out and in) */}
        <ItemList
          items={shown} numbers={numbers} folders={folders} onFolder={(id) => go({ kind: 'collection', id })} picked={picked} selecting={selecting} onOpen={look} compact={compact} empty={empty} beside={!compact && !!one} menu={menu} folderMenu={folderMenu}
          online={query.trim().length > 1 && !advanced && !inTrash ? <OnlineSection text={online === query.trim() ? online : null} also={alsoFor(section)} onShow={showMine} onAdded={show} /> : undefined}
          ordered={!inTrash} onDrop={dropped} onPick={(ids, f) => { setPicked(ids); setFocus(f ?? null) }} reveal={reveal} sort={order} onSort={(to) => setSort(`${to.by} ${to.down ? 'down' : 'up'}`)}
        />
        <CheckBar hidden={asking?.what === 'verify'} onOpen={() => setAsking({ what: 'verify' })} />
        <BibcatCommand library={library} picked={() => itemsOf(compact && one && !picked.size ? [one.id] : picked)} section={advanced ? { kind: 'all' } : section} />
      </main>
      {!compact && (
        <SidePanel id="details" side="right" title={t('details')} glide={{ duration: 0.2, ease: [0.35, 0.1, 0.15, 1] }} width={{ initial: detailsWidth, min: detailsWidth, max: Math.max(detailsWidth, 720) }} open={!!one} text={{ resize: t('resize') }} className="bg-muted">
          {() => one ? <ScrollArea className="flex-1"><Details item={one} onCite={() => setAsking({ what: 'cite', ids: [one.id] })} onRelated={() => setRelated({ source: { item: one } })} onClose={() => setPicked(new Set())} /></ScrollArea> : null}
        </SidePanel>
      )}
      <AnimatePresence>
        {compact && one && (
          <motion.div key="details" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 16 }} transition={transitions.fast} className="bg-muted fixed inset-0 z-40 flex flex-col">
            <div className="flex h-12 shrink-0 items-center border-b px-2"><Button variant="ghost" size="icon" aria-label={t('back')} onClick={() => setLookId(null)}><ArrowLeft /></Button></div>
            <ScrollArea className="flex-1"><Details item={one} onCite={() => setAsking({ what: 'cite', ids: [one.id] })} onRelated={() => setRelated({ source: { item: one } })} onClose={() => setLookId(null)} /></ScrollArea>
          </motion.div>
        )}
      </AnimatePresence>
      {compact && (
        <Drawer open={drawer} onOpen={compact && !selecting ? () => setDrawer(true) : undefined} onClose={() => setDrawer(false)} tab="library" tabs={[{ value: 'library', label: t('library') }]} onTab={() => {}}>
          {() => sidebar(() => setDrawer(false))}
        </Drawer>
      )}
      <div aria-hidden className={cn('border-primary/60 bg-primary/5 pointer-events-none fixed inset-2 z-50 grid place-items-center rounded-xl border-2 border-dashed transition-opacity duration-200', dropping ? 'opacity-100' : 'opacity-0')}>
        <p className="bg-card rounded-full px-4 py-2 text-sm font-medium shadow">{t('dropHere')}</p>
      </div>
      <AddDialog open={asking?.what === 'add'} onClose={() => setAsking(null)} onShow={showMine} onImport={() => act.import(asking?.what === 'add' ? asking.to : section)} onAdded={show} onByHand={(id) => { fresh.current = id }} also={alsoFor(asking?.what === 'add' ? asking.to : section)} />
      <CiteDialog items={asking?.what === 'cite' ? asked : null} onClose={() => setAsking(null)} />
      <RelatedDialog of={related} also={alsoFor(section)} onClose={() => setRelated(null)} onShow={(ids) => {
        setRelated(null)
        if (ids.length === 1) return showMine(ids[0]!)
        if (!ids.every((id) => shown.some((i) => i.id === id))) { go({ kind: 'all' }); setQuery('') }
        if (!compact) setPicked(new Set(ids))
      }} />
      <ExportDialog items={asking?.what === 'export' ? asked : null} name={asking?.what === 'export' ? asking.name : title} drive={asking?.what === 'export' && !!asking.drive} onClose={() => setAsking(null)} />
      <SearchDialog open={asking?.what === 'search'} query={advanced ?? NO_QUERY} onClose={() => setAsking(null)} onShow={(q) => { setAsking(null); setPicked(new Set()); setAdvanced(q) }} onExport={(items) => act.export(items, t('advancedSearch'))} />
      <ImportDialog what={importing} onClose={() => setImporting(null)} onImport={(chosen) => { if (!importing) return; const what = importing; setImporting(null); void importChosen(what, chosen, what.also).then((done) => { if (done) { show(done.added); told(done) } }) }} />
      <Confirm open={asking?.what === 'emptyTrash'} title={t('emptyTrashTitle', { n: String(inSection.length) })} text={t('emptyTrashText')} action={t('emptyTrash')} onYes={() => erase(inSection.map((i) => i.id))} onClose={() => setAsking(null)} />
      <TidyDialog open={asking?.what === 'tidy'} onClose={() => setAsking(null)} />
      <OfferedDialog />
      <SendDialog items={asking?.what === 'send' ? asked : null} onClose={() => setAsking(null)} />
      <IntoDialog ids={asking?.what === 'into' ? asking.ids : null} onClose={() => setAsking(null)} onInto={(id, ids) => { dropped(ids, { kind: 'collection', id }); stopSelecting() }}
        onNew={(ids) => { const made = addCollection(t('collectionUntitled'), null); changeItems(ids, (i) => ({ collections: [...i.collections, made.id] })); setLookId(null); go({ kind: 'collection', id: made.id }); setRenaming(true) }} />
      <SharingDialogs />
      <ConfirmHost />
      <SameHost />
      <DriveHost files={driveFiles} lang={currentLang()} />
      <VerifyDialog open={asking?.what === 'verify'} onClose={() => { setAsking(null); forgetCheck() }} onShow={(id) => { if (!inSection.some((i) => i.id === id)) go({ kind: 'all' }); look(id) }} />
      <Toaster />
      <Tooltips />
    </div>
  )
}
