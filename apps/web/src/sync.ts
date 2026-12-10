// With a bibcat server (the page served by one, signed in): the library kept in step between the account's browsers, and the
// PDFs kept there too. Changes made here are sent, each with an id of its own (sent twice, kept once), and the server numbers
// them in the order they come; every browser applies them all in that order, so all end up the same (two changes to the same
// reference: the later wins). What isn't sent yet waits here, kept, and goes once the server can be reached. Now and then a
// whole copy is sent, so that a browser new to the account starts from it rather than from every change there ever was.
// (The protocol is tabcat's: see apps/server/README.md.)
import { useSyncExternalStore } from 'react'
import { apply, libraryStore, onChanges, read, replace, write, type Change, type Collection, type Item } from './library'

type Op = { id: string; body: Change }
type Kept = { account: string; seq: number; copied: number; pending: Op[] }
type Me = { id: number; space?: string; username: string; name?: string }
export type SyncState = { on: false } | { on: true; me: Me; status: 'synced' | 'sending' | 'offline' }

let state: SyncState = { on: false }
const listeners = new Set<() => void>()
const set = (to: SyncState) => { state = to; listeners.forEach((l) => l()) }
export const useSync = () => useSyncExternalStore((l) => { listeners.add(l); return () => void listeners.delete(l) }, () => state)
export const syncing = () => state.on

const COPY_EVERY = 500 // (changes after the last whole copy, before another is sent)
const device = (() => { try { return localStorage.getItem('bibcat:device') ?? (localStorage.setItem('bibcat:device', crypto.randomUUID()), localStorage.getItem('bibcat:device')!) } catch { return crypto.randomUUID() } })()
let kept: Kept = { account: '', seq: 0, copied: 0, pending: [] }
const keep = () => write('meta', (tx) => tx.objectStore('meta').put(kept, 'sync')).catch(console.error)

async function api(path: string, init: RequestInit = {}) {
  const r = await fetch(path, { ...init, credentials: 'same-origin', headers: { ...(init.body && typeof init.body === 'string' && { 'Content-Type': 'application/json' }), ...(kept.account && { 'X-Bibcat-Account': kept.account }), ...init.headers } })
  if (r.status === 401) { location.href = '/login'; throw new Error('signed out') }
  if (!r.ok) throw new Error(`${path}: ${r.status}`)
  return r
}

/** Whether the page is a bibcat server's, signed in: then it's kept in step from now on */
export async function startSync() {
  let me: Me
  // (served by a bibcat server, the page says so; by any other host, there's no server to ask: see the server's app.py)
  if (!document.querySelector('meta[name=bibcat-server]') && !import.meta.env.DEV) return
  try {
    const r = await fetch('/api/me', { credentials: 'same-origin' })
    if (!r.ok || !r.headers.get('content-type')?.includes('json')) return
    me = await r.json()
  } catch {
    return
  }
  const account = String(me.space ?? me.id)
  kept = (await read<Kept>('meta', 'sync').catch(() => undefined)) ?? kept
  set({ on: true, me, status: 'sending' })
  if (kept.account !== account) {
    // (another account's library, or none: what's here is this account's only if it's new to the server)
    const there = await (await api('/api/sync/state')).json() as { snapshot: { seq: number; body: Copy } | null; ops: Served[]; head: number }
    const mine = libraryStore.get(), fresh = !kept.account // (made here before this browser was ever signed in)
    kept = { account, seq: 0, copied: 0, pending: [] }
    if (!there.snapshot && !there.ops.length && fresh && (mine.items.size || mine.collections.size)) {
      await api('/api/sync/snapshot', { method: 'PUT', body: JSON.stringify({ seq: 0, first: true, body: copy() }) }).catch(console.error)
    } else take(there)
    void keep()
  }
  onChanges((changes) => {
    kept.pending.push(...changes.map((body) => ({ id: crypto.randomUUID(), body })))
    void keep()
    later()
  })
  await pull().catch(console.error)
  void push()
  void sendFiles()
  listen()
  setInterval(() => void pull().catch(() => {}), 60_000)
  window.addEventListener('online', () => { void pull().catch(() => {}); void push() })
}

