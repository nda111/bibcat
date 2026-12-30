// The library kept the same in each of the account's browsers, through the server (the hub: hub.ts), by @corecat/client's sync engine
// (createSync, which began as bibcat 0.1's own): each change made here (library.ts's `changes`: a whole reference or collection put, or
// one taken away) is sent, and the others' are applied here in the server's order. Each bibcat page open here keeps its own engine.
// The PDFs attached are files of the person's on the server, which the references point at (see `files`, below).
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
import { forgetRecentCommands } from '@corecat/ui/ask'
import { createAside, type Aside as AsideOf } from '@corecat/client/aside'
import { apply, clearHere, libraryStore, newId, onChanges, fileOf, followFiles, read, serverStep, setGuard, setServerSteps, write, type Attachment, type Change, type Collection, type Item } from './library'
import { createFiles, type Node } from '@corecat/client/files'
import { toast } from 'sonner'
import { flat, guard, loadRoots, personal, roleOf, route, streams } from './shares'
import * as conn from './hub'
import { currentLang, t } from './i18n'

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
    clear: async (account?: string) => { await putAside(account ?? engine.kept.account); await clearHere(); forgetFiles(); forgetRecentCommands(); for (const a of await kept.list()) if (a.kind === 'account') await kept.drop(a.id) },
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
onChanges((changes, _before, from) => {
  // (an attachment back by an undo, in a shared collection: used again, said by this account itself, as the collection's data can't)
  if (from === 'history' && connected()) for (const c of changes) if (c.kind === 'item' && c.value?.share) for (const f of c.value.files) if (f.node) void files.use(f.node, c.id, String(c.value.csl.title ?? '')).catch(() => {})
})
onChanges((changes, before, from) => route(changes, before, from, (mine) => { if (engine.kept.account || engine.status !== 'off') engine.change(...mine) }))

/** The shares, once the account's own data is in step (corecat's createShareStreams), and no sooner: another account's still being here,
 *  its clearing would take theirs too. So not when the server didn't answer: the engine tries again, and says as it's in step. */
let sharesOf = ''
function followShares() {
  const account = engine.kept.account
  if (!account || (streams.running && sharesOf === account)) return
  sharesOf = account
  void streams.start().catch((e) => { sharesOf = ''; console.warn('shares: not started:', e) })
}
engine.on((s) => { if (s === 'synced') followShares() })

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
    if (s.server && s.user && engine.status === 'off') void engine.start().then(() => { if (engine.status === 'sending' || engine.status === 'synced') { void sendFiles(); followShares() } })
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
// What's attached is the person's own file, in their files on the server (corecat's one drive: dbcat shows them), and a reference only
// points at it, by its node. So it's followed: renamed there, or a new version of it (saved in pdfcat, say), and the reference has that;
// in the trash, that's said (useDrive), with Restore; gone for good, it's taken off. The server tells how each is, and tells the storage
// where each is used, from the library as it has it (the plugin's settle), each time the library's in step, and as a file changes there.
//
// Each is kept in this browser too (IndexedDB, by its SHA-256), to open with no server. What's attached with none, or comes with many
// (PDFs dropped, the extension's), is sent whenever it can be, to AppData/bibcat/PDFs: again and again (a little longer each time it
// fails) until it's there. How many are still to go, and whether it's failing, is told (useUnsent).
//
// A server not updated yet (hubcat 1.4, bibcat-server 2.0) has no such files: there the PDFs go on being kept the 2.0 way, under their
// SHA-256 (/api/bibcat/files/<hash>), nothing's asked as one is attached, and what's dbcat's isn't offered (useStorage). Asked again as
// the library's next in step, so a server updated with this page open is noticed: its plugin has put those files in the storage by then,
// and tells which each is (settle), so none is sent again.
const FILES = '/api/bibcat/files'
export const files = createFiles('bibcat')
export const DEFAULT_FOLDER = ['AppData', 'bibcat', 'PDFs']
export const connected = () => !!conn.hub.state.server && !!conn.hub.state.user && engine.status !== 'off'

