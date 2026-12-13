// The library kept the same in each of the account's browsers, through the server (the hub: hub.ts), by @corecat/client's sync engine
// (createSync, which began as bibcat 0.1's own): each change made here (library.ts's `changes`: a whole reference or collection put, or
// one taken away) is sent, and the others' are applied here in the server's order. Each bibcat page open here keeps its own engine.
// The PDFs attached go to the server too (/api/bibcat/files/<sha256>: the plugin's), and come from it when a browser hasn't one.
//
// The first time this browser is connected to an account, its library and the account's are put together as the user chooses (corecat's
// first-connect question: FirstConnect.tsx): the account has none, it starts with this browser's; this browser has none, it takes the
// account's; both have some: asked (import as a collection of its own, don't import, merge, replace the account's). What a choice could
// lose is kept aside in this browser (the account dialog lists it); before "replace", the account's library is saved on the server too.
//
// Signed out (the hub saying so: there, and no server; the root CLAUDE.md, "Signing out"): the account's library leaves this browser, its
// PDFs and the undo history with it, and what was kept aside of the account's; the changes it made here and hadn't sent are kept under
// its id (corecat's Kept.held) and sent when that account signs in again, never to another. What's made then is this browser's own, as
// before it was ever connected. The hub not reached (offline) is not a sign-out: nothing is cleared.
import { useSyncExternalStore } from 'react'
import { createSync, LATER, type Kept } from '@corecat/client/sync'
import { askFirst, type FirstChoice } from '@corecat/ui/first-connect'
import { createAside, type Aside as AsideOf } from '@corecat/client/aside'
import { apply, clearHere, libraryStore, newId, onChanges, read, setGuard, write, type Change, type Collection, type Item } from './library'
import { flat, guard, loadRoots, personal, route, streams } from './shares'
import * as conn from './hub'
import { currentLang } from './i18n'

export type { Copy } from './shares'
import type { Copy } from './shares'
export type { FirstChoice }

const KEPT = 'kept' // (the engine's, in the library's IndexedDB 'meta': whose library this is, how far it's caught up, what's not sent yet)
const ASIDE = 'aside' // (what the first connect kept aside)
/** The account's own part (shared collections: a stub each, their bundles apart: shares.ts) */
const copy = personal
const changesTo = (c: Copy | null): Change[] => {
  const now = personal(), items = c?.items ?? [], collections = c?.collections ?? []
  const keepItems = new Set(items.map((i) => i.id)), keepCollections = new Set(collections.map((x) => x.id))
  return [
    ...now.items.map((i) => i.id).filter((id) => !keepItems.has(id)).map((id): Change => ({ kind: 'item', id, value: null })),
    ...now.collections.filter((x) => !x.stub).map((x) => x.id).filter((id) => !keepCollections.has(id)).map((id): Change => ({ kind: 'collection', id, value: null })),
    ...collections.map((value): Change => ({ kind: 'collection', id: value.id, value })),
    ...items.map((value): Change => ({ kind: 'item', id: value.id, value })),
  ]
}

// ---------- the engine ----------
const engine = createSync<Copy, Change>({
  app: 'bibcat',
  local: {
    ...(flat.accountLocal as unknown as Omit<import('@corecat/client/sync').Local<Copy, Change>, 'clear'>),
    clear: async () => { await clearHere(); for (const a of await kept.list()) if (a.kind === 'account') await kept.drop(a.id) },
  },
  keep: {
    load: () => read<Kept<Change>>('meta', KEPT),
    save: (k) => write('meta', (tx) => tx.objectStore('meta').put(k, KEPT)),
  },
  onFirst: (mine) => first(mine),
})
engine.on((s) => conn.setSyncStatus(s))

// Changes made here: to the account's engine (sent once it runs), or a share's (shares.ts). Never connected, none are kept: the first
// connect takes the whole library.
setGuard(guard)
onChanges((changes, before, from) => route(changes, before, from, (mine) => { if (engine.kept.account || engine.status !== 'off') engine.change(...mine) }))

let started = false
/** Followed from now on: the engine runs while the hub has a server and an account; signed out, it clears what was the account's */
export async function startSync() {
  if (started) return
  started = true
  await write('meta', (tx) => tx.objectStore('meta').delete('sync')).catch(() => {}) // (bibcat 0.1's own server's: no longer used)
  await loadRoots()
  await conn.startHub()
  const follow = () => {
    const s = conn.state().hub
    // (the shares once the account's own data is in step: corecat's createShareStreams)
    if (s.server && s.user && engine.status === 'off') void engine.start().then(() => { if (engine.status !== 'off') { void sendFiles(); void streams.start() } })
    else if (s.hub && !s.server && engine.kept.account) void engine.start() // (signed out: corecat's start forgets the account's data)
  }
  conn.onConn(follow)
  follow()
}