type Copy = { items: Item[]; collections: Collection[] }
type Served = { seq: number; id: string; body: Change }
const copy = (): Copy => ({ items: [...libraryStore.get().items.values()], collections: [...libraryStore.get().collections.values()] })
/** A whole copy and the changes after it, in place of what's here (with what's not sent yet over it) */
function take(there: { snapshot: { seq: number; body: Copy } | null; ops: Served[]; head: number }) {
  replace(there.snapshot?.body.items ?? [], there.snapshot?.body.collections ?? [])
  kept.seq = kept.copied = there.snapshot?.seq ?? 0
  settle(there.ops)
}
/** Changes from the server, in their order; what this browser hasn't sent yet stays over them */
function settle(ops: Served[]) {
  if (!ops.length) return
  const mine = new Set(kept.pending.map((o) => o.id)), theirs = ops.filter((o) => !mine.has(o.id))
  apply([...theirs.map((o) => o.body), ...kept.pending.map((o) => o.body)], 'elsewhere')
  kept.seq = Math.max(kept.seq, ops.at(-1)!.seq)
  void keep()
}

let pulling: Promise<void> | null = null
function pull() {
  pulling ??= (async () => {
    try {
      for (;;) {
        const got = await (await api(`/api/sync/ops?after=${kept.seq}`)).json() as { ops?: Served[]; reload?: boolean; more?: boolean }
        if (got.reload) { take(await (await api('/api/sync/state')).json()); void keep(); break }
        settle(got.ops ?? [])
        if (!got.more) break
      }
      if (state.on) set({ ...state, status: kept.pending.length ? 'sending' : 'synced' })
      await copyNow()
    } catch (e) {
      if (state.on) set({ ...state, status: 'offline' })
      throw e
    } finally {
      pulling = null
    }
  })()
  return pulling
}

let timer = 0
const later = () => { clearTimeout(timer); timer = window.setTimeout(() => void push(), 400) }
let pushing = false
async function push() {
  if (pushing || !kept.pending.length || !state.on) return
  pushing = true
  set({ ...state, status: 'sending' })
  try {
    const going = kept.pending.slice(0, 500)
    const { acked } = await (await api('/api/sync/ops', { method: 'POST', body: JSON.stringify({ device, ops: going }) })).json() as { acked: { id: string }[] }
    const sent = new Set(acked.map((a) => a.id))
    kept.pending = kept.pending.filter((o) => !sent.has(o.id))
    void keep()
    await pull()
  } catch (e) {
    console.warn(e)
    set({ ...state, status: 'offline' })
    window.setTimeout(() => void push(), 15_000)
  } finally {
    pushing = false
  }
  if (kept.pending.length) later()
}

/** A whole copy, once enough has changed since the last (and nothing of this browser's is waiting) */
async function copyNow() {
  if (kept.pending.length || kept.seq - kept.copied < COPY_EVERY) return
  await api('/api/sync/snapshot', { method: 'PUT', body: JSON.stringify({ seq: kept.seq, body: copy() }) })
  kept.copied = kept.seq
  void keep()
}

/** Told at once when the account's data moves on (server-sent events) */
function listen() {
  const events = new EventSource('/api/live')
  events.addEventListener('head', (e) => {
    const { head } = JSON.parse((e as MessageEvent<string>).data) as { head: number }
    if (head > kept.seq) void pull().catch(() => {})
  })
  events.addEventListener('gone', () => { location.href = '/login' })
}

// ---- files
/** A file from the server, if it has it */
export async function fetchFile(hash: string) {
  if (!state.on) return null
  try { return await (await api(`/api/files/${hash}`)).blob() } catch { return null }
}
/** One kept here: to the server too */
export async function sendFile(hash: string, blob: Blob) {
  if (!state.on) return
  await api(`/api/files/${hash}`, { method: 'PUT', body: blob, headers: { 'Content-Type': 'application/octet-stream' } }).catch(console.warn)
}
/** Those of the library kept here that the server hasn't yet (made while it couldn't be reached, say) */
async function sendFiles() {
  try {
    const { files } = await (await api('/api/files')).json() as { files: { hash: string }[] }
    const there = new Set(files.map((f) => f.hash))
    for (const item of libraryStore.get().items.values()) for (const f of item.files) {
      if (there.has(f.hash)) continue
      const blob = await read<Blob>('files', f.hash).catch(() => undefined)
      if (blob) { await sendFile(f.hash, blob); there.add(f.hash) }
    }
  } catch (e) {
    console.warn(e)
  }
}
