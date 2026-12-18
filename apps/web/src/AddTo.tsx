// Where works found are to go, asked as they're added: the library alone, or any of the collections (the sidebar's tree; several may be
// ticked), or a new one, made in place. The last choice is ticked to begin with, so Enter is enough. A new collection is only made as the
// works are added, all one step to undo; let go of, nothing's made.
import { Button } from '@corecat/ui/components/button'
import { Checkbox } from '@corecat/ui/components/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { Grows } from '@corecat/ui/components/grows'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { ChangingWord } from '@corecat/ui/components/select'
import { Spinner } from '@corecat/ui/components/spinner'
import { transitions } from '@corecat/ui/motion'
import { sharedWithOthers, useShareLive } from '@corecat/ui/share'
import { cn } from 'cn'
import { Check, Folder, FolderPlus, Library, Plus, Users } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { FadeText } from './FadeText'
import { useHeld } from './dialogs'
import { t } from './i18n'
import { byRank, newId, useLibrary, type Collection } from './library'
import { isRoot, live, roleOf } from './shares'

// (a row opening or closing: the dialog goes with it, not after it: corecat's dialog.tsx)
const growing = {
  onAnimationStart: () => { document.querySelector('[data-add-to] [data-to-rows]')?.toggleAttribute('data-growing', true) },
  onAnimationComplete: () => { document.querySelector('[data-add-to] [data-to-rows]')?.toggleAttribute('data-growing', false) },
}

const KEPT = 'bibcat:add-to'
const lastChoice = (): string[] | null => { try { const all: unknown = JSON.parse(localStorage.getItem(KEPT) ?? 'null'); return Array.isArray(all) ? all.filter((x): x is string => typeof x === 'string') : null } catch { return null } }
const keepChoice = (ids: string[]) => { try { localStorage.setItem(KEPT, JSON.stringify(ids)) } catch { /* not allowed: not kept */ } }

/** The last choice, of those still there */
export const lastPlaces = (library: { collections: Map<string, Collection> }) => (lastChoice() ?? []).filter((id) => { const c = library.collections.get(id); return c && roleOf(c.share) !== 'viewer' })

export type Where = { collections: string[]; made: Collection[] }
/** `what`: what's added, in words, how many, and how many of them the library has already (null: not asking); `first`: ticked when nothing was chosen before;
 *  `now`: only the place is being chosen, for works added a step on (Offered.tsx), and this is how it's chosen now */
