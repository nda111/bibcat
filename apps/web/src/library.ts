// The library: references (each as CSL-JSON, what citation styles read, with bibcat's own about it), the collections they're in,
// and the PDFs attached to them. Kept in this browser (IndexedDB) and, connected to a CSW Studio server, kept the same in each of the
// account's browsers (see sync.ts). Every change is a whole reference or collection put, or one taken away: what's changed is told as
// such (`changes`), in the order it was made, which is how it's sent.
import { useSyncExternalStore } from 'react'
import { forgetFound } from './related-kept'

/** A reference as citation styles have it (CSL-JSON): its type, title, authors, where and when it was published... */
export type Csl = {
  id?: string
  type: string
  title?: string
  author?: Name[]
  editor?: Name[]
  issued?: { 'date-parts'?: (number | string)[][]; literal?: string }
  'container-title'?: string
  volume?: string | number
  issue?: string | number
  page?: string
  publisher?: string
  DOI?: string
  URL?: string
  ISBN?: string
  ISSN?: string
  abstract?: string
  [field: string]: unknown
}
export type Name = { family?: string; given?: string; literal?: string; 'non-dropping-particle'?: string; 'dropping-particle'?: string }
/** A file with it, known by what's in it (SHA-256: the same file attached twice is one) */
/** A file attached: one of the person's own on the server (`node`: in their files, as dbcat shows them), which the reference points at; its
 *  name, size and SHA-256 as they were last seen there. No node: not on a server (yet). The SHA-256 is what this browser's copy is kept by */
/** `linked`: its file was in the person's files before it was attached (one of the same content: bibcat made none) */
export type Attachment = { hash: string; name: string; size: number; node?: string; linked?: true }
export type Item = {
  id: string
  csl: Csl
  tags: string[]
  collections: string[]
  files: Attachment[]
  note: string
  added: number
  modified: number
  /** its place in the library's own order (the number column): lower first; none yet, by when it was added */
  rank?: number
  /** in the trash since then */
  trashed?: number
  /** looked up by the reference check (see verify/), as it was then: kept with it (and so on the server); its details changed since, gone */
  checked?: CheckedHere
  /** in a shared collection's bundle: that share's id (shares.ts); none: the account's own */
  share?: string
  /** (in this browser only) not taken in: see Library.refused */
  refused?: boolean
}
export type Collection = {
  id: string; name: string; parent: string | null; added: number; /** its place among those beside it: lower first (none: by name, after those with one) */ rank?: number
  /** in a shared collection's bundle: that share's id (shares.ts) */
  share?: string
  /** (the account's own data only) where a shared collection goes, its share's data not here yet: kept apart (Library.stubs), never shown */
  stub?: boolean
}
/** `stubs`: shared collections whose share's data isn't here yet, where they go (shares.ts); not shown.
 *  `refused`: references in a collection someone else shares whose id isn't one (isId); not shown nor used, but kept, as a whole copy of
 *  the share's data this browser sends has to have them (else they'd be gone for everyone in it) */
export type Library = { items: Map<string, Item>; collections: Map<string, Collection>; stubs: Map<string, Collection>; refused: Map<string, Item> }
/** One change: a whole one put, or (null) taken away */
export type Change = { kind: 'item'; id: string; value: Item | null } | { kind: 'collection'; id: string; value: Collection | null }

// ---- kept in this browser
const NAME = 'bibcat'
let db: IDBDatabase | null = null
const done = <T>(request: IDBRequest<T>) => new Promise<T>((resolve, reject) => {
  request.onsuccess = () => resolve(request.result)
  request.onerror = () => reject(request.error)
})
type Store = 'items' | 'collections' | 'files' | 'meta'
async function open() {
  if (db) return db
  const request = indexedDB.open(NAME, 1)
  request.onupgradeneeded = () => {
    for (const store of ['items', 'collections', 'files', 'meta']) request.result.createObjectStore(store)
  }
  db = await done(request)
  return db
}
/** Several changes to what's kept, at once (all or none) */
export async function write(store: Store | Store[], act: (tx: IDBTransaction) => void) {
  const tx = (await open()).transaction(store, 'readwrite')
  act(tx)
  await new Promise<void>((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onabort = tx.onerror = () => reject(tx.error)
  })
}
export async function read<T>(store: Store, key: string) {
  return done((await open()).transaction(store).objectStore(store).get(key) as IDBRequest<T | undefined>)
}
async function all<T>(store: Store) {
  return done((await open()).transaction(store).objectStore(store).getAll() as IDBRequest<T[]>)
}