// ---------- the first connect (corecat's question: askFirst, shown by FirstConnectHost in the account's dialog) ----------
/** The question asked again, after it was put off (the account dialog's "Choose now") */
export const askAgain = () => engine.askAgain()
/** Told once the first connect is done, and how */
export const firstDone = new Set<(how: FirstChoice) => void>()

/** This browser had a library of its own, and the account has one too (shown now, taken by the engine): what to do with this browser's */
async function first(mine: Copy): Promise<Change[] | void | typeof LATER> {
  const theirs = copy(), server = (() => { try { return new URL(conn.hub.state.server ?? '').host } catch { return conn.hub.state.server ?? '' } })()
  const where = { server, who: conn.state().me?.username ?? conn.hub.state.user?.username ?? '' }
  const how = await askFirst({ mine, theirs, server })
  if (!how) return LATER // (put off: this browser's library as it was, the sync waiting, asked again from the account dialog)
  if (how !== 'import') await kept.put({ kind: 'browser', doc: mine, ...where })
  if (how === 'replace') {
    await engine.save('replace').catch((e) => console.warn('sync: not saved on the server first:', e))
    await kept.put({ kind: 'account', doc: theirs, ...where })
  }
  const changes = how === 'import' ? imported(mine) : how === 'merge' ? merged(theirs, mine) : how === 'replace' ? changesTo(mine) : []
  queueMicrotask(() => { for (const f of firstDone) f(how) })
  return changes
}

const IMPORTED = { en: 'Imported from this browser', ko: '이 브라우저에서 가져옴' }
const fold = (s: unknown) => String(s ?? '').trim().toLowerCase()

/** Import: this browser's references into the account's library, all in a new collection "Imported from this browser", its collections
 *  inside that one; each with an id of its own (none the account's) */
export function imported(mine: Copy): Change[] {
  const top: Collection = { id: newId(), name: IMPORTED[currentLang()], parent: null, added: Date.now() }
  const ids = new Map(mine.collections.map((c) => [c.id, newId()]))
  const collections = mine.collections.map((c): Collection => ({ ...c, id: ids.get(c.id)!, parent: c.parent ? ids.get(c.parent) ?? top.id : top.id }))
  const items = mine.items.map((i): Item => ({ ...i, id: newId(), collections: [top.id, ...i.collections.flatMap((c) => ids.get(c) ?? [])] }))
  return [top, ...collections].map((value): Change => ({ kind: 'collection', id: value.id, value })).concat(items.map((value) => ({ kind: 'item', id: value.id, value })))
}

/** What a reference is known by, to be the same one: its DOI, else its title and year */
const sameKey = (i: Item) => (i.csl.DOI ? `doi:${fold(i.csl.DOI)}` : `t:${fold(i.csl.title)}|${i.csl.issued?.['date-parts']?.[0]?.[0] ?? ''}`)

/** Merge: a collection with the same name in the same place is the account's one; a reference the account has already (the same DOI,
 *  else the same title and year) isn't added again, but goes into the collections this browser had it in too */
export function merged(theirs: Copy, mine: Copy): Change[] {
  const out: Change[] = [], ids = new Map<string, string>()
  const theirsIn = (parent: string | null) => theirs.collections.filter((c) => c.parent === parent)
  const walk = (parent: string | null, into: string | null) => {
    for (const c of mine.collections.filter((x) => x.parent === parent)) {
      const there = into === null || theirs.collections.some((x) => x.id === into) ? theirsIn(into).find((x) => fold(x.name) === fold(c.name)) : undefined
      const id = there?.id ?? newId()
      ids.set(c.id, id)
      if (!there) out.push({ kind: 'collection', id, value: { ...c, id, parent: into } })
      walk(c.id, id)
    }
  }
  walk(null, null)
  const have = new Map(theirs.items.map((i) => [sameKey(i), i]))
  const at = Date.now()
  for (const i of mine.items) {
    const into = i.collections.flatMap((c) => ids.get(c) ?? [])
    const there = have.get(sameKey(i))
    if (there) {
      const more = into.filter((c) => !there.collections.includes(c))
      if (more.length) out.push({ kind: 'item', id: there.id, value: { ...there, collections: [...there.collections, ...more], modified: at } })
      continue
    }
    const id = theirs.items.some((x) => x.id === i.id) ? newId() : i.id
    out.push({ kind: 'item', id, value: { ...i, id, collections: into } })
  }
  return out
}