// ---- whether the server has the storage (null: not known: not asked yet, not reached, starting, or bibcat turned off there for now)
let storage: boolean | null = null, storageOf = '', askingStorage: Promise<boolean | null> | null = null
const storageTold = new Set<() => void>()
const setStorage = (now: boolean | null) => { if (now !== storage) { storage = now; storageTold.forEach((f) => f()) } }
export const useStorage = () => useSyncExternalStore((f) => { storageTold.add(f); return () => void storageTold.delete(f) }, () => storage)
/** Asked till it has it. Only a plain answer is one: no such API, from a server whose bibcat does answer for its files the 2.0 way. */
export function hasStorage(): Promise<boolean | null> {
  const whose = `${conn.hub.state.server} ${conn.hub.state.user?.id}`
  if (whose !== storageOf) { storageOf = whose; askingStorage = null; setStorage(null) }
  if (storage || !connected()) return Promise.resolve(storage)
  if (askingStorage) return askingStorage
  return (askingStorage = (async () => {
    const status = (path: string) => conn.hub.api('GET', path).then((r) => r.status, () => 0)
    const s = await status('/api/bibcat/store/spaces')
    const now = s === 200 ? true : s === 404 && await status(FILES) === 200 ? false : null
    if (storageOf !== whose) return null // (another account's meanwhile)
    askingStorage = null
    // (not reached this time: as it was known to be)
    if (now !== null) setStorage(now)
    return now
  })())
}
/** On the server already, though with no node: those kept the 2.0 way (on one without the storage), and another member's */
let there = new Set<string>(), theirs = new Set<string>(), round = 0
/** The account's files are no longer this browser's to follow */
function forgetFiles() { drive = new Map(); there = new Set(); theirs = new Set(); round++; tellUnsent({ n: 0, failing: false, sure: false }) }

/** (`goes`: in the trash, when it's deleted for good, in seconds; an older server doesn't say) */
export type DriveState = { state: 'ok' | 'trash'; goes?: number }
let drive: ReadonlyMap<string, DriveState> = new Map(), driveSeen = 0
const driveTold = new Set<() => void>()
/** The account's own files attached here, by node, and whether each is in the trash (one that isn't in it: another member's, or not known) */
export const useDrive = () => useSyncExternalStore((f) => { driveTold.add(f); return () => void driveTold.delete(f) }, () => drive)
/** Counts the times the server said how they are */
export const useDriveSeen = () => useSyncExternalStore((f) => { driveTold.add(f); return () => void driveTold.delete(f) }, () => driveSeen)

type Settled = { files: Record<string, { node: string; state: 'ok' | 'trash' | 'gone'; goes?: number; hash?: string | null; size?: number; name?: string | null }>; nodes: Record<string, string> }
const editable = (i: Item) => !i.share || roleOf(i.share) !== 'viewer'
/** How each attached file is now, asked of the server, and followed */
async function settle() {
  const now = await conn.api<Settled>('POST', `${FILES}/settle`).catch((e) => { if (e instanceof conn.ApiError && e.status === 404) setStorage(null); throw e }) // (no longer there: asked anew)
  let gone = 0
  followFiles((f, i) => {
    if (!editable(i)) return f
    const node = f.node ?? now.nodes[f.hash], as = node ? now.files[node] : undefined
    if (!as) return f
    if (as.state === 'gone') { gone++; return null }
    const next: Attachment = { hash: as.hash ?? f.hash, name: as.name ?? f.name, size: as.size ?? f.size, node: as.node, ...(f.linked && { linked: true as const }) }
    return next.hash === f.hash && next.name === f.name && next.size === f.size && next.node === f.node ? f : next
  })
  drive = new Map(Object.values(now.files).flatMap((x) => x.state === 'gone' ? [] : [[x.node, { state: x.state, goes: x.goes }] as const]))
  driveSeen++
  driveTold.forEach((f) => f())
  if (gone) toast(t('filesGone', { n: String(gone) }))
}

/** A file from the server, if it has it: by its node, or by its hash (the plugin's: 2.0's, and those of a shared collection's others) */
async function fetchFile(a: Attachment) {
  if (!connected()) return null
  if (a.node) { try { return await files.read(a.node) } catch { /* another member's, say: by its hash, then */ } }
  try {
    const r = await conn.hub.download(`${FILES}/${a.hash}`)
    return r.status < 300 && r.body instanceof Blob ? r.body : null
  } catch { return null }
}
/** An attached file, as it is now (a newer version on the server: that one), from here or from there */
export async function fileFor(a: Attachment) {
  if (a.node && connected()) {
    const now = await files.get(a.node).catch(() => null)
    if (now?.sha256 && now.sha256 !== a.hash) { a = { ...a, hash: now.sha256, size: now.size ?? a.size }; void sendFiles() }
  }
  return fileOf(a, fetchFile)
}
/** Whether another member's file can be read here: 'trash', its owner put it in the trash */
export const stateOf = async (hash: string) => connected() ? (await conn.api<{ state: 'ok' | 'trash' | 'none' }>('GET', `${FILES}/${hash}/state`)).state : 'none'

