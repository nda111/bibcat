// The tools at the foot of the side: searching by field (words or a regular expression, years, kinds, tags, what's attached), its
// results shown or exported; and tidying up, references that are there twice found and made one.
import { Button } from '@corecat/ui/components/button'
import { Checkbox } from '@corecat/ui/components/checkbox'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { Select } from '@corecat/ui/components/select'
import { transitions } from '@corecat/ui/motion'
import { cn } from 'cn'
import { CalendarRange, ChevronRight, Download, Folder, Hash, ListFilter, Merge, Paperclip, Plus, Shapes, X } from 'lucide-react'
import { ButtonMenu } from '@corecat/ui/components/button-menu'
import { AnimatePresence, motion } from 'motion/react'
import { useMemo, useRef, useState } from 'react'
import { TYPES } from './Details'
import { t, type TextKey } from './i18n'
import { isStamped, PutRight } from './stamped'
import { roleOf } from './shares'
import { authorsOf, byRank, changeItems, nameOf, rankOf, trash, useLibrary, yearOf, type Item } from './library'

// ---- searching by field
type Field = 'any' | 'title' | 'authors' | 'source' | 'abstract' | 'note' | 'doi'
/** One more condition, besides the words: all must hold */
export type Cond = { id: string } & ({ kind: 'year'; from: string; to: string } | { kind: 'type'; type: string } | { kind: 'tag'; tag: string } | { kind: 'collection'; collection: string } | { kind: 'files'; files: 'with' | 'without' })
export type Query = { text: string; field: Field; regex: boolean; more: Cond[] }
export const NO_QUERY: Query = { text: '', field: 'any', regex: false, more: [] }
const CONDS = ['year', 'type', 'tag', 'collection', 'files'] as const
const valueOf = (i: Item, f: Field) => ({
  any: () => [i.csl.title, ...(i.csl.author ?? []).map(nameOf), i.csl['container-title'], i.csl.publisher, i.csl.abstract, i.note, i.csl.DOI, i.tags.join(' ')].filter(Boolean).join('\n'),
  title: () => i.csl.title ?? '', authors: () => (i.csl.author ?? []).map(nameOf).join('\n'), source: () => [i.csl['container-title'], i.csl.publisher].filter(Boolean).join('\n'),
  abstract: () => i.csl.abstract ?? '', note: () => i.note, doi: () => i.csl.DOI ?? '',
})[f]()
/** The test it makes; null: the expression isn't one */
export function matcher(q: Query, collections?: ReadonlyMap<string, { parent: string | null }>): ((i: Item) => boolean) | null {
  let words: (s: string) => boolean = () => true
  if (q.text.trim()) {
    if (q.regex) {
      try { const re = new RegExp(q.text, 'i'); words = (s) => re.test(s) } catch { return null }
    } else { const ws = q.text.toLowerCase().split(/\s+/).filter(Boolean); words = (s) => { const l = s.toLowerCase(); return ws.every((w) => l.includes(w)) } }
  }
  // (a collection's: those in it, or in one in it)
  const within = (id: string, wanted: string) => { for (let at: string | null = id; at; at = collections?.get(at)?.parent ?? null) if (at === wanted) return true; return false }
  const holds = (i: Item, c: Cond) => {
    if (c.kind === 'year') { const y = Number(yearOf(i.csl)); return !(c.from || c.to) || (y >= (Number(c.from) || -Infinity) && y <= (Number(c.to) || Infinity)) }
    if (c.kind === 'type') return !c.type || i.csl.type === c.type
    if (c.kind === 'tag') return !c.tag || i.tags.includes(c.tag)
    if (c.kind === 'collection') return !c.collection || i.collections.some((x) => within(x, c.collection))
    return c.files === 'with' ? i.files.length > 0 : !i.files.length
  }
  return (i) => !i.trashed && words(valueOf(i, q.field)) && q.more.every((c) => holds(i, c))
}

