import { AskAbout } from './ask'
import { Button } from '@corecat/ui/components/button'
import { Select } from '@corecat/ui/components/select'
import { openInPdfcat, paperAt } from './pdfcat'
import { PdfcatMark } from './icons'
import { Spinner } from '@corecat/ui/components/spinner'
import { transitions } from '@corecat/ui/motion'
import { cn } from 'cn'
import { Check, ChevronRight, ExternalLink, File, FileText, FolderPlus, HardDrive, Paperclip, Quote, RotateCcw, Search, Trash2, Waypoints, X } from 'lucide-react'
import { AnimatePresence, motion, useIsPresent } from 'motion/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { toast } from 'sonner'
import { currentLang, t, type TextKey } from './i18n'
import { nameParts } from './verify/names'
import { changeItems, familyOf, restore, trash, useLibrary, webLink, type Attachment, type Csl, type Item, type Name } from './library'
import { attach, attachFromDrive, bringBack, detach } from './drive'
import { findPdf } from './find-pdf'
import { fileFor, files, stateOf, useDrive, useDriveSeen, useStorage } from './sync'
import { useConn } from './hub'
import { isStamped, PutRight } from './stamped'

/** The kinds of reference there are to choose from (CSL's, the ones most often met) */
export const TYPES = ['article-journal', 'paper-conference', 'article', 'book', 'chapter', 'thesis', 'report', 'webpage', 'dataset', 'software', 'manuscript', 'patent'] as const

// A date as it's written (2016, 2016-06, 2016-06-27) and as CSL has it
const dateOf = (csl: Csl) => csl.issued?.['date-parts']?.[0]?.map((p, i) => (i ? String(p).padStart(2, '0') : String(p))).join('-') ?? csl.issued?.literal ?? ''
const issued = (text: string): Csl['issued'] | undefined => {
  const s = text.trim()
  if (!s) return undefined
  const m = /^(\d{4})(?:[-./](\d{1,2})(?:[-./](\d{1,2}))?)?$/.exec(s)
  return m ? { 'date-parts': [[m[1], m[2], m[3]].filter(Boolean).map(Number)] } : { literal: s }
}
// Names, one a line, as "Family, Given" (or just one name: an organisation's)
const namesText = (names: Name[] = []) => names.map((n) => (n.literal ? n.literal : [familyOf({ ...n, given: '' }), n.given].filter(Boolean).join(', '))).join('\n')
const names = (text: string): Name[] => text.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => {
  const [family, given] = l.split(/,\s*/, 2)
  if (given !== undefined) return { family, given }
  const { given: first, family: last, suffix } = nameParts(l)
  return first ? { given: first, family: [last, suffix].filter(Boolean).join(' ') } : { literal: l }
})