export function AddToDialog({ what: given, first, now: chosen, onAdd, onClose }: { now?: Where; what: { title: string; n: number; there: number } | null; first: string[]; onAdd: (where: Where) => Promise<void>; onClose: () => void }) {
  const what = useHeld(given), opened = useRef(0), was = useRef(false)
  if (!!given !== was.current) { was.current = !!given; if (given) opened.current++ }
  const escape = useRef<() => boolean>(() => false)
  return (
    <Dialog open={!!given} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent
        data-add-to className="max-h-[calc(100dvh-2rem)] sm:max-w-md" onEscapeKeyDown={(e) => { if (escape.current()) e.preventDefault() }}
        onOpenAutoFocus={(e) => { e.preventDefault(); const box = e.currentTarget as HTMLElement; (box.querySelector<HTMLElement>('[data-to-row][aria-checked=true]') ?? box.querySelector<HTMLElement>('[data-to-row]'))?.focus() }}
      >
        {what && <Choice key={opened.current} what={what} first={first} now={chosen} escape={escape} onAdd={onAdd} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function Choice({ what, first, now: before, escape, onAdd, onClose }: { now?: Where; what: { title: string; n: number; there: number }; first: string[]; escape: React.RefObject<() => boolean>; onAdd: (where: Where) => Promise<void>; onClose: () => void }) {
  const library = useLibrary(), shares = useShareLive(live).rows
  const [made, setMade] = useState<Collection[]>(before?.made ?? []), [naming, setNaming] = useState<string | null>(null), [busy, setBusy] = useState(false)
  // (those one may only read aren't offered)
  const all = [...library.collections.values()].filter((c) => roleOf(c.share) !== 'viewer')
  const [ticked, setTicked] = useState<ReadonlySet<string>>(() => new Set((before?.collections ?? lastChoice() ?? first).filter((id) => [...all, ...made].some((c) => c.id === id))))
  const list = useRef<HTMLDivElement>(null), field = useRef<HTMLInputElement>(null)
  const everyone = [...all, ...made.filter((c) => c.id !== naming)], there = new Set(everyone.map((c) => c.id))
  const under = (parent: string | null, depth: number): { c: Collection; depth: number }[] => everyone.filter((c) => (c.parent && there.has(c.parent) ? c.parent : null) === parent).sort(byRank).flatMap((c) => [{ c, depth }, ...under(c.id, depth + 1)])
  // (one being named is first, where it's seen; named, it goes to its place)
  const fresh = made.find((c) => c.id === naming), rows = [...(fresh ? [{ c: fresh, depth: 0 }] : []), ...under(null, 0)]
  const toggle = (id: string) => setTicked((s) => { const out = new Set(s); if (!out.delete(id)) out.add(id); return out })
  const chosen = rows.filter(({ c }) => ticked.has(c.id) && c.id !== naming).map(({ c }) => c)
  const nothing = !chosen.length && what.there === what.n // (there already, and nowhere to put them)

  const create = () => { if (naming) return; const c: Collection = { id: newId(), name: '', parent: null, added: Date.now() }; setMade([...made, c]); setNaming(c.id) }
  const drop = () => { const id = naming; setNaming(null); setMade((m) => m.filter((c) => c.id !== id)) }
  const named = (text: string, focus: boolean) => {
    if (!naming) return
    const name = text.trim(), id = naming
    if (!name) return drop()
    setMade((m) => m.map((c) => (c.id === id ? { ...c, name } : c))); setTicked((s) => new Set(s).add(id)); setNaming(null)
    if (focus) requestAnimationFrame(() => list.current?.querySelector<HTMLElement>(`[data-to-row="${id}"]`)?.focus())
  }
  useEffect(() => { escape.current = () => { if (naming) { drop(); requestAnimationFrame(() => list.current?.querySelector<HTMLElement>('[data-to-new]')?.focus()) } return !!naming }; return () => { escape.current = () => false } })
  useEffect(() => { if (naming) { field.current?.focus(); field.current?.scrollIntoView({ block: 'nearest' }) } }, [naming])
  async function add() {
    if (busy || nothing || naming) return
    setBusy(true)
    const ids = chosen.map((c) => c.id)
    keepChoice(ids)
    try { await onAdd({ collections: ids, made: made.filter((c) => ids.includes(c.id)) }) } finally { setBusy(false) }
  }
  // (the arrows go along the rows, Space ticks, Enter adds)
  const keys = (e: KeyboardEvent<HTMLElement>) => {
    const at = (e.target as HTMLElement).closest<HTMLElement>('[data-to-row],[data-to-new]')
    if (!at || naming) return
    if (e.key === 'Enter' && at.matches('[data-to-row]')) { e.preventDefault(); void add(); return }
    const way = { ArrowDown: 1, ArrowUp: -1, Home: -Infinity, End: Infinity }[e.key]
    if (!way) return
    e.preventDefault()
    const each = [...list.current!.querySelectorAll<HTMLElement>('[data-to-row],[data-to-new]')]
    each[Math.max(0, Math.min(each.length - 1, each.indexOf(at) + way))]!.focus()
  }
  const row = 'hover:bg-accent/60 flex h-10 w-full min-w-0 items-center gap-2.5 rounded-md pr-2.5 text-left text-sm transition-colors duration-150 outline-none focus-visible:bg-accent'
  const tick = (on: boolean) => <Checkbox checked={on} tabIndex={-1} aria-hidden className="pointer-events-none shrink-0" />
  return (
    <>
      <DialogHeader><DialogTitle>{t('toTitle')}</DialogTitle><DialogDescription className="line-clamp-2">{what.title}</DialogDescription></DialogHeader>
      <ScrollArea className="-mx-2 max-h-[min(50dvh,24rem)]">
        <div ref={list} data-to-rows role="group" aria-label={t('toTitle')} className="flex flex-col" onKeyDown={keys}>
          <button type="button" role="checkbox" aria-checked={!chosen.length} data-to-row="" onClick={() => setTicked(new Set())} className={cn(row, 'pl-2.5')}>{tick(!chosen.length)}<Library className="text-primary size-4 shrink-0" /><span className="truncate">{t('toLibrary')}</span></button>
          <AnimatePresence initial={false}>
            {rows.map(({ c, depth }) => {
              const share = isRoot(c) ? shares.find((r) => r.id === c.share) : undefined, others = sharedWithOthers(share) ? share!.members + share!.invited - 1 : 0, pad = { paddingLeft: 10 + Math.min(depth, 6) * 14 }
              return (
                <motion.div key={c.id} layout="position" layoutScroll initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0, transition: transitions.fast }} transition={{ ...transitions.base, layout: transitions.base }} {...growing} className={cn('relative shrink-0 overflow-hidden', c.id === fresh?.id && 'z-10')}>
                  {c.id === naming ? (
                    <div className={cn(row, 'hover:bg-transparent')} style={pad}>
                      {tick(true)}<Folder className="text-primary size-4 shrink-0" />
                      <input
                        ref={field} data-to-name aria-label={t('toName')} placeholder={t('collectionUntitled')} autoComplete="off" spellCheck={false} onBlur={(e) => named(e.currentTarget.value, false)}
                        onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); e.stopPropagation(); named(e.currentTarget.value, true) } }}
                        className="border-input bg-card h-7 min-w-0 flex-1 rounded-md border px-2 text-sm outline-none"
                      />
                    </div>
                  ) : (
                    <button type="button" role="checkbox" aria-checked={ticked.has(c.id)} data-to-row={c.id} onClick={() => toggle(c.id)} className={row} style={pad}>
                      {tick(ticked.has(c.id))}<Folder className="text-primary size-4 shrink-0" /><FadeText className="flex-1">{c.name}</FadeText>
                      {others > 0 && <span data-to-shared title={t('toShared', { n: String(others) })} aria-label={t('toShared', { n: String(others) })} className="text-muted-foreground flex shrink-0 items-center gap-1 text-xs tabular-nums"><Users className="size-3.5" />{others + 1}</span>}
                    </button>
                  )}
                </motion.div>
              )
            })}
          </AnimatePresence>
          <button type="button" data-to-new disabled={!!naming} onClick={create} className={cn(row, 'text-muted-foreground hover:text-foreground pl-2.5 disabled:opacity-50')}><span className="size-4 shrink-0" /><FolderPlus className="size-4 shrink-0" />{t('toNew')}</button>
        </div>
      </ScrollArea>
      {/* (those there already aren't made twice) */}
      <div className="-mt-4"><Grows when={what.there > 0 && chosen.length > 0} gap={0}><p data-to-there className="text-muted-foreground pt-3 text-xs break-keep">{what.n === 1 ? t('toThereOne') : t('toThere', { n: String(what.there) })}</p></Grows></div>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>{t('cancel')}</Button>
        <Button data-to-ok disabled={busy || nothing || !!naming} onClick={() => void add()} className="min-w-0 max-sm:w-full">
          {busy ? <Spinner /> : before ? <Check /> : <Plus />}
          {/* (its words fade from one to the next, and its width glides: Cancel beside it goes along) */}
          <ChangingWord text={before ? t('toHere') : !chosen.length ? t('toAddLibrary', { n: String(what.n - what.there) }) : chosen.length === 1 ? t('toAddOne', { n: String(what.n), name: chosen[0]!.name.length > 22 ? `${chosen[0]!.name.slice(0, 20)}…` : chosen[0]!.name }) : t('toAddMany', { n: String(what.n), m: String(chosen.length) })} />
        </Button>
      </DialogFooter>
    </>
  )
}