// ---- what's there now, for the page (and who's told when it changes)
let now: Library = { items: new Map(), collections: new Map(), stubs: new Map(), refused: new Map() }
let ready = false
const listeners = new Set<() => void>()
const tell = () => listeners.forEach((l) => l())
export const libraryStore = { get: () => now, subscribe: (l: () => void) => { listeners.add(l); return () => void listeners.delete(l) } }
export const useLibrary = () => useSyncExternalStore(libraryStore.subscribe, libraryStore.get)
export const isReady = () => ready

/** An id there's nothing wrong with. (bibcat's own are UUIDs; one's own references are kept whatever theirs are. This is asked only of
 *  what's in a collection someone else shares: see Library.refused) */
// eslint-disable-next-line no-control-regex
export const isId = (id: unknown): id is string => typeof id === 'string' && /^[^\s<>"'`&\x00-\x1f]{1,200}$/.test(id)
/** A web address a link may go to; none for any other kind (javascript:...) */
export const webLink = (url: unknown) => (typeof url === 'string' && /^https?:\/\//i.test(url.trim()) ? url.trim() : undefined)

/** Takes up what's kept */
export async function load() {
  try {
    const [items, collections] = await Promise.all([all<Item>('items'), all<Collection>('collections')])
    // (what was made meanwhile, before this came: kept, over what was kept)
    now = {
      items: new Map([...items.filter((i) => !i.refused).map((i) => [i.id, flatItem(i)] as const), ...now.items]),
      collections: new Map([...collections.filter((c) => !c.stub).map((c) => [c.id, c] as const), ...now.collections]),
      stubs: new Map([...collections.filter((c) => c.stub).map((c) => [c.id, c] as const), ...now.stubs]),
      refused: new Map([...items.filter((i) => i.refused).map((i) => [i.id, i] as const), ...now.refused]),
    }
  } catch (e) {
    console.error(e) // (a browser that keeps nothing, as a private window may: for this visit only)
  }
  ready = true
  mend()
  tell()
}

// References changed in another browser, just now: when (the list shows them so for a moment: see ItemList). Not what an engine hands
// over as it catches up (as the page loads, say: corecat's `catchingUp`)
const fresh = new Map<string, number>()
// What was deleted for good while this page is open, here or elsewhere: an ask to add it that comes late doesn't bring it back (added.ts)
const deleted = new Set<string>()
export const wasDeleted = (id: string) => deleted.has(id)
export const changedElsewhere = (id: string) => Date.now() - (fresh.get(id) ?? 0) < 1800

// Changes made here go to whoever sends them on (sync.ts), with what each was before (a reference moving between the account's own and a
// share's: shares.ts); those that come from elsewhere are only applied. 'share': sharing's own (a collection shared, left): not undone
export type From = 'elsewhere' | 'history' | 'final' | 'aside' | 'share'
const made = new Set<(changes: Change[], before: (Item | Collection | null)[], from: From | undefined) => void>()
export const onChanges = (listen: (changes: Change[], before: (Item | Collection | null)[], from: From | undefined) => void) => { made.add(listen); return () => void made.delete(listen) }
/** What a change made here comes to (shares.ts: a reference put in a shared collection, say, is copied there); null: not allowed */
let guard: (changes: Change[], from: From | undefined) => Change[] | null = (c) => c
export const setGuard = (g: typeof guard) => { guard = g }

// ---- what's been done here, to be undone (Ctrl+Z) and done again (Ctrl+Shift+Z): each step, how it all was before and after.
// Changes to one reference close together (a field being written) are one step.
// (a step the server made, as askcat organizing the library: `server` its id, undone and redone there, all of it at once)
type Step = { before: Change[]; after: Change[]; at: number; one: string | null; server?: string }
const undos: Step[] = [], redos: Step[] = [], MOST = 200
let steps = { undo: 0, redo: 0 }
const toldSteps = new Set<() => void>()
const stepsChanged = () => { steps = { undo: undos.length, redo: redos.length }; toldSteps.forEach((l) => l()) }
export const useSteps = () => useSyncExternalStore((l) => { toldSteps.add(l); return () => void toldSteps.delete(l) }, () => steps)
function record(changes: Change[]) {
  const before = changes.map((c): Change => ({ ...c, value: ((c.kind === 'item' ? now.items : now.collections) as Map<string, never>).get(c.id) ?? null }))
  const one = changes.length === 1 && changes[0]!.kind === 'item' ? changes[0]!.id : null, last = undos.at(-1), at = Date.now()
  if (one && last?.one === one && at - last.at < 1500) { last.after = changes; last.at = at }
  else { undos.push({ before, after: changes, at, one }); if (undos.length > MOST) undos.shift() }
  redos.length = 0
  stepsChanged()
}
/** What's gone for good taken out of the steps (undoing them would bring back what isn't there any more) */
function forget(changes: Change[]) {
  const gone = new Set(changes.filter((c) => !c.value).map((c) => c.id))
  const keep = (s: Step) => !s.before.concat(s.after).some((c) => gone.has(c.id))
  undos.splice(0, undos.length, ...undos.filter(keep)); redos.splice(0, redos.length, ...redos.filter(keep))
  stepsChanged()
}
/** The last thing done that can be undone, to know whether it's still that */
export const lastStep = (): unknown => undos.at(-1)
/** When the last step was made (ms since 1970), 0 if there's none */
export const lastStepAt = () => undos.at(-1)?.at ?? 0
export function undo() {
  const step = undos.pop()
  if (!step) return false
  redos.push(step)
  if (step.server) onServer(step.server, 'undo')
  else apply(step.before, 'history')
  stepsChanged()
  return true
}
export function redo() {
  const step = redos.pop()
  if (!step) return false
  undos.push(step)
  if (step.server) onServer(step.server, 'redo')
  else apply(step.after, 'history')
  stepsChanged()
  return true
}
// ---- the server's steps (corecat 1.12): told by its bus ('step'), undone and redone by its routes (sync.ts gives how: `setServerSteps`).
// What they changed comes back as any change from elsewhere does
let runServer: ((id: string, direction: 'undo' | 'redo') => Promise<boolean>) | null = null
export const setServerSteps = (run: typeof runServer) => { runServer = run }
function onServer(id: string, direction: 'undo' | 'redo') {
  // (not done there: put back where it was)
  void (runServer?.(id, direction) ?? Promise.resolve(false)).then((ok) => { if (!ok) serverStep(id, direction === 'undo' ? 'done' : 'undone') })
}
/** A server's step as it is now (made, or undone or redone elsewhere: askcat's box, another tab): on this page's Undo as one entry */
export function serverStep(id: string, state: 'done' | 'undone') {
  const u = undos.findIndex((s) => s.server === id), r = redos.findIndex((s) => s.server === id)
  if (state === 'done') {
    if (r >= 0) undos.push(...redos.splice(r, 1))
    else if (u < 0) { undos.push({ before: [], after: [], at: Date.now(), one: null, server: id }); if (undos.length > MOST) undos.shift(); redos.length = 0 }
  } else if (u >= 0) redos.push(...undos.splice(u, 1))
  stepsChanged()
}

/** Changes, made here (`from` unset: a step to be undone; 'history': one undone or done again; 'final': one that can't be, as what's
 * deleted for good) or come from elsewhere: in what's shown at once, and kept */
export function apply(changes: Change[], from?: From, how?: { catchingUp: boolean }) {
  if (!changes.length) return
  if (!from || from === 'aside' || from === 'final' || from === 'history') {
    const g = guard(changes, from)
    if (!g) return
    changes = g
    if (!changes.length) return
  }
  if (!from) record(changes)
  if (from === 'final') forget(changes)
  const before = changes.map((c) => ((c.kind === 'item' ? now.items : c.value?.stub ? now.stubs : now.collections) as Map<string, Item | Collection>).get(c.id) ?? (c.kind === 'collection' ? now.stubs.get(c.id) : undefined) ?? null)
  const items = new Map(now.items), collections = new Map(now.collections), stubs = new Map(now.stubs), refused = new Map(now.refused)
  for (const c of changes) {
    if (c.value) deleted.delete(c.id); else deleted.add(c.id)
    if (c.kind === 'item') { const [to, not] = c.value?.refused ? [refused, items] : [items, refused]; not.delete(c.id); if (c.value) to.set(c.id, flatItem(c.value)); else to.delete(c.id); continue }
    if (c.value?.stub) { stubs.set(c.id, c.value); collections.delete(c.id); continue }
    stubs.delete(c.id)
    if (c.value) collections.set(c.id, c.value)
    else collections.delete(c.id)
  }
  now = { items, collections, stubs, refused }
  tell()
  void write(['items', 'collections'], (tx) => {
    for (const c of changes) {
      const store = tx.objectStore(c.kind === 'item' ? 'items' : 'collections')
      if (c.value) store.put(c.value, c.id)
      else store.delete(c.id)
    }
  }).catch(console.error)
  if (from !== 'elsewhere') made.forEach((listen) => listen(changes, before, from))
  // (lit up: a reference another browser changed just now; not one taken as it was, nor any an engine hands over as it catches up)
  else if (!how?.catchingUp) { const at = Date.now(); changes.forEach((c, k) => { if (c.kind === 'item' && c.value && before[k] && JSON.stringify(before[k]) !== JSON.stringify(c.value)) fresh.set(c.id, at) }) }
}
/** All of it in place of what's there (a whole copy from the server) */
export function replace(items: Item[], collections: Collection[]) {
  const changes: Change[] = [
    ...[...now.items.keys()].filter((id) => !items.some((i) => i.id === id)).map((id) => ({ kind: 'item' as const, id, value: null })),
    ...[...now.collections.keys()].filter((id) => !collections.some((c) => c.id === id)).map((id) => ({ kind: 'collection' as const, id, value: null })),
    ...items.map((value) => ({ kind: 'item' as const, id: value.id, value })),
    ...collections.map((value) => ({ kind: 'collection' as const, id: value.id, value })),
  ]
  apply(changes, 'elsewhere')
}

/** Signed out (sync.ts): the account's library out of this browser, as one never connected has it: no references, no collections, no
 *  PDFs, and no undo history (which held them too) */
export async function clearHere() {
  undos.length = 0; redos.length = 0; stepsChanged()
  fresh.clear(); deleted.clear()
  try { localStorage.removeItem('bibcat:added') } catch { /* not allowed: none kept */ } // (added.ts)
  now = { items: new Map(), collections: new Map(), stubs: new Map(), refused: new Map() }
  tell()
  await write(['items', 'collections', 'files'], (tx) => { for (const s of ['items', 'collections', 'files'] as const) tx.objectStore(s).clear() })
  await forgetFound() // (what papers were looked into, too)
}

// ---- what's done to it, as changes
/** A check's result, as it's kept: what it found (verify/check.ts's), of what the reference said then, when; and what a person made of it */
export type CheckedHere = { result: import('./verify/check').Checked; of: string; at: number; own?: import('./verify/check').Verdict }
export const newId = () => crypto.randomUUID()
export const rankOf = (i: Item) => i.rank ?? i.added
export function addItems(csls: Csl[], also: Partial<Pick<Item, 'collections' | 'tags' | 'files' | 'note'>> = {}) {
  const at = Date.now(), last = Math.max(0, ...[...now.items.values()].map(rankOf))
  const items = csls.map((csl, i): Item => ({ id: newId(), csl: clean(csl), tags: [], collections: [], files: [], note: '', ...also, added: at + i, modified: at + i, rank: Math.max(last, at) + i + 1 }))
  apply(items.map((value) => ({ kind: 'item', id: value.id, value })))
  return items
}
/** Works found, put where the person says, all in one step to undo: new references, those there already filed there too, and collections made for it */
export function addFound(csls: Csl[], there: string[], collections: string[], made: Collection[]): Item[] {
  const at = Date.now(), last = Math.max(0, ...[...now.items.values()].map(rankOf)), changes: Change[] = made.map((value) => ({ kind: 'collection', id: value.id, value }))
  const items = csls.map((csl, i): Item => ({ id: newId(), csl: clean(csl), tags: [], collections, files: [], note: '', added: at + i, modified: at + i, rank: Math.max(last, at) + i + 1 }))
  changes.push(...items.map((value): Change => ({ kind: 'item', id: value.id, value })))
  for (const id of there) { const i = now.items.get(id); if (i && collections.some((c) => !i.collections.includes(c))) changes.push({ kind: 'item', id, value: { ...i, collections: [...new Set([...i.collections, ...collections])], modified: at } }) }
  if (changes.length) apply(changes)
  return items
}
/** One or more changed (each as `change` makes it, from how it is). What it's said to be changed into, its check is no longer of: gone. */
export function changeItems(ids: Iterable<string>, change: (item: Item) => Partial<Item>) {
  const at = Date.now(), changes: Change[] = []
  for (const id of ids) {
    const item = now.items.get(id)
    if (!item) continue
    const value: Item = { ...item, ...change(item), modified: at }
    if (value.checked && value.checked.of !== checkKey(value.csl)) delete value.checked
    changes.push({ kind: 'item', id, value })
  }
  apply(changes)
}
/** The attachments as their files are now (renamed, a new version, gone for good: null): not a step to undo, nor a change to the reference */
export function followFiles(now_: (f: Attachment, i: Item) => Attachment | null) {
  const changes: Change[] = []
  for (const item of now.items.values()) {
    const files = item.files.map((f) => now_(f, item))
    if (files.some((f, k) => f !== item.files[k])) changes.push({ kind: 'item', id: item.id, value: { ...item, files: files.filter((f): f is Attachment => !!f) } })
  }
  if (changes.length) apply(changes, 'final')
}
/** What the check found of one kept with it, or taken off: not a step to undo (it's what was looked up, not a change made to it) */
export function setChecked(id: string, checked: CheckedHere | undefined) {
  const item = now.items.get(id)
  if (!item || (!checked && !item.checked)) return
  const value: Item = { ...item }
  if (checked) value.checked = checked
  else delete value.checked
  apply([{ kind: 'item', id, value }], 'aside')
}
/** What a reference says that its check is of: changed, it's to be checked again */
// (all of what it says of itself but what isn't of the work: its abstract, a note, when it was looked at, its words for searching)
const UNCHECKED = new Set(['abstract', 'note', 'accessed', 'keyword', 'id', 'citation-key', 'language', 'source'])
export const checkKey = (csl: Csl) => JSON.stringify(Object.keys(csl).filter((k) => !UNCHECKED.has(k)).sort().map((k) => [k, (csl as Record<string, unknown>)[k]]))
/** Put where `before` is in the library's order (null: at its end), in the order given; the others keep theirs */
export function reorder(ids: string[], before: string | null) {
  const order = [...now.items.values()].sort((a, b) => rankOf(a) - rankOf(b)), moving = new Set(ids)
  // (before one that's moving itself: before the first after it that isn't)
  const from = before ? order.findIndex((i) => i.id === before) : -1, next = from < 0 ? null : order.slice(from).find((i) => !moving.has(i.id))?.id ?? null
  const rest = order.filter((i) => !moving.has(i.id)), at = next ? rest.findIndex((i) => i.id === next) : rest.length
  const lo = at > 0 ? rankOf(rest[at - 1]!) : (rest[0] ? rankOf(rest[0]) - ids.length - 1 : 0), hi = at < rest.length ? rankOf(rest[at]!) : lo + ids.length + 1
  const step = (hi - lo) / (ids.length + 1)
  const ranks = new Map(ids.map((id, k) => [id, lo + step * (k + 1)]))
  changeItems(ids, (i) => ({ rank: ranks.get(i.id) }))
}
/** A tag taken off every reference that has it (they stay) */
export function removeTag(tag: string) {
  changeItems([...now.items.values()].filter((i) => i.tags.includes(tag)).map((i) => i.id), (i) => ({ tags: i.tags.filter((t) => t !== tag) }))
}
export function renameTag(tag: string, to: string) {
  changeItems([...now.items.values()].filter((i) => i.tags.includes(tag)).map((i) => i.id), (i) => ({ tags: [...new Set(i.tags.map((t) => (t === tag ? to : t)))] }))
}
export const trash = (ids: Iterable<string>) => changeItems(ids, () => ({ trashed: Date.now() }))
export const restore = (ids: Iterable<string>) => changeItems(ids, () => ({ trashed: undefined }))
/** Gone for good (from the trash) */
export function erase(ids: Iterable<string>) {
  apply([...ids].map((id) => ({ kind: 'item', id, value: null })), 'final')
}
export function addCollection(name: string, parent: string | null = null) {
  const value: Collection = { id: newId(), name, parent, added: Date.now() }
  apply([{ kind: 'collection', id: value.id, value }])
  return value
}
/** Collections beside each other, in their order */
export const byRank = (a: Collection, b: Collection) => (a.rank ?? Infinity) - (b.rank ?? Infinity) || a.name.localeCompare(b.name)
/** A collection put among those in `parent` (null: at the top), before `before` (null: last); the others there numbered in their order */
export function moveCollection(id: string, parent: string | null, before: string | null) {
  const c = now.collections.get(id)
  if (!c) return
  // (not into itself, or one within it)
  for (let p = parent; p; p = now.collections.get(p)?.parent ?? null) if (p === id) return
  const beside = [...now.collections.values()].filter((x) => x.parent === parent && x.id !== id).sort(byRank)
  const at = before ? beside.findIndex((x) => x.id === before) : -1
  beside.splice(at < 0 ? beside.length : at, 0, { ...c, parent })
  apply(beside.map((x, k): Change => ({ kind: 'collection', id: x.id, value: { ...x, rank: k } })).filter((ch, k) => ch.id === id || beside[k]!.rank !== k))
}
export function renameCollection(id: string, name: string) {
  const c = now.collections.get(id)
  if (c) apply([{ kind: 'collection', id, value: { ...c, name } }])
}
/** A collection, with those in it; the references in them stay in the library */
export function removeCollection(id: string) {
  const gone = new Set([id]), inside = (of: string) => [...now.collections.values()].filter((c) => c.parent === of)
  const walk = (of: string) => { for (const c of inside(of)) { gone.add(c.id); walk(c.id) } }
  walk(id)
  const at = Date.now(), items = [...now.items.values()].filter((i) => i.collections.some((c) => gone.has(c)))
  apply([
    ...items.map((i): Change => ({ kind: 'item', id: i.id, value: { ...i, collections: i.collections.filter((c) => !gone.has(c)), modified: at } })),
    ...[...gone].map((cid): Change => ({ kind: 'collection', id: cid, value: null })),
  ])
}

/** What's kept of a reference: CSL-JSON without what's empty, and without its id (the item's is the one) */
export function clean(csl: Csl): Csl {
  const out: Csl = { type: KINDS_OF[csl.type] ?? (csl.type || 'article-journal') }
  for (const [k, v] of Object.entries(flat(csl))) {
    if (k === 'id' || k === '_graph' || k === 'citation-key' || v === undefined || v === null || v === '' || (Array.isArray(v) && !v.length)) continue
    out[k] = v
  }
  return out
}
// CSL's fields that are lists (people; and keywords' "categories"): every other is one piece of text
const LISTS = new Set(['author', 'editor', 'translator', 'container-author', 'collection-editor', 'composer', 'director', 'editorial-director', 'illustrator', 'interviewer', 'original-author', 'recipient', 'reviewed-author', 'chair', 'compiler', 'contributor', 'curator', 'executive-producer', 'guest', 'host', 'narrator', 'organizer', 'performer', 'producer', 'script-writer', 'series-creator', 'categories'])
/** Crossref's kinds that aren't CSL's words, as CSL has them */
const KINDS_OF: Record<string, string> = {
  'journal-article': 'article-journal', 'proceedings-article': 'paper-conference', 'posted-content': 'article', 'book-chapter': 'chapter', 'book-section': 'chapter', 'book-part': 'chapter', 'book-track': 'chapter',
  monograph: 'book', 'edited-book': 'book', 'reference-book': 'book', 'book-set': 'book', 'book-series': 'book', proceedings: 'book', 'proceedings-series': 'book', dissertation: 'thesis', 'reference-entry': 'entry', 'report-component': 'report', 'report-series': 'report',
  journal: 'periodical', 'journal-issue': 'periodical', 'journal-volume': 'periodical', 'peer-review': 'review', component: 'document', database: 'dataset', other: 'document', grant: 'document',
}
/** A reference whose text fields are text, its kind one of CSL's: some arrive as lists (citation-js reads a book's publisher "A and B" as two), which nothing
 *  that shows them expects. The same one back if there's none such */
export function flat(csl: Csl): Csl {
  // (a registry's own word for its kind, which styles don't know: CSL's)
  let out: Csl | null = KINDS_OF[csl.type] ? { ...csl, type: KINDS_OF[csl.type]! } : null
  for (const [k, v] of Object.entries(csl)) {
    // (people written as plain text: one name, as it's written)
    if (LISTS.has(k) && k !== 'categories' && typeof v === 'string' && v.trim()) { (out ??= { ...csl })[k] = [{ literal: v.trim() }]; continue }
    if (!Array.isArray(v) || LISTS.has(k) || !v.every((x) => typeof x === 'string' || typeof x === 'number')) continue
    ;(out ??= { ...csl })[k] = v.join(k === 'publisher' || k === 'institution' ? ' and ' : '; ')
  }
  return out ?? csl
}
const flatItem = <T extends Item | null | undefined>(i: T): T => { if (!i) return i; const csl = flat(i.csl); if (csl === i.csl) return i; mended.set(i.id, { ...i, csl, modified: Date.now() }); queueMicrotask(mend); return { ...i, csl } as T }
// (those made right as they were read: written so once, as a change like any other but not a step to undo, so every device has them so)
const mended = new Map<string, Item>()
function mend() {
  if (!mended.size || !ready) return
  const changes = [...mended.values()].filter((i) => now.items.has(i.id)).map((value): Change => ({ kind: 'item', id: value.id, value }))
  mended.clear()
  if (changes.length) apply(changes, 'aside')
}

// ---- files: kept here as they are, by their hash
export async function hashOf(blob: Blob) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256', await blob.arrayBuffer()))].map((b) => b.toString(16).padStart(2, '0')).join('')
}
export async function keepFile(file: File): Promise<Attachment> {
  const hash = await hashOf(file)
  await write('files', (tx) => tx.objectStore('files').put(file, hash))
  return { hash, name: file.name, size: file.size }
}
/** The file, kept here; or, if it isn't, from the server (and kept then) */
export async function fileOf(a: Attachment, fetchIt?: (a: Attachment) => Promise<Blob | null>): Promise<Blob | null> {
  const there = await read<Blob>('files', a.hash).catch(() => undefined)
  if (there) return there
  const got = await fetchIt?.(a)
  if (got) await write('files', (tx) => tx.objectStore('files').put(got, a.hash)).catch(console.error)
  return got ?? null
}
/** Files no reference has any more: let go of */
export async function dropUnused() {
  const used = new Set([...now.items.values()].flatMap((i) => i.files.map((f) => f.hash)))
  const keys = await done((await open()).transaction('files').objectStore('files').getAllKeys())
  const gone = keys.map(String).filter((k) => !used.has(k))
  if (gone.length) await write('files', (tx) => { for (const k of gone) tx.objectStore('files').delete(k) })
  return gone
}

// ---- how a reference is told about
/** Its family name, with what's of it ("van der Maaten", some of it kept apart, as BibTeX is read) */
const wholeFamily = (n: Name) => [n['dropping-particle'], n['non-dropping-particle'], n.family].filter(Boolean).join(' ')
export const nameOf = (n: Name) => n.literal ?? [n.given, wholeFamily(n)].filter(Boolean).join(' ')
export const familyOf = (n: Name) => n.literal ?? (wholeFamily(n) || (n.given ?? ''))
export function authorsOf(csl: Csl, most = 3) {
  const names = csl.author ?? csl.editor ?? []
  if (!names.length) return ''
  const shown = names.slice(0, most).map(familyOf)
  return names.length > most ? `${shown.join(', ')} et al.` : shown.join(', ')
}
export function yearOf(csl: Csl) {
  const y = csl.issued?.['date-parts']?.[0]?.[0] ?? csl.issued?.literal?.match(/\d{4}/)?.[0]
  return y ? String(y) : ''
}
/** All of what can be searched for, in one line */
const HYPHENS = /[\u00ad\u2010-\u2015\u2212-]+/g
/** Whether each word is somewhere in a text (both in small letters), hyphens or not: "selfslimmed", "self slimmed" and "self-slimmed" are one */
export function hasWords(text: string, words: string[]) {
  let joined: string | null = null
  return words.every((w) => {
    if (text.includes(w)) return true
    joined ??= text.replace(HYPHENS, '')
    const parts = w.split(HYPHENS).filter(Boolean)
    return parts.length > 0 && (joined.includes(parts.join('')) || (parts.length > 1 && parts.every((p) => text.includes(p))))
  })
}
export const searchable = (i: Item) => [i.csl.title, ...(i.csl.author ?? []).map(nameOf), yearOf(i.csl), i.csl['container-title'], i.csl.DOI, i.csl.publisher, i.tags.join(' '), i.note, i.csl.abstract].filter(Boolean).join(' ').toLowerCase()
