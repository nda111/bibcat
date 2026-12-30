import { Button } from '@corecat/ui/components/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { Spinner } from '@corecat/ui/components/spinner'
import { Copy, Download, FileUp, Folder, FolderOpen, FolderPlus, PenLine, Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Checkbox } from '@corecat/ui/components/checkbox'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { cn } from 'cn'
import { toast } from 'sonner'
import { cite, citeInText, FORMATS, parse, STYLES, write, type Format, type Incoming, type LibraryFile, type Style } from './formats'
import { authorsOf, yearOf } from './library'
import { saveToDrive } from './drive'
import { t } from './i18n'
import { useKept } from './kept'
import { addCollection, addItems, byRank, libraryStore, newId, useLibrary, type Collection, type Csl, type Item } from './library'
import { addAsked } from './same'
import { FadeText } from './FadeText'
import { roleOf } from './shares'
import { identify, lookUp } from './lookup'
import { Appear, MineSection, OnlineSection } from './online'
import { AnimatePresence } from 'motion/react'

/** Several of them, from what's typed or pasted: identifiers (one a line), or BibTeX, RIS or CSL-JSON as text */
export async function fromText(text: string, signal?: AbortSignal): Promise<{ found: Csl[]; missed: string[] }> {
  const parsed = /^\s*[@[{]|^TY {2}- |^%0 /m.test(text) ? parse(text) : []
  if (parsed.length) return { found: parsed, missed: [] }
  const found: Csl[] = [], missed: string[] = []
  for (const line of text.split(/\n|(?<=\S)\s+(?=10\.\d{4,9}\/|arxiv:|https?:)/i).map((l) => l.trim()).filter(Boolean)) {
    const id = identify(line), csl = id && (await lookUp(id, signal).catch(() => null))
    if (csl) found.push(csl)
    else missed.push(line)
  }
  return { found, missed }
}

/** Words to look for (one line, neither an identifier nor a reference written out), rather than what identifies them */
export const isWords = (text: string) => { const s = text.trim(); return s.length > 1 && !s.includes('\n') && !/^\s*[@[{]|^TY {2}- |^%0 /m.test(s) && !identify(s) }

/** Adding references: by their DOIs or arXiv numbers, pasted as BibTeX or RIS, from a file, or written by hand; or by a title or some
 * words, looked for online (and in the library, so one there already is seen) */
export function AddDialog({ open, onClose, onAdded, onShow, onImport, onByHand, also }: { open: boolean; onClose: () => void; onAdded: (items: Item[]) => void; /** one of one's own, shown */ onShow: (id: string) => void; onImport: () => void; /** one made to be written by hand (dropped if it's left empty) */ onByHand: (id: string) => void; also: Partial<Item> }) {
  const [text, setText] = useState(''), [busy, setBusy] = useState(false), [sought, setSought] = useState<string | null>(null)
  useEffect(() => { if (open) { setText(''); setSought(null) } }, [open])
  const words = isWords(text), looking = words && sought === text.trim()
  const look = () => setSought(text.trim())
  async function add() {
    setBusy(true)
    try {
      const { found, missed } = await fromText(text)
      // (one there already: asked about first, as wherever references are added; not gone on with, nothing added)
      const got = found.length ? await addAsked(found.map((csl) => ({ csl, tags: also.tags, collections: also.collections }))) : null
      if (found.length && !got) return
      if (got) { onAdded(got.added); if (got.updated) toast.success(t('sameUpdated', { n: String(got.updated) })) }
      if (missed.length) toast.error(t('notFound', { what: missed.slice(0, 3).join(', ') + (missed.length > 3 ? '…' : '') }), { duration: 10_000 })
      if (found.length && !missed.length) onClose()
      else setText(missed.join('\n'))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog open={open} onOpenChange={(now) => { if (!now && !busy) onClose() }}>
      <DialogContent data-add className="sm:max-w-lg">
        <DialogHeader><DialogTitle>{t('addTitle')}</DialogTitle><DialogDescription className="break-keep">{t('addText')}</DialogDescription></DialogHeader>
        <textarea
          autoFocus value={text} onChange={(e) => setText(e.currentTarget.value)} rows={5} aria-label={t('addTitle')} placeholder={`10.1109/CVPR.2016.90\narXiv:2304.07193\n@article{…}\n${t('addPlaceholderWords')}`}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && words && !e.shiftKey) { e.preventDefault(); look() } // (words: looked for, not a line more)
            else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && text.trim()) void add()
          }}
          className="bg-card resize-y rounded-md border px-3 py-2 font-mono text-sm outline-none"
        />
        <AnimatePresence initial={false}>
          {sought && words && (
            <Appear key="found" className="-mt-1">
              <ScrollArea data-add-found className={cn('bg-card max-h-[min(50dvh,26rem)] rounded-md border transition-opacity duration-300', !looking && 'opacity-50')}>
                <div className="flex flex-col gap-1 p-1 pb-2">
                  <MineSection text={sought} onShow={(id) => { onClose(); onShow(id) }} />
                  <OnlineSection text={sought} also={also} onShow={(id) => { onClose(); onShow(id) }} onAdded={onAdded} />
                </div>
              </ScrollArea>
            </Appear>
          )}
        </AnimatePresence>
        <DialogFooter className="gap-2 sm:justify-between">
          <div className="flex gap-1">
            <Button variant="ghost" onClick={() => { onClose(); onImport() }}><FileUp /> {t('importFile')}</Button>
            <Button variant="ghost" onClick={() => { const made = addItems([{ type: 'article-journal' }], also); onByHand(made[0]!.id); onAdded(made); onClose() }}><PenLine /> {t('byHand')}</Button>
          </div>
          {words
            ? <Button disabled={looking} onClick={look}><Search /> {t('searchWords')}</Button>
            : <Button disabled={!text.trim() || busy} onClick={() => void add()}>{busy && <Spinner />}{t('add')}</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** The ways to cite: the styles, and BibTeX, for LaTeX */
type CiteAs = Style | 'bibtex'
const CITES: readonly { value: CiteAs; label: string }[] = [...STYLES, { value: 'bibtex', label: 'BibTeX' }]
/** Copied as a bibliography, in the style last chosen (Ctrl+C), with its formatting where that's kept */
export async function copyCitation(items: Item[]) {
  let style: CiteAs = 'apa'
  try { style = (localStorage.getItem('bibcat:style') as CiteAs | null) ?? 'apa' } catch { /* the first */ }
  try {
    if (style === 'bibtex') { await navigator.clipboard.writeText(write(items, 'bibtex')); return void toast.success(t('copiedAs', { style: 'BibTeX' })) }
    const made = cite(items, style)
    await navigator.clipboard.write([new ClipboardItem({ 'text/plain': new Blob([made.text], { type: 'text/plain' }), 'text/html': new Blob([made.html], { type: 'text/html' }) })])
    toast.success(t('copiedAs', { style: STYLES.find((s) => s.value === style)?.label ?? style }))
  } catch {
    toast.error(t('copyFailed'))
  }
}

/** As a bibliography in a style, or as cited in the text: copied */
/** What a dialog shows: as it's given, and, once it's closing (given none), the last it was given, so it fades out as it was, not empty */
export function useHeld<T>(now: T | null): T | null {
  const last = useRef(now)
  if (now) last.current = now
  return now ?? last.current
}

export function CiteDialog({ items: given, onClose }: { items: Item[] | null; onClose: () => void }) {
  const items = useHeld(given)
  const [style, setStyle] = useKept<CiteAs>('style', 'apa')
  const made = useMemo(() => {
    if (!items?.length) return null
    try {
      // (as Export writes it; in the text, LaTeX's \cite of its keys)
      if (style === 'bibtex') { const text = write(items, 'bibtex').trim(); return { text, html: null, inText: `\\cite{${[...text.matchAll(/^@\w+\{([^,\s]+),/gm)].map((m) => m[1]).join(',')}}` } }
      return { ...cite(items, style), inText: citeInText(items, style) }
    } catch (e) { console.error(e); return null }
  }, [items, style])
  async function copy(what: 'list' | 'inText') {
    if (!made) return
    try {
      if (what === 'list' && made.html !== null) await navigator.clipboard.write([new ClipboardItem({ 'text/plain': new Blob([made.text], { type: 'text/plain' }), 'text/html': new Blob([made.html], { type: 'text/html' }) })])
      else if (what === 'list') await navigator.clipboard.writeText(made.text)
      else await navigator.clipboard.writeText(made.inText)
      toast.success(t('copied'))
    } catch {
      toast.error(t('copyFailed'))
    }
  }
  return (
    <Dialog open={!!given} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent data-cite className="sm:max-w-2xl">
        <DialogHeader><DialogTitle>{t('citeTitle', { n: String(items?.length ?? 0) })}</DialogTitle><DialogDescription className="sr-only">{t('citeTitle', { n: String(items?.length ?? 0) })}</DialogDescription></DialogHeader>
        <Pills label={t('style')} value={style} onChange={setStyle} options={CITES} />
        {made && made.html === null
          ? <pre data-bibliography className="bg-card max-h-[50vh] overflow-auto rounded-md border px-4 py-3 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap select-text">{made.text}</pre>
          : <div data-bibliography className="bg-card max-h-[50vh] overflow-auto rounded-md border px-4 py-3 text-sm leading-relaxed select-text" dangerouslySetInnerHTML={{ __html: made?.html ?? '' }} />}
        <p className="text-muted-foreground text-sm">{t('inText')}: <span data-in-text className={cn('text-foreground break-words select-text', style === 'bibtex' && 'font-mono text-xs')}>{made?.inText}</span></p>
        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={() => void copy('inText')}><Copy /> {t('copyInText')}</Button>
          <Button onClick={() => void copy('list')}><Copy /> {t('copyList')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Downloads them, in a format another program reads */
/** (`drive`: into the person's files on the server instead, where they say) */
export function ExportDialog({ items: given, name, drive: toDrive = false, onClose }: { items: Item[] | null; name: string; drive?: boolean; onClose: () => void }) {
  const items = useHeld(given), drive = useHeld(given ? { to: toDrive } : null)?.to ?? false
  const [kept, setAs] = useKept<Format>('export', 'bibtex')
  const as = FORMATS.some((f) => f.value === kept) ? kept : 'bibtex'
  function save() {
    if (!given || !items) return
    const f = FORMATS.find((x) => x.value === as)!, text = write(items, as, libraryStore.get().collections), called = `${(items.length === 1 ? String(items[0]!.csl.title ?? '') || name : name).replace(/[\\/:*?"<>|]/g, '_').slice(0, 150) || 'bibcat'}.${f.ext}` // (one alone: by its title, not where it was picked)
    if (drive) { onClose(); return void saveToDrive(text, called, f.type) }
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([text], { type: f.type }))
    a.download = called
    document.body.append(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 60_000)
    onClose()
  }
  return (
    <Dialog open={!!given} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent data-export className="sm:max-w-md">
        <DialogHeader><DialogTitle>{t(drive ? 'exportDriveTitle' : 'exportTitle', { n: String(items?.length ?? 0) })}</DialogTitle><DialogDescription className="break-keep">{t('exportText')}</DialogDescription></DialogHeader>
        <Pills label={t('format')} value={as} onChange={setAs} options={FORMATS} />
        <DialogFooter><Button data-save onClick={save}>{drive ? <FolderOpen /> : <Download />} {t(drive ? 'exportPick' : 'download')}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** One of a few, each with its name */
function Pills<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: readonly { value: T; label: string }[]; onChange: (to: T) => void }) {
  return (
    <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)} className="aria-checked:border-primary/50 aria-checked:bg-selected aria-checked:text-primary hover:bg-accent/60 h-8 rounded-full border px-3 text-sm transition-colors">{o.label}</button>
      ))}
    </div>
  )
}

// ---- importing a file with several references: which, chosen first
export type Importing = { name: string; items: Incoming[]; collections: LibraryFile['collections'] }

/** Its collections made here (one there already, of the same name in the same place, taken as it is), and the references chosen in them,
 * and in `also` (where they're being added) */
export function importChosen(what: Importing, chosen: Set<number>, also: Partial<Item>) {
  // (the file's collections: one of the same name in the same place is that one; the others made, in the same step as the references)
  const made = new Map<string, string>(), news: Collection[] = []
  const idOf = (fileId: string): string => {
    const known = made.get(fileId)
    if (known) return known
    const c = what.collections.find((x) => x.id === fileId)!, parent = c.parent && what.collections.some((x) => x.id === c.parent) ? idOf(c.parent) : (also.collections?.[0] ?? null)
    const same = [...libraryStore.get().collections.values(), ...news].find((x) => x.name === c.name && x.parent === parent)
    const id = same?.id ?? newId()
    if (!same) news.push({ id, name: c.name, parent, added: Date.now() })
    made.set(fileId, id)
    return id
  }
  const list = what.items.flatMap((i, k) => chosen.has(k) ? [{
    csl: i.csl, note: i.note, files: also.files,
    collections: [...new Set([...(also.collections ?? []).filter(() => !i.collections.length), ...i.collections.map(idOf)])],
    tags: [...new Set([...(also.tags ?? []), ...i.tags])],
  }] : [])
  return addAsked(list, news)
}

/** Which of a file's references to import: each checked (all to begin with; Shift: those between too), or a collection's all at once */
export function ImportDialog({ what, onClose, onImport }: { what: Importing | null; onClose: () => void; onImport: (chosen: Set<number>) => void }) {
  const [chosen, setChosen] = useState<Set<number>>(new Set()), last = useRef(-1)
  useEffect(() => { if (what) { setChosen(new Set(what.items.map((_, k) => k))); last.current = -1 } }, [what])
  if (!what) return <Dialog open={false} />
  // (grouped by the first collection each is in, as the file has them one in another; those in none last)
  const pathOf = (id: string): string => { const c = what.collections.find((x) => x.id === id); return c ? (c.parent ? `${pathOf(c.parent)} / ${c.name}` : c.name) : '' }
  const groups = new Map<string, number[]>()
  what.items.forEach((i, k) => { const g = i.collections[0] ? pathOf(i.collections[0]) : ''; groups.set(g, [...(groups.get(g) ?? []), k]) })
  const order = [...groups.keys()].sort((a, b) => (a === '') !== (b === '') ? (a === '' ? 1 : -1) : a.localeCompare(b)), flat = order.flatMap((g) => groups.get(g)!)
  const toggle = (ks: number[], on: boolean) => setChosen((now) => { const n = new Set(now); for (const k of ks) { if (on) n.add(k); else n.delete(k) } return n })
  const click = (k: number, shift: boolean) => {
    const on = !chosen.has(k)
    if (shift && last.current >= 0) { const [a, b] = [flat.indexOf(last.current), flat.indexOf(k)].sort((x, y) => x - y); toggle(flat.slice(a!, b! + 1), on) }
    else toggle([k], on)
    last.current = k
  }
  const state = (ks: number[]) => { const n = ks.filter((k) => chosen.has(k)).length; return n === ks.length ? true : n ? 'indeterminate' as const : false }
  return (
    <Dialog open onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent data-import className="sm:max-w-xl">
        <DialogHeader><DialogTitle>{t('importTitle', { name: what.name })}</DialogTitle><DialogDescription className="break-keep">{t(what.collections.length ? 'importTextCollections' : 'importText', { n: String(what.items.length), c: String(what.collections.length) })}</DialogDescription></DialogHeader>
        <label className="flex items-center gap-2.5 border-b pb-2 text-sm font-medium"><Checkbox checked={state(flat)} onCheckedChange={(on) => toggle(flat, on === true)} /> {t('importAll', { n: String(chosen.size), of: String(flat.length) })}</label>
        <ScrollArea className="max-h-[50vh]">
          <div className="flex flex-col gap-3 pr-2">
            {order.map((g) => (
              <section key={g} data-import-group={g || 'none'} className="flex flex-col gap-0.5">
                {(what.collections.length > 0) && (
                  <label className="text-muted-foreground flex items-center gap-2.5 py-1 text-xs font-medium"><Checkbox checked={state(groups.get(g)!)} onCheckedChange={(on) => toggle(groups.get(g)!, on === true)} aria-label={g || t('unfiled')} /><Folder className="size-3.5" /> {g || t('unfiled')}</label>
                )}
                {groups.get(g)!.map((k) => {
                  const i = what.items[k]!
                  return (
                    <label key={k} data-import-item className={cn('hover:bg-accent/60 flex cursor-pointer items-start gap-2.5 rounded-md px-1.5 py-1 text-sm transition-colors', what.collections.length > 0 && 'ml-5')} onClick={(e) => { e.preventDefault(); click(k, e.shiftKey) }}>
                      <Checkbox className="mt-0.5" checked={chosen.has(k)} tabIndex={-1} />
                      <span className="min-w-0 flex-1"><span className="block truncate">{i.csl.title || t('untitled')}</span><span className="text-muted-foreground block truncate text-xs">{[authorsOf(i.csl), yearOf(i.csl), i.csl['container-title']].filter(Boolean).join(' · ')}</span></span>
                    </label>
                  )
                })}
              </section>
            ))}
          </div>
        </ScrollArea>
        <DialogFooter><Button variant="outline" onClick={onClose}>{t('cancel')}</Button><Button disabled={!chosen.size} onClick={() => onImport(chosen)}><FileUp /> {t('importN', { n: String(chosen.size) })}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Asked first: what's about to be done, which can't be undone */
/** Put in a collection, chosen here: what dragging does with a mouse. A phone's, where a finger carries nothing. Those one may only read aren't offered */
export function IntoDialog({ ids: given, onInto, onNew, onClose }: { ids: string[] | null; onInto: (collection: string, ids: string[]) => void; onNew: (ids: string[]) => void; onClose: () => void }) {
  const library = useLibrary(), ids = useHeld(given)
  const rows = (parent: string | null, depth: number): { c: Collection; depth: number }[] => [...library.collections.values()]
    .filter((c) => (c.parent && library.collections.has(c.parent) ? c.parent : null) === parent).sort(byRank).flatMap((c) => [{ c, depth }, ...rows(c.id, depth + 1)])
  const all = rows(null, 0).filter(({ c }) => roleOf(c.share) !== 'viewer')
  return (
    <Dialog open={!!given} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent data-into className="sm:max-w-md">
        <DialogHeader><DialogTitle>{t('intoTitle', { n: String(ids?.length ?? 0) })}</DialogTitle><DialogDescription className="break-keep">{t('intoText')}</DialogDescription></DialogHeader>
        {all.length > 0 && (
          <ScrollArea className="-mx-2 max-h-[50dvh]">
            <div className="flex flex-col">
              {all.map(({ c, depth }) => (
                <button key={c.id} type="button" data-into-collection={c.id} onClick={() => { if (given) onInto(c.id, given); onClose() }} style={{ paddingLeft: 10 + Math.min(depth, 6) * 14 }} className="hover:bg-accent/60 active:bg-accent flex h-10 w-full min-w-0 items-center gap-2.5 rounded-md pr-2.5 text-left text-sm transition-colors">
                  <Folder className="text-primary size-4 shrink-0" /><FadeText className="flex-1">{c.name}</FadeText>
                </button>
              ))}
            </div>
          </ScrollArea>
        )}
        <DialogFooter><Button variant="outline" data-into-new onClick={() => { onClose(); if (given) onNew(given) }}><FolderPlus /> {t('collectionNew')}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export function Confirm({ open, title, text, action, onYes, onClose }: { open: boolean; title: string; text: string; action: string; onYes: () => void; onClose: () => void }) {
  return (
    <Dialog open={open} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent data-confirm className="sm:max-w-md" showCloseButton={false} onOpenAutoFocus={(e) => { e.preventDefault(); (e.currentTarget as HTMLElement).querySelector<HTMLElement>('[data-yes]')?.focus() }}>
        <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription className="break-keep whitespace-pre-line">{text}</DialogDescription></DialogHeader>
        <DialogFooter><Button variant="outline" onClick={onClose}>{t('cancel')}</Button><Button data-yes variant="destructive" onClick={() => { onYes(); onClose() }}>{action}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
