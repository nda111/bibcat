import { ActionMenu, type MenuItem } from '@bibcat/ui/components/action-menu'
import { Button } from '@bibcat/ui/components/button'
import { ChangingText } from '@bibcat/ui/components/changing-text'
import { ChoiceMenu } from '@bibcat/ui/components/choice-menu'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@bibcat/ui/components/dialog'
import { ScrollArea } from '@bibcat/ui/components/scroll-area'
import { transitions } from '@bibcat/ui/motion'
import { cn } from 'cn'
import { ChevronRight, Cloud, CloudOff, CopyCheck, Folder, FolderPlus, Hash, Info, Inbox, Library, MonitorDown, RefreshCw, SearchCheck, ShieldCheck, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { install, useInstallable } from './install'
import { useKept } from './kept'
import { FadeText } from './FadeText'
import { AnimatePresence, motion } from 'motion/react'
import { useRef, useState, type MouseEvent, type PointerEvent, type ReactNode } from 'react'
import { press } from '@bibcat/ui/lib/press'
import { dropLine } from '@bibcat/ui/lib/drop-line'
import { done as dragDone, follow } from './drag'
import { AboutDialog } from './About'
import { LANGS, setLang, t, useLang } from './i18n'
import { LanguageIcon, Logo } from './icons'
import { item } from './commands'
import { addCollection, byRank, moveCollection, erase, removeCollection, removeTag, renameCollection, renameTag, restore, useLibrary, libraryStore, type Collection, type Item } from './library'
import { useSync } from './sync'

const line = dropLine('bg-primary/70 h-[3px] rounded-full')

/** What's shown in the list: all of the library, a part of it, or the trash */
export type Section = { kind: 'all' } | { kind: 'unfiled' } | { kind: 'trash' } | { kind: 'collection'; id: string } | { kind: 'tag'; tag: string }
export const sameSection = (a: Section, b: Section) => a.kind === b.kind && (a.kind !== 'collection' || a.id === (b as typeof a).id) && (a.kind !== 'tag' || a.tag === (b as typeof a).tag)
export const sectionKey = (s: Section) => s.kind === 'collection' ? `c ${s.id}` : s.kind === 'tag' ? `t ${s.tag}` : s.kind
/** What can be done from the side with a part of the library (App has it done) */
export type SideActions = { add: (to: Section) => void; import: (to: Section) => void; export: (items: Item[], name: string) => void; verify: (items: Item[], name: string) => void; search: () => void; tidy: () => void; verifyAll: () => void }

/** The library's parts down the side: all of it, those in no collection, the trash; the collections, one in another; the tags */
export function Sidebar({ section, onSection, onPicked, act }: { section: Section; onSection: (to: Section) => void; /** one chosen (in a drawer: it closes) */ onPicked?: () => void; act: SideActions }) {
  const library = useLibrary(), sync = useSync(), lang = useLang(), installable = useInstallable()
  const [renaming, setRenaming] = useState<string | null>(null), [open, setOpen] = useState<Set<string>>(new Set()), [about, setAbout] = useState(false)
  const [asking, setAsking] = useState<null | { what: 'tag'; tag: string } | { what: 'collection'; id: string } | { what: 'collections'; ids: string[] } | { what: 'trash' }>(null)
  const [renamingTag, setRenamingTag] = useState<string | null>(null)
  const [toolsShown, setToolsShown] = useKept<'open' | 'folded'>('tools', 'open')
  // Collections picked together (Ctrl: one more or less; Shift: those between, as they're shown), to be moved, exported or deleted at once
  const [chosen, setChosen] = useState<Set<string>>(new Set()), anchor = useRef<string | null>(null)
  const items = [...library.items.values()], here = items.filter((i) => !i.trashed), trashed = items.filter((i) => i.trashed)
  const inCollection = (id: string) => here.filter((i) => i.collections.includes(id))
  const tags = new Map<string, number>()
  for (const i of here) for (const tag of i.tags) tags.set(tag, (tags.get(tag) ?? 0) + 1)
  const children = (parent: string | null) => [...library.collections.values()].filter((c) => c.parent === parent).sort(byRank)
  const go = (to: Section) => { onSection(to); onPicked?.() }
  const toggle = (id: string, to?: boolean) => setOpen((s) => { const n = new Set(s); if (to ?? !n.has(id)) n.add(id); else n.delete(id); return n })
  const sub = (parent: string | null) => { const made = addCollection(t('collectionUntitled'), parent); if (parent) toggle(parent, true); setRenaming(made.id) }

  // (`drop`: references dragged from the list are taken here: see drag.ts)
  const row = (to: Section, icon: ReactNode, label: ReactNode, n: number | null, extra: { drop?: string; depth?: number; before?: ReactNode; click?: (e: MouseEvent) => void; chosen?: boolean } = {}) => {
    const on = sameSection(section, to)
    return (
      <button
        type="button" data-section={to.kind} data-drop={extra.drop} aria-current={on || undefined} data-chosen={extra.chosen || undefined} onClick={(e) => (extra.click ? extra.click(e) : (setChosen(new Set()), go(to)))}
        style={{ paddingLeft: 12 + (extra.depth ?? 0) * 14 }}
        className={cn('hover:bg-accent/70 data-[over]:bg-primary/15 data-[over]:ring-primary/50 flex h-8 w-full min-w-0 items-center gap-2 rounded-md pr-2.5 text-left text-sm transition-[background-color,color,box-shadow] duration-200 outline-none focus-visible:ring-2 data-[over]:ring-2', on && 'bg-selected text-primary hover:bg-selected', extra.chosen && !on && 'bg-selected/60 ring-primary/30 ring-1')}
      >
        {extra.before}
        <span className="text-muted-foreground shrink-0 transition-colors duration-200 [[aria-current]_&]:text-primary [&_svg]:size-4">{icon}</span>
        <FadeText className="flex-1">{label}</FadeText>
        {n !== null && <span className="text-muted-foreground shrink-0 text-[11px] whitespace-nowrap tabular-nums">{n ? <ChangingText keeps="digits" text={String(n)} /> : ''}</span>}
      </button>
    )
  }
  const shownOrder = (): string[] => { const out: string[] = []; const walk = (p: string | null) => { for (const c of children(p)) { out.push(c.id); if (open.has(c.id)) walk(c.id) } }; walk(null); return out }
  function clickCollection(e: MouseEvent, c: Collection) {
    if (e.ctrlKey || e.metaKey) {
      const n = new Set(chosen.size ? chosen : section.kind === 'collection' ? [section.id] : [])
      if (n.has(c.id)) n.delete(c.id); else n.add(c.id)
      anchor.current = c.id
      return setChosen(n)
    }
    if (e.shiftKey && (anchor.current ?? (section.kind === 'collection' ? section.id : null))) {
      const order = shownOrder(), from = anchor.current ?? (section as { id: string }).id, [a, b] = [order.indexOf(from), order.indexOf(c.id)].sort((x, y) => x - y)
      return setChosen(new Set(order.slice(a!, b! + 1)))
    }
    setChosen(new Set()); anchor.current = c.id
    go({ kind: 'collection', id: c.id })
  }
  // (what a menu or a drag is for: all those picked, if it's among them; else it alone)
  const pickedWith = (c: Collection) => (chosen.size > 1 && chosen.has(c.id) ? shownOrder().filter((id) => chosen.has(id)).map((id) => library.collections.get(id)!) : [c])
  // A collection dragged: before or after another (a line there), or into it (it's lit), or, over the heading, to the top
  const tree$ = useRef<HTMLDivElement>(null)
  function dragCollection(e: PointerEvent, c: Collection) {
    if (e.button !== 0 || renaming) return
    let to: { parent: string | null; before: string | null } | null = null
    const going = pickedWith(c), moving = new Set(going.map((g) => g.id))
    press(e, {
      slack: 5,
      move: ({ x, y }) => {
        follow(x, y, going.length, c.name, going.map((g) => document.querySelector<HTMLElement>(`[data-collection-row="${CSS.escape(g.id)}"]`)).filter((el): el is HTMLElement => !!el))
        to = null
        const under = document.elementFromPoint(x, y), row = under?.closest<HTMLElement>('[data-collection-row]'), box = tree$.current
        if (lit.current && lit.current !== row) { delete lit.current.dataset.over; lit.current = null }
        if (!box) return
        if (under?.closest('[data-collections-head]')) { to = { parent: null, before: children(null)[0]?.id ?? null }; return line.show(box, 'top', { left: 8, top: 0, width: box.clientWidth - 16 }) }
        const id = row?.dataset.collectionRow
        if (!row || !id || moving.has(id)) return line.hide()
        const r = row.getBoundingClientRect(), o = library.collections.get(id)!, part = (y - r.top) / r.height, top = r.top - box.getBoundingClientRect().top
        if (part > 0.28 && part < 0.72) { line.hide(); row.dataset.over = ''; lit.current = row; to = { parent: id, before: null } }
        else {
          const sibs = children(o.parent), k = sibs.findIndex((x) => x.id === id), after = part >= 0.72
          to = { parent: o.parent, before: after ? sibs[k + 1]?.id ?? null : id }
          line.show(box, `${id} ${after}`, { left: 8 + 12, top: (after ? top + r.height : top) - 1.5, width: box.clientWidth - 36 })
        }
      },
      drop: () => { if (to) { for (const g of going) moveCollection(g.id, to.parent, to.before); if (to.parent) toggle(to.parent, true) } },
      end: () => { line.hide(); dragDone(); if (lit.current) { delete lit.current.dataset.over; lit.current = null } },
    })
  }
  const lit = useRef<HTMLElement | null>(null)
  // (a row that comes and goes: it grows from nothing, and shrinks back)
  const grows = (key: string, children: ReactNode) => (
    <motion.div key={key} layout="position" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="overflow-hidden">{children}</motion.div>
  )
  const nameField = (value: string, depth: number, done: (name: string | null) => void) => (
    <input
      autoFocus defaultValue={value} aria-label={t('rename')} style={{ marginLeft: 12 + depth * 14 }}
      className="bg-card focus-visible:ring-primary/40 my-px h-[30px] w-[calc(100%-1rem)] rounded-md border px-2 text-sm outline-none focus-visible:ring-2"
      onFocus={(e) => e.currentTarget.select()}
      onBlur={(e) => done(e.currentTarget.value.trim() || null)}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') { e.currentTarget.value = ''; e.currentTarget.blur() } }}
    />
  )
  const tree = (parent: string | null, depth: number): ReactNode => (
    <AnimatePresence initial={false}>
      {children(parent).map((c: Collection) => {
        const kids = children(c.id).length > 0, shown = open.has(c.id), to: Section = { kind: 'collection', id: c.id }
        return grows(c.id, (
          <>
            <ActionMenu groups={pickedWith(c).length > 1 ? (() => {
              const all = pickedWith(c), refs = here.filter((i) => i.collections.some((x) => all.some((g) => g.id === x))), name = t('collectionsN', { n: String(all.length) })
              return [[item('export', refs.length ? () => act.export(refs, name) : undefined, t('exportAll', { name })), item('verify', refs.length ? () => act.verify(refs, name) : undefined)], [item('deleteCollection', () => removeAll(all), t('collectionsDelete', { n: String(all.length) }))]]
            })() : [
              [item('add', () => act.add(to)), item('subcollection', () => sub(c.id)), item('rename', () => setRenaming(c.id))],
              [item('import', () => act.import(to)), item('export', inCollection(c.id).length ? () => act.export(inCollection(c.id), c.name) : undefined, t('exportAll', { name: c.name })), item('verify', inCollection(c.id).length ? () => act.verify(inCollection(c.id), c.name) : undefined)],
              [item('deleteCollection', () => remove(c))],
            ]}>
              <div data-collection-row={c.id} onPointerDown={(e) => dragCollection(e, c)} className="data-[over]:bg-primary/15 data-[over]:ring-primary/50 rounded-md transition-[background-color,box-shadow] duration-200 data-[over]:ring-2">
                {renaming === c.id ? nameField(c.name, depth, (name) => { if (name) renameCollection(c.id, name); setRenaming(null) }) : row(to, <Folder />, <motion.span key={c.name} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={transitions.base}>{c.name}</motion.span>, inCollection(c.id).length, {
                  depth, drop: `collection ${c.id}`, click: (e) => clickCollection(e, c), chosen: chosen.has(c.id),
                  before: (
                    <span
                      role="button" tabIndex={-1} aria-label={t(shown ? 'collapse' : 'expand')} onClick={(e) => { e.stopPropagation(); toggle(c.id) }}
                      className={cn('text-muted-foreground ease-out-soft -ml-4 grid size-4 shrink-0 place-items-center transition-[rotate,opacity] duration-300', !kids && 'pointer-events-none opacity-0', shown && 'rotate-90')}
                    ><ChevronRight className="size-3.5" /></span>
                  ),
                })}
              </div>
            </ActionMenu>
            <AnimatePresence initial={false}>
              {kids && shown && <motion.div key="kids" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} transition={transitions.base} className="overflow-hidden">{tree(c.id, depth + 1)}</motion.div>}
            </AnimatePresence>
          </>
        ))
      })}
    </AnimatePresence>
  )
  // (several: those with nothing in them gone at once; the others asked about, together)
  const removeAll = (all: Collection[]) => {
    const inside = (id: string): string[] => [id, ...children(id).flatMap((x) => inside(x.id))]
    const empty = all.filter((c) => !here.some((i) => i.collections.some((x) => inside(c.id).includes(x))))
    for (const c of empty) removeCollection(c.id)
    const full = all.filter((c) => !empty.includes(c))
    setChosen(new Set())
    if (full.length) setAsking({ what: 'collections', ids: full.map((c) => c.id) })
  }
  // (one with nothing in it, nor in those in it: gone at once; else, asked first)
  const remove = (c: Collection) => {
    const all = new Set([c.id]), walk = (id: string) => { for (const x of children(id)) { all.add(x.id); walk(x.id) } }
    walk(c.id)
    if (here.some((i) => i.collections.some((x) => all.has(x)))) return setAsking({ what: 'collection', id: c.id })
    removeCollection(c.id)
    if (section.kind === 'collection' && all.has(section.id)) go({ kind: 'all' })
  }
  const libraryMenu = (to: Section, list: Item[], name: string): MenuItem[][] => [
    [item('add', () => act.add(to)), item('newCollection', () => sub(null)), item('import', () => act.import(to))],
    [item('export', list.length ? () => act.export(list, name) : undefined, t('exportAll', { name }))],
  ]
  const asked = asking?.what === 'collection' ? library.collections.get(asking.id) : null, many = asking?.what === 'collections' ? asking.ids.length : 0

  return (
    <nav aria-label={t('library')} className="bg-muted flex h-full min-h-0 flex-col">
      {!onPicked && (
        <div className="flex h-12 shrink-0 items-center gap-2 px-3">
          <Logo className="text-primary size-7" /> <span className="text-primary text-lg font-bold">bibcat</span>
        </div>
      )}
      <ScrollArea slim className="flex-1">
        <div className="flex flex-col gap-0.5 px-2 pt-1 pb-3">
          <ActionMenu groups={libraryMenu({ kind: 'all' }, here, t('all'))}><div>{row({ kind: 'all' }, <Library />, t('all'), here.length)}</div></ActionMenu>
          <ActionMenu groups={libraryMenu({ kind: 'unfiled' }, here.filter((i) => !i.collections.length), t('unfiled'))}>
            <div>{row({ kind: 'unfiled' }, <Inbox />, t('unfiled'), here.filter((i) => !i.collections.length).length, { drop: 'unfiled' })}</div>
          </ActionMenu>
          <ActionMenu groups={[[item('restoreAll', trashed.length ? () => restore(trashed.map((i) => i.id)) : undefined)], [item('emptyTrash', trashed.length ? () => setAsking({ what: 'trash' }) : undefined)]]}>
            <div>{row({ kind: 'trash' }, <Trash2 />, t('trash'), trashed.length, { drop: 'trash' })}</div>
          </ActionMenu>
          <h2 data-collections-head className="text-muted-foreground mt-4 flex h-7 items-center justify-between px-3 text-xs font-medium">
            {t('collections')}
            <Button variant="ghost" size="icon-xs" aria-label={t('collectionNew')} title={t('collectionNew')} onClick={() => sub(null)}><FolderPlus /></Button>
          </h2>
          <div ref={tree$} className="relative">{tree(null, 0)}</div>
          <AnimatePresence initial={false}>{!library.collections.size && grows('none', <p className="text-muted-foreground px-3 py-1 text-xs break-keep">{t('collectionsNone')}</p>)}</AnimatePresence>
          <AnimatePresence initial={false}>
            {tags.size > 0 && grows('tags', <h2 className="text-muted-foreground mt-4 flex h-7 items-center px-3 text-xs font-medium">{t('tags')}</h2>)}
            {[...tags].sort(([a], [b]) => a.localeCompare(b)).map(([tag, n]) => grows(`tag ${tag}`, (
              <ActionMenu groups={[
                [item('rename', () => setRenamingTag(tag)), item('export', () => act.export(here.filter((i) => i.tags.includes(tag)), tag), t('exportAll', { name: `#${tag}` }))],
                [item('deleteTag', () => setAsking({ what: 'tag', tag }))],
              ]}>
                <div>{renamingTag === tag ? nameField(tag, 0, (name) => { if (name && name !== tag) { renameTag(tag, name); if (section.kind === 'tag' && section.tag === tag) go({ kind: 'tag', tag: name }) } setRenamingTag(null) }) : row({ kind: 'tag', tag }, <Hash />, tag, n)}</div>
              </ActionMenu>
            )))}
          </AnimatePresence>
        </div>
      </ScrollArea>
      {/* the tools: over all of the library */}
      {/* (folded away, as it was left: only its heading) */}
      <div data-tools data-folded={toolsShown === 'folded' || undefined} className="flex shrink-0 flex-col border-t px-2 py-2">
        <h2>
          <button type="button" aria-expanded={toolsShown !== 'folded'} onClick={() => setToolsShown(toolsShown === 'folded' ? 'open' : 'folded')} className="text-muted-foreground hover:text-foreground flex h-6 w-full items-center gap-1 rounded-md px-3 text-xs font-medium transition-colors">
            {t('tools')}<ChevronRight className={cn('ease-out-soft ml-auto size-3.5 transition-[rotate] duration-300', toolsShown !== 'folded' && 'rotate-90')} />
          </button>
        </h2>
        <AnimatePresence initial={false}>
          {toolsShown !== 'folded' && (
            <motion.div key="tools" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={transitions.base} className="flex flex-col gap-0.5 overflow-hidden">
              <Button variant="ghost" className="mt-0.5 w-full justify-start gap-2.5 px-3! font-normal [&_svg]:text-muted-foreground" onClick={() => { act.search(); onPicked?.() }}><SearchCheck /> {t('advancedSearch')}</Button>
              <Button variant="ghost" className="w-full justify-start gap-2.5 px-3! font-normal [&_svg]:text-muted-foreground" onClick={() => { act.tidy(); onPicked?.() }}><CopyCheck /> {t('tidyUp')}</Button>
              <Button variant="ghost" className="w-full justify-start gap-2.5 px-3! font-normal [&_svg]:text-muted-foreground" onClick={() => { act.verifyAll(); onPicked?.() }}><ShieldCheck /> {t('verifyAll')}</Button>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <div className="flex shrink-0 flex-col gap-0.5 border-t px-2 py-2">
        {sync.on && (
          <a href="/account" className="text-muted-foreground hover:bg-accent/70 flex h-9 items-center gap-2.5 rounded-md px-3 text-sm transition-colors" title={t(`sync_${sync.status}`)}>
            {sync.status === 'offline' ? <CloudOff className="size-4" /> : sync.status === 'sending' ? <RefreshCw className="size-4 animate-spin" /> : <Cloud className="text-primary size-4" />}
            <span className="min-w-0 flex-1 truncate">{sync.me.name || sync.me.username}</span>
          </a>
        )}
        {/* (as pdfcat's: only while it can be, not once it's installed, nor in the app itself) */}
        {installable && (
          <Button variant="ghost" className="text-muted-foreground w-full justify-start gap-2.5 px-3!" title={t('installText')} onClick={() => void install().then((done) => { if (done) toast.success(t('installed'), { duration: 8_000 }) }).catch(console.error)}>
            <MonitorDown /> {t('installAppShort')}
          </Button>
        )}
        <ChoiceMenu fit label={t('language')} value={lang} options={[{ value: 'auto', label: t('languageAuto') }, ...LANGS]} onChange={setLang}>
          <Button variant="ghost" className="text-muted-foreground w-full justify-start gap-2.5 px-3!"><LanguageIcon /> {LANGS.find((l) => l.value === lang)?.label ?? t('language')}</Button>
        </ChoiceMenu>
        <Button variant="ghost" className="text-muted-foreground w-full justify-start gap-2.5 px-3!" onClick={() => setAbout(true)}>
          <Info /> {t('about')} <span className="text-muted-foreground/70 ml-auto text-[11px] font-normal">v{__VERSION__}</span>
        </Button>
        <AboutDialog open={about} onClose={() => setAbout(false)} />
      </div>
      <Dialog open={!!asking} onOpenChange={(now) => { if (!now) setAsking(null) }}>
        <DialogContent data-confirm className="sm:max-w-md" showCloseButton={false} onOpenAutoFocus={(e) => { e.preventDefault(); (e.currentTarget as HTMLElement).querySelector<HTMLElement>('[data-yes]')?.focus() }}>
          <DialogHeader>
            <DialogTitle>{many ? t('collectionsDeleteTitle', { n: String(many) }) : asking?.what === 'tag' ? t('tagDeleteTitle', { tag: asking.tag }) : asking?.what === 'trash' ? t('emptyTrashTitle', { n: String(trashed.length) }) : t('collectionDeleteTitle', { name: asked?.name ?? '' })}</DialogTitle>
            <DialogDescription className="break-keep whitespace-pre-line">
              {many ? t('collectionsDeleteText') : asking?.what === 'tag' ? t('tagDeleteText', { n: String(tags.get(asking.tag) ?? 0) }) : asking?.what === 'trash' ? t('emptyTrashText') : t('collectionDeleteText', { n: String(asked ? inCollection(asked.id).length : 0) })}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAsking(null)}>{t('cancel')}</Button>
            <Button data-yes variant="destructive" onClick={() => {
              if (asking?.what === 'tag') { removeTag(asking.tag); if (section.kind === 'tag' && section.tag === asking.tag) go({ kind: 'all' }) }
              else if (asking?.what === 'trash') erase(trashed.map((i) => i.id))
              else if (asking?.what === 'collections') { for (const id of asking.ids) removeCollection(id); if (section.kind === 'collection' && !libraryStore.get().collections.has(section.id)) go({ kind: 'all' }) }
              else if (asking?.what === 'collection') { removeCollection(asking.id); if (section.kind === 'collection' && section.id === asking.id) go({ kind: 'all' }) }
              setAsking(null)
            }}>{t('delete')}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </nav>
  )
}