// (shown by the browser as they are; any other kind is downloaded: opened, a page (HTML, SVG) would be one at bibcat's own address)
const SHOWN = new Set(['application/pdf', 'image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/avif', 'text/plain'])
/** Opens an attached file: kept here, or fetched from the server */
export async function openFile(a: Attachment) {
  const blob = await fileFor(a)
  if (!blob) return void toast.error(t('fileMissing', { name: a.name }))
  const said = blob.type.split(';')[0]!.trim().toLowerCase(), type = /\.pdf$/i.test(a.name) ? 'application/pdf' : SHOWN.has(said) ? said : 'application/octet-stream'
  const url = URL.createObjectURL(new Blob([blob], { type }))
  window.open(url, '_blank', 'noopener')
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
// An attachment's row stays the same one as its file gets its place on the server, or a new version (its node, its hash then others)
const rows = new Map<string, number>()
let rowsMade = 0
const rowOf = (item: string, f: Attachment) => {
  const known = [f.node, f.hash].filter((x): x is string => !!x).map((x) => `${item} ${x}`), key = known.map((x) => rows.get(x)).find((x) => x !== undefined) ?? ++rowsMade
  for (const x of known) rows.set(x, key)
  return key
}

/** The days until then, as a person counts them by their clock: 0 is today (or past: at the server's next tidying) */
const daysTo = (seconds: number) => { const day = (d: Date) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5; return Math.max(0, day(new Date(seconds * 1000)) - day(new Date())) }
/** What's said of one's own file in the trash, with when it's deleted for good, if the server says */
function InTrash({ goes }: { goes?: number }) {
  if (!goes) return <span data-said className="text-muted-foreground text-xs break-keep">{t('fileTrashed')}</span>
  const days = daysTo(goes), date = new Date(goes * 1000).toLocaleDateString(currentLang(), { dateStyle: 'long' })
  return (
    <span data-said className="text-muted-foreground text-xs break-keep" title={t('fileGoesOn', { date })}>
      {t('fileInTrash')} · <span data-goes={days} className={cn('whitespace-nowrap', days <= 3 && 'text-amber-700 dark:text-amber-300')}>{days ? t(days === 1 ? 'fileGoesTomorrow' : 'fileGoesIn', { n: String(days) }) : t('fileGoesToday')}</span>
    </span>
  )
}

/** One attached, as its file is now: where it is in the person's files, in its tooltip; in the trash, that's said, with Restore (another member's, in a shared
 *  collection: that its owner put it there, and no more, as it isn't this account's) */
function AttachmentRow({ item, f }: { item: Item; f: Attachment }) {
  const drive = useDrive(), seen = useDriveSeen(), mine = !!f.node && drive.has(f.node), [path, setPath] = useState(''), [theirs, setTheirs] = useState(''), [asked, setAsked] = useState(0)
  const trashed = mine ? drive.get(f.node!)!.state === 'trash' : theirs === 'trash', pdf = /\.pdf$/i.test(f.name) || !/\.[^.\s]{1,7}$/.test(f.name)
  useEffect(() => {
    let off = false
    if (mine) void files.get(f.node!).then((n) => { if (!off) setPath((n.path ?? []).map((p, k) => (k ? p.name : t('myFiles'))).join(' / ')) }, () => {})
    else if (item.share && seen) void stateOf(f.hash).then((s) => { if (!off) setTheirs(s) }, () => {})
    return () => { off = true }
  }, [mine, f.node, f.hash, item.share, seen, asked])
  return (
    <div data-attachment data-trashed={trashed || undefined} onPointerEnter={mine || !item.share ? undefined : () => setAsked((n) => n + 1) /* (another's: this account isn't told as it changes, so it's asked as it's about to be opened) */} className="group flex items-center gap-2 py-0.5 text-sm">
      <button type="button" disabled={trashed} className="group/open enabled:hover:text-primary flex min-w-0 flex-1 items-center gap-2 text-left transition-colors" aria-label={f.name} title={path ? `${path} / ${f.name}` : f.name} onClick={() => void openFile(f)}>
        {/* (in the trash: these two dimmed, and not what's said under them, which is to be read) */}
        {pdf ? <FileText className="text-primary size-4 shrink-0 transition-opacity group-disabled/open:opacity-60" /> : <File className="text-primary size-4 shrink-0 transition-opacity group-disabled/open:opacity-60" />}
        <span className="flex min-w-0 flex-col">
          <span className="truncate transition-opacity group-disabled/open:opacity-60">{f.name}</span>
          {trashed ? mine ? <InTrash goes={drive.get(f.node!)!.goes} /> : <span data-said className="text-muted-foreground text-xs break-keep">{t('fileTrashedTheirs')}</span> : null}
        </span>
      </button>
      {trashed && mine && <Button variant="outline" size="xs" data-restore onClick={() => void bringBack(f)}><RotateCcw /> {t('restore')}</Button>}
      {pdf && !trashed && <Button variant="ghost" size="xs" data-pdfcat title={t('openInPdfcat')} className="text-muted-foreground hover:text-primary h-6 gap-1 px-1.5 text-xs" onClick={() => openInPdfcat(f, paperAt(item.csl))}><PdfcatMark className="size-3.5" /> pdfcat</Button>}
      <span className="text-muted-foreground text-xs whitespace-nowrap tabular-nums">{f.size < 1e6 ? `${Math.max(1, Math.round(f.size / 1e3))} KB` : `${(f.size / 1e6).toFixed(1)} MB`}</span>
      <Button variant="ghost" size="icon-xs" aria-label={t('detach', { name: f.name })} onClick={() => void detach(item, f, mine)}><X /></Button>
    </div>
  )
}

/** A field that's committed as it's typed (a moment after the last key), so the list shows it at once; and as it's left */
function Field({ id, name, label, value, commit, long, rows, className }: { id: string; name: string; label: string; value: string; commit: (v: string) => void; long?: boolean; rows?: number; className?: string }) {
  const [text, setText] = useState(value), typing = useRef(false), timer = useRef(0)
  // (changed elsewhere, or another reference: as it is now, unless it's being written here)
  useEffect(() => { if (!typing.current) setText(value) }, [value])
  useEffect(() => () => clearTimeout(timer.current), [])
  const done = (v: string) => { clearTimeout(timer.current); typing.current = false; if (v.trim() !== value) commit(v.trim()) }
  const props = {
    value: text, 'data-field': name, 'aria-label': label,
    onChange: (e: { currentTarget: { value: string } }) => { const v = e.currentTarget.value; setText(v); typing.current = true; clearTimeout(timer.current); timer.current = window.setTimeout(() => { if (v.trim() !== value) commit(v.trim()) }, 350) },
    onBlur: () => done(text),
    onKeyDown: (e: React.KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => { if (e.key === 'Enter' && !long) e.currentTarget.blur(); if (e.key === 'Escape') { setText(value); typing.current = false; clearTimeout(timer.current); e.currentTarget.blur() } },
    className: 'bg-card min-w-0 resize-y rounded-md border px-2.5 py-1.5 text-sm outline-none transition-[border-color,box-shadow]',
  }
  return (
    <label key={id} className={cn('flex flex-col gap-1', className)}>
      <span className="text-muted-foreground text-xs">{label}</span>
      {long ? <textarea rows={rows} {...props} className={cn(props.className, 'overflow-y-auto')} /> : <input {...props} />}
    </label>
  )
}

/** Tags: those of the library offered as it's typed, under the field (the arrow keys and Enter pick one) */
function TagInput({ item }: { item: Item }) {
  const library = useLibrary(), [text, setText] = useState(''), [at, setAt] = useState(0), [open, setOpen] = useState(false)
  const all = [...new Set([...library.items.values()].flatMap((i) => i.tags))].filter((x) => !item.tags.includes(x))
  const q = text.trim().toLowerCase(), offered = q ? all.filter((x) => x.toLowerCase().includes(q)).sort((a, b) => Number(!a.toLowerCase().startsWith(q)) - Number(!b.toLowerCase().startsWith(q)) || a.localeCompare(b)).slice(0, 6) : []
  const add = (tag: string) => { const v = tag.trim(); if (v) changeItems([item.id], (i) => ({ tags: i.tags.includes(v) ? i.tags : [...i.tags, v] })); setText(''); setAt(0) }
  const shown = open && offered.length > 0
  return (
    <div className="relative min-w-28 flex-1">
      <input
        value={text} role="combobox" aria-expanded={shown} aria-controls="bibcat-tag-list" aria-label={t('tagAdd')} placeholder={t('tagAdd')}
        onChange={(e) => { setText(e.currentTarget.value); setAt(0); setOpen(true) }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' && shown) { e.preventDefault(); setAt((n) => (n + 1) % offered.length) }
          else if (e.key === 'ArrowUp' && shown) { e.preventDefault(); setAt((n) => (n - 1 + offered.length) % offered.length) }
          else if (e.key === 'Enter') { e.preventDefault(); add(shown ? offered[at]! : text) }
          else if (e.key === 'Escape' && shown) { e.stopPropagation(); setOpen(false) }
        }}
        className="h-6 w-full bg-transparent px-1 text-xs outline-none"
      />
      <AnimatePresence>
        {shown && (
          <motion.ul
            id="bibcat-tag-list" role="listbox" initial={{ opacity: 0, y: -4, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4, scale: 0.97, transition: transitions.fast }} transition={transitions.base}
            className="bg-popover absolute top-full left-0 z-20 mt-1 min-w-44 origin-top-left rounded-md border p-1 shadow-md"
          >
            {offered.map((x, k) => (
              <li
                key={x} role="option" aria-selected={k === at} onPointerDown={(e) => e.preventDefault()} onClick={() => add(x)} onPointerEnter={() => setAt(k)}
                className={cn('flex cursor-default items-center gap-2 rounded-sm px-2 py-1.5 text-sm transition-colors duration-150', k === at && 'bg-accent')}
              >
                <span className="text-muted-foreground">#</span>{x}
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  )
}

/** The buttons under the title, in a row: the details are as wide as they take, at least (see DetailsWidth) */
function Buttons({ onCite, doi, link, trashed, onTrash, dirty, onSave }: { onCite: () => void; doi?: string; link?: string; trashed?: boolean; onTrash: () => void; dirty: boolean; onSave: () => void }) {
  return (
    <div data-buttons className="flex flex-wrap items-center gap-2">
      <Button size="sm" variant="outline" title={`${t('cite')} (C)`} onClick={onCite}><Quote /> {t('cite')}</Button>
      {doi && <Button size="sm" variant="ghost" asChild><a href={`https://doi.org/${doi}`} target="_blank" rel="noopener noreferrer"><ExternalLink /> DOI</a></Button>}
      {!doi && link && <Button size="sm" variant="ghost" asChild><a href={link} target="_blank" rel="noopener noreferrer"><ExternalLink /> {t('link')}</a></Button>}
      <span className="flex-1" />
      {!trashed && <Button size="sm" variant="ghost" className="text-muted-foreground" title={`${t('toTrash')} (D)`} onClick={onTrash}><Trash2 /> {t('toTrash')}</Button>}
      <Button size="sm" disabled={!dirty} title={`${t('save')} (Ctrl+Enter)`} onClick={onSave}><Check /> {t('save')}</Button>
    </div>
  )
}
/** How wide the details are to be at least, and to begin with: all four buttons in a row (measured as they'd be, unseen) */
export function DetailsWidth({ onWidth }: { onWidth: (px: number) => void }) {
  const row = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = row.current!
    // (each button, the gaps between all that's in the row (the spacer too), the panel's padding, its edge, and a little to spare)
    const measure = () => { const kids = [...el.firstElementChild!.children] as HTMLElement[]; onWidth(Math.ceil(kids.reduce((sum, c) => sum + c.getBoundingClientRect().width, 0) + 8 * (kids.length - 1) + 32 + 2 + 4)) }
    measure()
    const seen = new ResizeObserver(measure)
    seen.observe(el.firstElementChild!)
    return () => seen.disconnect()
  })
  return <div ref={row} aria-hidden inert className="pointer-events-none invisible fixed top-0 -left-[9999px] w-max"><Buttons onCite={() => {}} doi="x" onTrash={() => {}} dirty onSave={() => {}} /></div>
}

/** Looks for the paper's PDF where it's free to read, and attaches it (find-pdf.ts) */
function FindPdf({ item }: { item: Item }) {
  const [finding, setFinding] = useState(false)
  return (
    <Button size="sm" variant="ghost" data-find-pdf disabled={finding} aria-busy={finding || undefined} title={t('findPdfText')} className="text-muted-foreground" onClick={() => { setFinding(true); void findPdf(item).finally(() => setFinding(false)) }}>
      {finding ? <Spinner /> : <Search />} {t('findPdf')}
    </Button>
  )
}

/** One reference, all of it, to be changed: committed as it's written. Saved (Ctrl+Enter), it's closed (`onClose`); that's offered once
 * something's changed. */
export function Details({ item, onCite, onRelated, onClose }: { item: Item; onCite: () => void; /** its related works, in a window of their own (Related.tsx) */ onRelated: () => void; onClose: () => void }) {
  const conn = useConn(), stored = useStorage(), online = !!conn.hub.server && !!conn.hub.user && !!stored
  const library = useLibrary(), picker = useRef<HTMLInputElement>(null), box = useRef<HTMLDivElement>(null)
  // (as it was when it was opened: changed since, or being written now, there's something to save)
  const [opened, setOpened] = useState({ id: item.id, modified: item.modified }), [typing, setTyping] = useState(false)
  if (opened.id !== item.id) { setOpened({ id: item.id, modified: item.modified }); setTyping(false) }
  const dirty = typing || item.modified !== opened.modified
  const set = (csl: Partial<Csl>) => changeItems([item.id], (i) => ({ csl: Object.fromEntries(Object.entries({ ...i.csl, ...csl }).filter(([, v]) => v !== undefined && v !== '')) as Csl }))
  const field = (key: string, label: string, value: string, commit: (v: string) => void, opts: { long?: boolean; rows?: number; className?: string } = {}) =>
    <Field key={`${item.id} ${key}`} id={item.id} name={key} label={label} value={value} commit={commit} {...opts} />
  const text = (k: string) => (item.csl[k] === undefined ? '' : String(item.csl[k]))
  const collections = [...library.collections.values()].sort((a, b) => a.name.localeCompare(b.name))
  const section = (title: string, children: ReactNode, aside?: ReactNode) => (
    <section className="flex flex-col gap-2 border-t pt-3">
      <h3 className="text-muted-foreground flex items-center justify-between text-xs font-medium">{title}{aside}</h3>
      {children}
    </section>
  )
  // (saved: what's being written committed first, then closed)
  const save = () => { if (!dirty) return; (document.activeElement as HTMLElement | null)?.blur?.(); onClose() }

  return (
    // (another picked: the one fades out as the other fades in, in the same place)
    <div className="grid">
    <AnimatePresence initial={false}>
      <Leaving
        key={item.id} ref={box} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, pointerEvents: 'none' }} transition={transitions.base} className="col-start-1 row-start-1 flex min-w-0 flex-col gap-4 p-4"
        onInput={() => setTyping(true)} onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); save() } }}
      >
        <AnimatePresence initial={false}>
          {item.trashed && (
            <motion.div key="trashed" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="overflow-hidden">
              <div className="bg-secondary flex items-center justify-between gap-2 rounded-md px-3 py-2 text-sm">
                {t('inTrash')} <Button size="sm" variant="outline" onClick={() => restore([item.id])}><RotateCcw /> {t('restore')}</Button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
        <AnimatePresence initial={false}>
          {isStamped(item) && (
            <motion.div key="stamped" data-stamped initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="-mb-4 overflow-hidden">
              <div className="bg-secondary mb-4 flex items-center justify-between gap-3 rounded-md px-3 py-2 text-sm"><span className="break-keep">{t('stampSaid')}</span><PutRight items={[item]} /></div>
            </motion.div>
          )}
        </AnimatePresence>
        {field('title', t('colTitle'), text('title'), (v) => set({ title: v }), { className: '[&_input]:text-base [&_input]:font-semibold' })}
        <Buttons onCite={onCite} doi={item.csl.DOI} link={webLink(item.csl.URL)} trashed={!!item.trashed} onTrash={() => { trash([item.id]); onClose() }} dirty={dirty} onSave={save} />
        <button type="button" data-open-related title={t('relatedSends')} onClick={onRelated} className="bg-card hover:border-primary/45 hover:bg-selected/40 group/related flex items-center gap-2.5 rounded-md border px-3 py-2 text-left transition-colors duration-200">
          <Waypoints className="text-primary size-4 shrink-0" />
          <span className="flex min-w-0 flex-1 flex-col"><span className="text-sm font-medium">{t('related')}</span><span className="text-muted-foreground truncate text-xs">{t('relatedAbout')}</span></span>
          <ChevronRight className="text-muted-foreground size-4 shrink-0 transition-transform duration-200 group-hover/related:translate-x-0.5" />
        </button>
        <AskAbout item={item} />
        <label className="flex flex-col gap-1">
          <span className="text-muted-foreground text-xs">{t('type')}</span>
          <Select
            label={t('type')} value={item.csl.type} onChange={(type) => set({ type })} className="h-9 w-full justify-between px-2.5 text-sm font-normal"
            options={[...(TYPES.includes(item.csl.type as (typeof TYPES)[number]) ? [] : [{ value: item.csl.type, label: item.csl.type }]), ...TYPES.map((type) => ({ value: type as string, label: t(`type_${type}` as TextKey) }))]}
          />
        </label>
        {field('author', t('authorsField'), namesText(item.csl.author), (v) => set({ author: names(v) }), { long: true, rows: Math.min(8, Math.max(2, (item.csl.author?.length ?? 0) + 1)) })}
        <div className="grid grid-cols-2 gap-3">
          {field('issued', t('date'), dateOf(item.csl), (v) => set({ issued: issued(v) }))}
          {field('page', t('pages'), text('page'), (v) => set({ page: v }))}
        </div>
        {field('container-title', t('colSource'), text('container-title'), (v) => set({ 'container-title': v }))}
        <div className="grid grid-cols-2 gap-3">
          {field('volume', t('volume'), text('volume'), (v) => set({ volume: v }))}
          {field('issue', t('issue'), text('issue'), (v) => set({ issue: v }))}
        </div>
        {field('publisher', t('publisher'), text('publisher'), (v) => set({ publisher: v }))}
        {field('DOI', 'DOI', text('DOI'), (v) => set({ DOI: v.replace(/^https?:\/\/(dx\.)?doi\.org\//i, '') }))}
        {field('URL', 'URL', text('URL'), (v) => set({ URL: v }))}
        {field('abstract', t('abstract'), text('abstract'), (v) => set({ abstract: v }), { long: true, rows: 5 })}

        {section(t('attachments'), (
          <>
            <AnimatePresence initial={false}>
              {item.files.map((f) => (
                <motion.div key={rowOf(item.id, f)} layout initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="overflow-hidden">
                  <AttachmentRow item={item} f={f} />
                </motion.div>
              ))}
            </AnimatePresence>
            <input ref={picker} type="file" multiple hidden onChange={(e) => { const files = [...(e.currentTarget.files ?? [])]; e.currentTarget.value = ''; if (files.length) void attach(item.id, files) }} />
            <div className="flex flex-wrap">
              <Button size="sm" variant="ghost" className="text-muted-foreground" onClick={() => picker.current?.click()}><Paperclip /> {t('attach')}</Button>
              {online && <Button size="sm" variant="ghost" data-from-drive className="text-muted-foreground" onClick={() => void attachFromDrive(item.id)}><HardDrive /> {t('attachFromDrive')}</Button>}
              {!item.files.some((f) => /\.pdf$/i.test(f.name)) && <FindPdf key={item.id} item={item} />}
            </div>
          </>
        ))}

        {section(t('tags'), (
          <div className="flex flex-wrap items-center gap-1.5">
            <AnimatePresence initial={false}>
              {item.tags.map((tg) => (
                <motion.span key={tg} layout initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.8, transition: transitions.fast }} transition={transitions.base} className="bg-secondary flex h-6 items-center gap-1 rounded-full pr-1 pl-2.5 text-xs">
                  {tg}<button type="button" aria-label={t('untag', { tag: tg })} className="hover:bg-foreground/10 grid size-4 place-items-center rounded-full" onClick={() => changeItems([item.id], (i) => ({ tags: i.tags.filter((x) => x !== tg) }))}><X className="size-3" /></button>
                </motion.span>
              ))}
            </AnimatePresence>
            <TagInput item={item} />
          </div>
        ))}

        {section(t('collections'), collections.length ? (
          <div className="flex flex-wrap gap-1.5">
            {collections.map((c) => {
              const on = item.collections.includes(c.id)
              return (
                <button
                  key={c.id} type="button" aria-pressed={on} onClick={() => changeItems([item.id], (i) => ({ collections: on ? i.collections.filter((x) => x !== c.id) : [...i.collections, c.id] }))}
                  className={cn('h-6 rounded-full border px-2.5 text-xs transition-colors duration-200', on ? 'border-primary/50 bg-selected text-primary' : 'text-muted-foreground hover:bg-accent/60')}
                >{c.name}</button>
              )
            })}
          </div>
        ) : <p className="text-muted-foreground flex items-center gap-1.5 text-xs"><FolderPlus className="size-3.5" /> {t('collectionsNone')}</p>)}

        {section(t('note'), field('note', t('note'), item.note, (v) => changeItems([item.id], () => ({ note: v })), { long: true, rows: 5, className: '[&>span]:sr-only' }))}
        <p className="text-muted-foreground text-xs">{t('addedOn', { date: new Date(item.added).toLocaleDateString() })}</p>
      </Leaving>
    </AnimatePresence>
    </div>
  )
}

/** The details of one, while they're its: on their way out (another's fading in over them), not the details any more, and not to be used */
function Leaving(props: React.ComponentProps<typeof motion.div>) {
  const here = useIsPresent()
  return <motion.div {...props} data-details={here ? '' : undefined} inert={!here} />
}