/** Searching by field: the words, and as many conditions besides as are added (+); what matches is counted as it's set, and shown in
 * the list (`onShow`) or exported. It stays where it opened at its top, and grows down, no further than the window. */
export function SearchDialog({ open, query, onClose, onShow, onExport }: { open: boolean; query: Query; onClose: () => void; onShow: (q: Query) => void; onExport: (items: Item[]) => void }) {
  const library = useLibrary(), [q, setQ] = useState(query)
  const test = matcher(q, library.collections), found = useMemo(() => (test ? [...library.items.values()].filter(test).sort((a, b) => rankOf(a) - rankOf(b)) : []), [library, q])
  const tags = [...new Set([...library.items.values()].flatMap((i) => i.tags))].sort()
  const set = (part: Partial<Query>) => setQ((now) => ({ ...now, ...part }))
  const setCond = (id: string, part: Partial<Cond>) => setQ((now) => ({ ...now, more: now.more.map((c) => (c.id === id ? ({ ...c, ...part } as Cond) : c)) }))
  const add = (kind: Cond['kind']) => setQ((now) => ({ ...now, more: [...now.more, { id: crypto.randomUUID(), ...(kind === 'year' ? { kind, from: '', to: '' } : kind === 'type' ? { kind, type: '' } : kind === 'tag' ? { kind, tag: '' } : kind === 'collection' ? { kind, collection: '' } : { kind, files: 'with' as const }) }] }))
  const paths = useMemo(() => {
    const out: { value: string; label: string }[] = [], walk = (parent: string | null, before: string) => { for (const c of [...library.collections.values()].filter((x) => x.parent === parent).sort(byRank)) { out.push({ value: c.id, label: before + c.name }); walk(c.id, `${before}${c.name} › `) } }
    walk(null, '')
    return out
  }, [library])
  const label = (text: string, field: React.ReactNode, className?: string) => <label className={cn('flex min-w-0 flex-col gap-1', className)}><span className="text-muted-foreground text-xs">{text}</span>{field}</label>
  const input = 'bg-card h-9 min-w-0 rounded-md border px-2.5 text-sm outline-none'
  const pick = 'h-9 w-full justify-between px-2.5 text-sm font-normal'
  const cond = (c: Cond) => {
    if (c.kind === 'year') return <div className="grid flex-1 grid-cols-2 gap-2"><input inputMode="numeric" placeholder={t('yearFrom')} value={c.from} onChange={(e) => setCond(c.id, { from: e.currentTarget.value.replace(/\D/g, '').slice(0, 4) })} aria-label={t('yearFrom')} className={input} /><input inputMode="numeric" placeholder={t('yearTo')} value={c.to} onChange={(e) => setCond(c.id, { to: e.currentTarget.value.replace(/\D/g, '').slice(0, 4) })} aria-label={t('yearTo')} className={input} /></div>
    if (c.kind === 'type') return <Select label={t('type')} value={c.type} onChange={(type) => setCond(c.id, { type })} className={pick} options={[{ value: '', label: t('anyOf') }, ...TYPES.map((type) => ({ value: type as string, label: t(`type_${type}` as TextKey) }))]} />
    if (c.kind === 'tag') return <Select label={t('tags')} value={c.tag} onChange={(tag) => setCond(c.id, { tag })} className={pick} options={[{ value: '', label: t('anyOf') }, ...tags.map((x) => ({ value: x, label: x }))]} />
    if (c.kind === 'collection') return <Select label={t('condCollection')} value={c.collection} onChange={(collection) => setCond(c.id, { collection })} className={pick} options={[{ value: '', label: t('anyOf') }, ...paths]} />
    return <Select label={t('attachments')} value={c.files} onChange={(files) => setCond(c.id, { files })} className={pick} options={[{ value: 'with', label: t('filesWith') }, { value: 'without', label: t('filesWithout') }]} />
  }
  const condName = (k: Cond['kind']) => t(k === 'year' ? 'condYear' : k === 'type' ? 'type' : k === 'tag' ? 'tags' : k === 'collection' ? 'condCollection' : 'attachments')
  return (
    <Dialog open={open} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent data-advanced-search aria-describedby={undefined} className="top-[max(1rem,10dvh)] flex max-h-[calc(100dvh-max(1rem,10dvh)-1rem)] translate-y-0 flex-col sm:max-w-xl" onOpenAutoFocus={() => setQ(query)}>
        <DialogHeader><DialogTitle>{t('advancedSearch')}</DialogTitle></DialogHeader>
        <div className="grid shrink-0 grid-cols-[minmax(0,1fr)_auto] gap-3">
          {label(t('searchFor'), <input autoFocus value={q.text} onChange={(e) => set({ text: e.currentTarget.value })} aria-label={t('searchFor')} className={cn(input, q.regex && 'font-mono', !test && 'border-destructive')} />)}
          {label(t('searchIn'), <Select label={t('searchIn')} value={q.field} onChange={(field) => set({ field })} className="h-9 px-2.5 text-sm font-normal" options={(['any', 'title', 'authors', 'source', 'abstract', 'note', 'doi'] as const).map((f) => ({ value: f, label: t(`field_${f}` as TextKey) }))} />)}
        </div>
        <label className="flex shrink-0 items-center gap-2 text-sm"><Checkbox checked={q.regex} onCheckedChange={(on) => set({ regex: on === true })} /> {t('regex')}</label>
        <ul className="flex shrink-0 flex-col empty:hidden">
          <AnimatePresence initial={false}>
            {q.more.map((c) => (
              <motion.li key={c.id} data-cond={c.kind} initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={transitions.base} className="overflow-hidden">
                <div className="flex items-center gap-2 pb-2">
                  <span className="text-muted-foreground w-20 shrink-0 text-xs">{condName(c.kind)}</span>
                  {cond(c)}
                  <Button variant="ghost" size="icon-sm" aria-label={t('condRemove', { name: condName(c.kind) })} onClick={() => setQ((now) => ({ ...now, more: now.more.filter((x) => x.id !== c.id) }))}><X /></Button>
                </div>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
        <div className="-mt-2 shrink-0">
          <ButtonMenu label={t('condAdd')} items={CONDS.map((k) => ({ label: condName(k), icon: k === 'year' ? CalendarRange : k === 'type' ? Shapes : k === 'tag' ? Hash : k === 'collection' ? Folder : Paperclip, run: () => add(k) }))}>
            <Button variant="ghost" size="sm" className="text-primary -ml-2"><Plus /> {t('condAdd')}</Button>
          </ButtonMenu>
        </div>
        <div className="bg-card flex min-h-0 shrink flex-col rounded-md border">
          <p className="text-muted-foreground shrink-0 border-b px-3 py-1.5 text-xs" data-found={found.length}>{test ? t('foundN', { n: String(found.length) }) : t('regexBad')}</p>
          {/* (as many as there are, up to eight shown; more scroll) */}
          {found.length > 0 && (
            <ScrollArea className="max-h-[16.5rem] min-h-0 shrink">
              <ul className="py-1 text-sm">
                {found.slice(0, 200).map((i) => <li key={i.id} className="truncate px-3 py-1">{i.csl.title || t('untitled')} <span className="text-muted-foreground">· {[authorsOf(i.csl), yearOf(i.csl)].filter(Boolean).join(' · ')}</span></li>)}
              </ul>
            </ScrollArea>
          )}
        </div>
        <DialogFooter className="shrink-0 gap-2">
          <Button variant="outline" disabled={!found.length} onClick={() => onExport(found)}><Download /> {t('exportResults')}</Button>
          <Button disabled={!test} onClick={() => onShow(q)}><ListFilter /> {t('showResults')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// ---- tidying up: the same reference there more than once
const norm = (s = '') => s.toLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
/** Those that are one reference: the same DOI, or the same title, first author and year */
// (how alike two titles are, 0 to 1: the pairs of letters they share, as text is compared once case, accents and marks are set aside)
const pairsOf = (s: string) => { const out = new Map<string, number>(); const x = s.replace(/ /g, ''); for (let k = 0; k < x.length - 1; k++) { const p = x.slice(k, k + 2); out.set(p, (out.get(p) ?? 0) + 1) } return out }
export function alike(a: string, b: string) {
  const x = pairsOf(norm(a)), y = pairsOf(norm(b))
  let both = 0, all = 0
  for (const [p, n] of x) { both += Math.min(n, y.get(p) ?? 0); all += n }
  for (const n of y.values()) all += n
  return all ? (2 * both) / all : 0
}
const firstAuthor = (i: Item) => norm(i.csl.author?.[0]?.family ?? i.csl.author?.[0]?.literal ?? i.csl.editor?.[0]?.family ?? '')
/** Those that are one reference: the same DOI; or the same title (case, accents and marks aside), first author and year; or, suspected,
 * titles nearly alike (a word or so apart) with the same first author and year */
export function duplicates(items: Item[]): Item[][] {
  // (joined by anything they share: one by DOI with a second, that one by title with a third, all three)
  const up = new Map<string, string>(), root = (x: string): string => { const p = up.get(x) ?? x; if (p === x) return x; const r = root(p); up.set(x, r); return r }
  const join = (a: string, b: string) => { const x = root(a), y = root(b); if (x !== y) up.set(x, y) }
  const first = new Map<string, string>()
  for (const i of items) {
    const keys = [i.csl.DOI && `doi ${i.csl.DOI.toLowerCase()}`, i.csl.title && `t ${norm(i.csl.title)} ${firstAuthor(i)} ${yearOf(i.csl)}`].filter(Boolean) as string[]
    for (const k of keys) { const seen = first.get(k); if (seen) join(i.id, seen); else first.set(k, i.id) }
  }
  // (nearly alike: compared only among those of the same first author and year)
  const by = new Map<string, Item[]>()
  for (const i of items) if (i.csl.title && firstAuthor(i)) { const k = `${firstAuthor(i)} ${yearOf(i.csl)}`; by.set(k, [...(by.get(k) ?? []), i]) }
  for (const same of by.values()) for (let a = 0; a < same.length; a++) for (let b = a + 1; b < same.length; b++) {
    if (root(same[a]!.id) !== root(same[b]!.id) && alike(same[a]!.csl.title!, same[b]!.csl.title!) >= 0.8) join(same[a]!.id, same[b]!.id)
  }
  const groups = new Map<string, Item[]>()
  for (const i of items) groups.set(root(i.id), [...(groups.get(root(i.id)) ?? []), i])
  return [...groups.values()].filter((g) => g.length > 1).map((g) => g.sort((a, b) => rankOf(a) - rankOf(b)))
}
/** Why they're taken for one: the same DOI, or the same title, first author and year */
export const reasonOf = (g: Item[]): { kind: 'doi'; doi: string } | { kind: 'title' } | { kind: 'similar' } => {
  const doi = g[0]!.csl.DOI?.toLowerCase(), title = norm(g[0]!.csl.title)
  return doi && g.every((i) => i.csl.DOI?.toLowerCase() === doi) ? { kind: 'doi', doi } : g.every((i) => norm(i.csl.title) === title) ? { kind: 'title' } : { kind: 'similar' }
}
/** What the one kept would have from the others that it hasn't */
function gains(keep: Item, rest: Item[]) {
  return {
    fields: [...new Set(rest.flatMap((o) => Object.keys(o.csl).filter((f) => o.csl[f] !== undefined && o.csl[f] !== '' && (keep.csl[f] === undefined || keep.csl[f] === ''))))],
    tags: [...new Set(rest.flatMap((o) => o.tags))].filter((x) => !keep.tags.includes(x)),
    collections: [...new Set(rest.flatMap((o) => o.collections))].filter((x) => !keep.collections.includes(x)),
    files: rest.flatMap((o) => o.files).filter((f, n, all) => !keep.files.some((x) => x.hash === f.hash) && all.findIndex((x) => x.hash === f.hash) === n).length,
    notes: rest.filter((o) => o.note).length,
  }
}
/** Those to go (`gone`) to the trash, what they had that the first of those left lacks (fields, tags, collections, files, notes) put in it
 *  first. (None left, or none to go: nothing done) */
export function merge(group: Item[], gone: ReadonlySet<string>) {
  const keep = group.find((i) => !gone.has(i.id)), rest = group.filter((i) => gone.has(i.id))
  if (!keep || !rest.length) return
  changeItems([keep.id], (k) => {
    const csl = { ...k.csl }
    for (const o of rest) for (const [f, v] of Object.entries(o.csl)) if (csl[f] === undefined || csl[f] === '') csl[f] = v
    return {
      csl, tags: [...new Set([...k.tags, ...rest.flatMap((o) => o.tags)])], collections: [...new Set([...k.collections, ...rest.flatMap((o) => o.collections)])],
      files: [...k.files, ...rest.flatMap((o) => o.files)].filter((f, n, all) => all.findIndex((x) => x.hash === f.hash) === n), note: [k.note, ...rest.map((o) => o.note)].filter(Boolean).join('\n\n'),
    }
  })
  trash(rest.map((o) => o.id))
}

/** The library's references in bundles, each looked through for references twice on its own (shares.ts): the account's own, and each
 *  shared collection's. One in a shared collection and the account's own copy of it are two on purpose; made one, the shared one would go
 *  to the trash of everyone in it. A shared collection this account may only view isn't tidied */
function bundles(items: Item[]): Item[][] {
  const by = new Map<string, Item[]>()
  for (const i of items) {
    if (i.share && roleOf(i.share) === 'viewer') continue
    by.set(i.share ?? '', [...(by.get(i.share ?? '') ?? []), i])
  }
  return [...by.values()]
}

/** Those there more than once, each group as it is: why they're taken for one, each one where it is (its collections, tags, files), and
 * which go to the trash, as ticked (to begin with, all but the first added; none of a group only suspected); one of each is always left,
 * taking what those going have that it lacks */
export function TidyDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const library = useLibrary(), found = useRef<Item[][]>([])
  // (looked for only while it's open: among thousands that takes a while; as they were, as it closes)
  const groups = useMemo(() => (open ? (found.current = bundles([...library.items.values()].filter((i) => !i.trashed)).flatMap(duplicates)) : found.current), [library, open])
  const stamped = useMemo(() => (open ? [...library.items.values()].filter(isStamped) : []), [library, open])
  // (each group's to go, as ticked; else, for those sure, all but the first; for those only suspected, none until they're looked at)
  const [ticked, setTicked] = useState<Record<string, string[]>>({})
  const keyOf = (g: Item[]) => g.map((i) => i.id).join()
  const goneOf = (g: Item[]) => new Set(ticked[keyOf(g)] ?? (reasonOf(g).kind === 'similar' ? [] : g.slice(1).map((i) => i.id)))
  const tick = (g: Item[], id: string, on: boolean) => { const now = goneOf(g); if (on) now.add(id); else now.delete(id); if (now.size < g.length) setTicked((d) => ({ ...d, [keyOf(g)]: [...now] })) }
  const going = groups.reduce((n, g) => n + goneOf(g).size, 0)
  // (each collection it's in, by its whole path; none: unfiled)
  const pathOf = (id: string) => { const out: string[] = []; for (let at = library.collections.get(id); at; at = at.parent ? library.collections.get(at.parent) : undefined) out.unshift(at.name); return out }
  const where = (i: Item) => i.collections.length ? i.collections.map((c) => <PathText key={c} path={pathOf(c)} />) : <span className="flex items-center gap-1"><Folder className="size-3 shrink-0" />{t('unfiled')}</span>
  return (
    <Dialog open={open} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent data-tidy aria-describedby={undefined} className="flex max-h-[calc(100dvh-2rem)] flex-col sm:max-w-2xl">
        <DialogHeader className="shrink-0"><DialogTitle>{t('tidyUp')}{groups.length > 0 && <span className="text-muted-foreground ml-2 text-sm font-normal tabular-nums">{groups.length}</span>}</DialogTitle></DialogHeader>
        <AnimatePresence initial={false}>
          {stamped.length > 0 && (
            <motion.div key="stamped" data-tidy-stamped initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="shrink-0 overflow-hidden">
              <div className="bg-card flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border p-3 text-sm">
                <span className="min-w-0 flex-1 basis-60"><span className="block font-medium">{t('stampedN', { n: String(stamped.length) })}</span><span className="text-muted-foreground block truncate text-xs">{stamped.slice(0, 3).map((i) => i.csl.title).join(' · ')}{stamped.length > 3 ? ' …' : ''}</span></span>
                <PutRight items={stamped} />
              </div>
            </motion.div>
          )}
        </AnimatePresence>
        {!groups.length && <p className="text-muted-foreground text-sm">{t('tidyLess')}</p>}
        {groups.length > 0 && (
          <ScrollArea className="-mx-3 min-h-0 flex-1 *:first:px-3">
            <ul className="flex flex-col gap-3">
              <AnimatePresence initial={false}>
                {groups.map((g) => {
                  const key = keyOf(g), gone = goneOf(g), on = gone.size > 0, keep = g.find((i) => !gone.has(i.id))!, rest = g.filter((i) => gone.has(i.id)), why = reasonOf(g), got = gains(keep, rest)
                  const gained = [got.fields.length && t('gainFields', { n: String(got.fields.length) }), got.tags.length && t('gainTags', { tags: got.tags.join(', ') }), got.collections.length && t('gainCollections', { names: got.collections.map((c) => library.collections.get(c)?.name ?? '').join(', ') }), got.files && t('gainFiles', { n: String(got.files) }), got.notes && t('gainNotes')].filter(Boolean)
                  return (
                    <motion.li key={key} data-group layout initial={{ opacity: 0 }} animate={{ opacity: on ? 1 : 0.55 }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="bg-card rounded-lg border p-3 text-sm">
                      <div className="mb-2 flex items-center gap-2.5">
                        <span data-group-title className="min-w-0 flex-1 truncate font-medium">{keep.csl.title || t('untitled')}</span>
                        <span data-reason={why.kind} className={cn('shrink-0 rounded-full px-2 py-0.5 text-[11px]', why.kind === 'similar' ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300' : 'bg-secondary text-muted-foreground')}>{why.kind === 'doi' ? t('sameDoi', { doi: why.doi }) : why.kind === 'title' ? t('sameTitle') : t('similarTitle')}</span>
                      </div>
                      <div role="group" aria-label={t('deleteWhich')} className="flex flex-col gap-1.5">
                        {g.map((i) => {
                          const kept = !gone.has(i.id), last = kept && g.length - gone.size === 1
                          return (
                            // (ticked: to the trash; the last one left can't be: one of each stays)
                            <label
                              key={i.id} data-tidy-item={i.id} title={last ? t('tidyKeepOne') : undefined}
                              className={cn('flex items-start gap-2.5 rounded-md border px-2.5 py-2 text-left transition-colors duration-200', !kept ? 'border-destructive/30 bg-destructive/5' : 'hover:bg-accent/50 border-transparent', last ? 'cursor-default' : 'cursor-pointer')}
                            >
                              <Checkbox className="mt-0.5" checked={!kept} disabled={last} aria-label={t('toTrashThis')} onCheckedChange={(to) => tick(g, i.id, to === true)} />
                              <span className="min-w-0 flex-1">
                                <span className="flex items-center gap-2"><FateChip kept={kept} /><span className="text-muted-foreground truncate text-xs">{[authorsOf(i.csl), yearOf(i.csl), i.csl['container-title']].filter(Boolean).join(' · ')}</span></span>
                                {why.kind === 'similar' && <span data-title className="mt-1 block truncate text-xs">“{i.csl.title}”</span>}
                                <span className="text-muted-foreground mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs">
                                  {where(i)}{i.tags.length > 0 && <span className="flex items-center gap-1"><Hash className="size-3" />{i.tags.join(', ')}</span>}{i.files.length > 0 && <span className="flex items-center gap-1"><Paperclip className="size-3" />{t('filesN', { n: String(i.files.length) })}</span>}<span>{t('addedOn', { date: new Date(i.added).toLocaleDateString() })}</span>
                                </span>
                              </span>
                            </label>
                          )
                        })}
                      </div>
                      <p data-gains className="text-muted-foreground mt-2 text-xs break-keep">{!on ? t('tidyNoneTicked') : gained.length ? t('tidyGains', { what: gained.join(' · ') }) : t('tidyNothingNew')}</p>
                    </motion.li>
                  )
                })}
              </AnimatePresence>
            </ul>
          </ScrollArea>
        )}
        <DialogFooter className="shrink-0">
          <Button variant="outline" onClick={onClose}>{t('close')}</Button>
          {groups.length > 0 && <Button disabled={!going} onClick={() => { for (const g of groups) merge(g, goneOf(g)); setTicked({}) }}><Merge /> {t('tidyTrashN', { n: String(going) })}</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Kept, or to the trash: one chip, as wide as the wider of the two, the one word fading into the other */
function FateChip({ kept }: { kept: boolean }) {
  return (
    <span data-fate={kept ? 'keep' : 'trash'} className={cn('relative inline-grid shrink-0 overflow-hidden rounded px-1.5 text-center text-[11px] font-medium whitespace-nowrap transition-colors duration-200', kept ? 'bg-primary text-primary-foreground' : 'bg-secondary text-muted-foreground')}>
      <span aria-hidden className="invisible col-start-1 row-start-1">{t('keepThis')}</span>
      <span aria-hidden className="invisible col-start-1 row-start-1">{t('toTrashThis')}</span>
      <AnimatePresence initial={false}>
        <motion.span key={String(kept)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.fast} className="col-start-1 row-start-1">{t(kept ? 'keepThis' : 'toTrashThis')}</motion.span>
      </AnimatePresence>
    </span>
  )
}

/** A collection's path, “A > B > C”: too long for its room, the last (the one it's in) stays whole; those between give way first, then
 * the first, fading out where they're cut (no dots): the first at its end, those between at both theirs */
export function PathText({ path }: { path: string[] }) {
  const last = path[path.length - 1] ?? '', before = path.slice(0, -1)
  const sep = <ChevronRight className="text-muted-foreground/60 size-3 shrink-0" />
  return (
    <span data-path={path.join(' > ')} title={path.join(' > ')} className="flex max-w-full min-w-0 items-center gap-0.5">
      <Folder className="mr-0.5 size-3 shrink-0" />
      {before.length > 0 && <><span className="fades-end min-w-0 shrink-[0.25] overflow-hidden whitespace-nowrap">{before[0]}</span>{sep}</>}
      {before.length > 1 && <><span className="fades-both min-w-0 overflow-hidden whitespace-nowrap">{before.slice(1).join(' > ')}</span>{sep}</>}
      <span className="shrink-0 whitespace-nowrap">{last}</span>
    </span>
  )
}