// ---------- kept aside (in this browser: corecat's createAside) ----------
export type Aside = AsideOf<Copy>
export const kept = createAside<Copy>({ app: 'bibcat', store: { get: () => read<Aside[]>('meta', ASIDE), set: (l) => write('meta', (tx) => tx.objectStore('meta').put(l, ASIDE)) } })
/** What's kept aside, put in: this browser's as a new collection (as "import"); the account's in place of what's there now (the account's
 *  library as it is saved on the server first). A change of the user's: one undo step, sent as the rest */
export async function useAside(id: string) {
  const a = (await kept.list()).find((x) => x.id === id)
  if (!a) return
  if (a.kind === 'browser') apply(imported(a.doc))
  else {
    if (conn.hub.state.server) await engine.save('put back').catch((e) => console.warn('sync: not saved on the server first:', e))
    apply(changesTo(a.doc))
  }
}
export const sizeOf = (c: Copy) => ({ items: c.items.filter((i) => !i.trashed).length, collections: c.collections.length })

// ---------- files ----------
// The PDFs attached: kept here (IndexedDB, by their SHA-256) and on the server, for the account's other browsers (and the others in a
// shared collection: the plugin lets them have one there). What the server hasn't yet is sent whenever it can be: once the library is in
// step (each time: as the page opens, back from offline, a server reached again), as one's attached, and a while on, again and again,
// until it's there (a little longer each time it fails). How many are still to go, and whether it's failing, is told (useUnsent).
const FILES = '/api/bibcat/files'
const connected = () => !!conn.hub.state.server && !!conn.hub.state.user && engine.status !== 'off'
/** A file from the server, if it has it */
export async function fetchFile(hash: string) {
  if (!connected()) return null
  try {
    const r = await conn.hub.download(`${FILES}/${hash}`)
    return r.status < 300 && r.body instanceof Blob ? r.body : null
  } catch { return null }
}

type Unsent = { n: number; failing: boolean }
let unsent: Unsent = { n: 0, failing: false }
const told = new Set<() => void>()
const tellUnsent = (u: Unsent) => { if (u.n !== unsent.n || u.failing !== unsent.failing) { unsent = u; told.forEach((f) => f()) } }
/** The PDFs kept here that the server hasn't yet, and whether sending them keeps failing */
export const useUnsent = () => useSyncExternalStore((f) => { told.add(f); return () => { told.delete(f) } }, () => unsent)

let sending: Promise<void> | null = null, again = false, tries = 0, retry = 0
/** What the server hasn't of what's kept here, sent (one at a time; asked meanwhile: once more after) */
export function sendFiles(): Promise<void> {
  if (sending) { again = true; return sending }
  sending = (async () => {
    try {
      do {
        again = false
        if (!connected()) return
        const { files } = await conn.api<{ files: { hash: string }[] }>('GET', FILES)
        const there = new Set(files.map((f) => f.hash))
        const wanted = new Set([...libraryStore.get().items.values()].flatMap((i) => i.files.map((f) => f.hash)).filter((h) => !there.has(h)))
        let left = 0, failed = 0
        for (const hash of wanted) {
          const blob = await read<Blob>('files', hash).catch(() => undefined)
          if (!blob) continue // (not here either: another browser of the account's has it, and sends it)
          left++
          try {
            const r = await conn.hub.upload(`${FILES}/${hash}`, blob, { type: 'application/octet-stream' })
            if (r.status < 300) { left--; continue }
            console.warn(`sync: a PDF not sent (${r.status})`)
          } catch (e) { console.warn('sync: a PDF not sent:', e) }
          failed++
        }
        clearTimeout(retry)
        if (failed) {
          // (again a while on, longer each time: 15 s, 30 s, … 5 min)
          tries++
          retry = window.setTimeout(() => void sendFiles(), Math.min(300_000, 15_000 * 2 ** (tries - 1)))
        } else tries = 0
        tellUnsent({ n: left, failing: tries >= 3 })
      } while (again)
    } catch (e) {
      console.warn('sync: the server\'s PDFs not asked:', e)
      clearTimeout(retry)
      retry = window.setTimeout(() => void sendFiles(), 30_000)
    } finally { sending = null }
  })()
  return sending
}
/** One attached here: to the server as soon as it can be (and the rest that wait with it) */
export const sendFile = (_hash: string, _blob: Blob) => void sendFiles()
// (each time the library's in step: as it opens, back from offline or from a server not reached; and every few minutes besides)
engine.on((s) => { if (s === 'synced') void sendFiles() })
if (typeof window !== 'undefined') setInterval(() => void sendFiles(), 5 * 60_000)