/** What a person reads in dbcat: the reference's title, as the server names those it puts there */
const nameFor = (title: string, a: Attachment) => {
  const ext = /\.[^.\s]{1,7}$/.exec(a.name)?.[0] ?? '.pdf', clean = (x: string) => x.replace(/[\\/\x00-\x1f]+/g, ' ').trim().slice(0, 150).trim()
  return `${clean(title) || clean(a.name.slice(0, a.name.length - (a.name.endsWith(ext) ? ext.length : 0))) || a.hash.slice(0, 12)}${ext}`
}
/** AppData/bibcat/PDFs, made as far as it isn't there (looked for each time: the person may have moved it) */
async function defaultFolder() {
  let at = (await files.spaces()).find((s) => s.space === 'files')!.root.id
  for (const name of DEFAULT_FOLDER) {
    const there = (await files.list(at, { limit: 2000 })).nodes.find((n) => n.kind === 'folder' && !n.name_locked && n.name.toLowerCase() === name.toLowerCase())
    at = (there ?? await files.mkdir(name, { parent: at })).id
  }
  return at
}

// The account's data leaves this browser (signed out, or another account's comes): the files attached here that its server hasn't yet are
// kept, as its changes not sent are, under its id, for it alone: put back, and sent, as it's signed in here again
type UnsentFile = { hash: string; blob: Blob }
const asideOf = (account: string) => `unsent files ${account}`
async function putAside(account: string | null | undefined) {
  if (!account) return
  const out: UnsentFile[] = (await read<UnsentFile[]>('meta', asideOf(account)).catch(() => undefined)) ?? []
  for (const i of libraryStore.get().items.values()) for (const f of i.files) {
    if ((f.node && storage !== false) || there.has(f.hash) || !editable(i) || out.some((x) => x.hash === f.hash)) continue
    const blob = await read<Blob>('files', f.hash).catch(() => undefined)
    if (blob) out.push({ hash: f.hash, blob })
  }
  if (out.length) await write('meta', (tx) => tx.objectStore('meta').put(out, asideOf(account)))
}
async function putBack(account: string | null | undefined) {
  const kept = account ? await read<UnsentFile[]>('meta', asideOf(account)).catch(() => undefined) : undefined
  if (!account || !kept) return
  await write(['files', 'meta'], (tx) => { for (const x of kept) tx.objectStore('files').put(x.blob, x.hash); tx.objectStore('meta').delete(asideOf(account)) })
}

/** `sure`: the server's been asked since, and has all there is here */
type Unsent = { n: number; failing: boolean; sure: boolean }
let unsent: Unsent = { n: 0, failing: false, sure: false }
const told = new Set<() => void>()
const tellUnsent = (u: Unsent) => { if (u.n !== unsent.n || u.failing !== unsent.failing || u.sure !== unsent.sure) { unsent = u; told.forEach((f) => f()) } }
/** The PDFs kept here that the server hasn't yet, and whether sending them keeps failing */
export const useUnsent = () => useSyncExternalStore((f) => { told.add(f); return () => { told.delete(f) } }, () => unsent)

type Waiting = { a: Attachment; title: string; shared: boolean; blob: Blob }
/** What's attached and kept here that the server isn't known to have, by hash. (Not here either: another browser of the account's has it,
 *  and sends it) */
async function waiting() {
  const out = new Map<string, Waiting>()
  for (const i of [...libraryStore.get().items.values()]) if (editable(i)) for (const a of i.files) {
    if ((a.node && storage !== false) || there.has(a.hash) || theirs.has(a.hash) || out.has(a.hash)) continue
    const blob = await read<Blob>('files', a.hash).catch(() => undefined)
    if (blob) out.set(a.hash, { a, title: String(i.csl.title ?? ''), shared: !!i.share, blob })
  }
  return out
}

let sending: Promise<void> | null = null, again = false, tries = 0, retry = 0
/** What the server hasn't of what's kept here, sent (one at a time; asked meanwhile: once more after) */
export function sendFiles(): Promise<void> {
  if (sending) { again = true; return sending }
  const begun = round
  sending = (async () => {
    try {
      do {
        again = false
        if (!connected()) return
        const mine = round
        await putBack(engine.kept.account)
        if (unsent.sure && (await waiting()).size) tellUnsent({ ...unsent, sure: false })
        const has = await hasStorage()
        if (has === null) throw new Error('whether it has the storage, not known')
        if (has) { there = new Set(); await settle() }
        else {
          const { files: kept } = await conn.api<{ files: { hash: string }[] }>('GET', FILES)
          if (mine !== round) return
          there = new Set(kept.map((f) => f.hash))
        }
        let failed = 0, folder = ''
        for (const [hash, { a, title, shared, blob }] of await waiting()) {
          if (mine !== round || !connected()) return
          if (placing.has(hash)) continue
          try {
            if (!has) {
              const r = await conn.hub.upload(`${FILES}/${hash}`, blob, { type: 'application/octet-stream' })
              if (r.status >= 300) throw new conn.ApiError(r.status, `PUT ${FILES}: ${r.status}`)
              if (mine !== round) return
              there.add(hash)
              continue
            }
            // (in a shared collection: another member's, perhaps, that this browser has read: theirs, not to be put in this account's files)
            if (shared && await stateOf(hash) !== 'none') { theirs.add(hash); continue }
            folder ||= await defaultFolder()
            // (the same file there already, wherever it is, not in the trash: that one, none made. An older server makes one)
            placed(hash, await files.upload(blob, { parent: folder, name: nameFor(title, a), type: blob.type || 'application/pdf', join: true }))
            again = true // (where it's used, told)
            continue
          } catch (e) { console.warn('sync: a PDF not sent:', e) }
          failed++
        }
        if (mine !== round) return
        clearTimeout(retry)
        if (failed) {
          // (again a while on, longer each time: 15 s, 30 s, … 5 min)
          tries++
          retry = window.setTimeout(() => void sendFiles(), Math.min(300_000, 15_000 * 2 ** (tries - 1)))
        } else tries = 0
        const left = (await waiting()).size
        tellUnsent({ n: left, failing: tries >= 3, sure: !left })
      } while (again)
    } catch (e) {
      console.warn('sync: the server\'s PDFs not asked:', e)
      clearTimeout(retry)
      tries++
      retry = window.setTimeout(() => void sendFiles(), 30_000)
      const left = (await waiting().catch(() => new Map())).size
      tellUnsent({ n: tries >= 3 ? left : Math.min(unsent.n, left), failing: tries >= 3 && left > 0, sure: !left })
    } finally {
      sending = null
      if (begun !== round && connected()) void sendFiles() // (another account's come meanwhile: its own, from the start)
    }
  })()
  return sending
}
/** Being put where the person said, just now: not sent to the usual folder meanwhile */
export const placing = new Set<string>()
/** One kept here by this hash is this file on the server */
export const placed = (hash: string, n: Node & { joined?: boolean }) => followFiles((f) => f.hash === hash && !f.node ? { hash: n.sha256 ?? hash, name: n.name_locked ? f.name : n.name, size: n.size ?? f.size, node: n.id, ...(n.joined && { linked: true as const }) } : f)
// (each time the library's in step: as it opens, back from offline or from a server not reached; and every few minutes besides)
engine.on((s) => { if (s === 'synced') void sendFiles() })
if (typeof window !== 'undefined') {
  setInterval(() => void sendFiles(), 5 * 60_000)
  // (a file changed there, in dbcat or another app: how those attached are now. Only where one's used, or opened: not this)
  let soon = 0
  const ask = () => { clearTimeout(soon); soon = window.setTimeout(() => void sendFiles(), 400) }
  // (one attached in another browser, come here: how its file is)
  onChanges((changes) => { if (connected() && changes.some((c) => c.kind === 'item' && c.value?.files.some((f) => f.node && !drive.has(f.node)))) ask() })
  conn.hub.on('server', (kind, data) => {
    const d = data as { recent?: boolean; uses?: boolean } | undefined
    if (kind === 'files' && !d?.recent && !d?.uses) ask()
    // (a step of bibcat's the server made, undid or redid: as one entry on Undo)
    const s = data as { app?: string; id?: unknown; state?: unknown } | undefined
    if (kind === 'step' && s?.app === 'bibcat' && typeof s.id === 'string' && (s.state === 'done' || s.state === 'undone')) serverStep(s.id, s.state)
  })
  setServerSteps(async (id, direction) => {
    try {
      const r = await conn.hub.api('POST', `/api/bibcat/_steps/${encodeURIComponent(id)}/${direction}`)
      if (r.status === 409) return true // (done already, in another tab or askcat's box: the bus tells how it is)
      if (r.status >= 400) { toast.error(t(r.status === 404 ? 'stepGone' : 'stepFailed')); return false }
      const left = (r.body as { skipped?: unknown[] } | undefined)?.skipped?.length ?? 0
      if (left) toast.info(t('stepLeft', { n: String(left) }))
      return true
    } catch { toast.error(t('stepFailed')); return false }
  })
}
