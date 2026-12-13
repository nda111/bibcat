// The server, through the hub (hubcat.ghyeok.com's hidden iframe: @corecat/client): whether this browser is connected, to which server
// and as whom, why the server can't be reached (`problem`), how the data's sync is going (sync.ts sets it), and asking the server (this
// app's own /api/bibcat/... and GET /api/core/me only: the hub refuses the rest). Each bibcat page open here has its own iframe.
//
// The hub's address is corecat's to say (@corecat/client's hubOrigin): hubcat.ghyeok.com at *.ghyeok.com; at a server's own site, the
// hub its /_corecat/site.json names (read as the page runs, nothing built in); elsewhere none ("web only"). Only on this computer
// (localhost, *.localhost: a test or development build) another may be given, in localStorage 'bibcat:hub' (the tests' own hub, see
// tests/hub_server.py).
import { useSyncExternalStore } from 'react'
import { HUB, hub, HubError, type HubState, type Reason } from '@corecat/client'
import { hubOrigin as siteHub } from '@corecat/client/site'
import type { SyncStatus } from '@corecat/client/sync'

export type Me = { id: number; username: string; name: string; avatar: string | null; color?: string; admin?: boolean; space?: string }
/** What the page shows of the connection. `loaded`: the hub was looked for (it may not have come: `hub.hub` false, "web only").
 *  `sync`: the data's ('waiting': connected, this browser's data not yet put with the account's (the first-connect question)) */
export type Conn = { loaded: boolean; hub: HubState; me: Me | null; sync: SyncStatus | 'waiting' }

const local = () => ['localhost', '127.0.0.1'].includes(location.hostname) || location.hostname.endsWith('.localhost')
/** The hub given for trying things out on this computer (localStorage 'bibcat:hub'), or null */
function triedHub() {
  if (!local()) return null
  try { const h = localStorage.getItem('bibcat:hub'); return h ? new URL(h).origin : null } catch { return null }
}
/** The hub for this page (null: none, "web only"), asked once */
let hubAt: Promise<string | null> | null = null
// (at localhost itself, nothing: no server's own site is there. A server's own site tried on this computer is at <name>.<anything>.localhost)
export const hubOrigin = () => (hubAt ??= (async () => triedHub() ?? (['localhost', '127.0.0.1'].includes(location.hostname) ? null : await siteHub().catch(() => null)))())
let hubKnown: string | null = null

let conn: Conn = { loaded: false, hub: hub.state, me: null, sync: 'off' }
const listeners = new Set<() => void>()
function set(patch: Partial<Conn>) {
  conn = { ...conn, ...patch }
  for (const l of listeners) l()
}
export const state = () => conn
export const onConn = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn) } }
export const useConn = () => useSyncExternalStore(onConn, state)
export const setSyncStatus = (sync: Conn['sync']) => { if (conn.sync !== sync) set({ sync }) }

/** An answer the server gave that isn't a yes (its status), or the hub's reason it couldn't ask (HubError) */
export class ApiError extends Error { constructor(public status: number, message: string) { super(message) } }

/** This app's API on the server (and GET /api/core/me), its answer's body; ApiError (status) or HubError (reason) if not */
export async function api<T = unknown>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await hub.api(method, path, body)
  if (r.status >= 400) throw new ApiError(r.status, `${method} ${path}: ${r.status}`)
  return r.body as T
}

let meFor = 0
async function lookMeUp() {
  const id = conn.hub.user?.id ?? 0
  if (!conn.hub.server || !id) { meFor = 0; if (conn.me) set({ me: null }); return }
  if (meFor === id && conn.me) return
  meFor = id
  try {
    const me = await api<Me>('GET', '/api/core/me')
    if (meFor === id) set({ me })
  } catch { if (meFor === id) meFor = 0 } // (tried again at the next change)
}

let started: Promise<Conn> | null = null
/** The hub's iframe put in (once), and followed from then on */
export function startHub(): Promise<Conn> {
  started ??= (async () => {
    hubKnown = await hubOrigin()
    if (!hubKnown) { set({ loaded: true }); return conn }
    hub.on('change', (s) => { set({ hub: s }); void lookMeUp() })
    const s = await hub.ready({ hub: hubKnown, wait: 8000 }).catch(() => hub.state)
    set({ loaded: true, hub: s })
    await lookMeUp()
    return conn
  })()
  return started
}

/** To the hub's /connect (the server's address is given there), and back to this page once connected */
export const connect = () => { sessionStorage.setItem(CONNECTING, '1'); hub.connect(location.href) }
/** Set as this tab goes to the hub to connect: the page it comes back to waits for the account's data (sync.ts) */
export const CONNECTING = 'bibcat:connecting'
/** The hub's own page for the connection: disconnecting, or another account (for every app at once) */
export const manageUrl = () => `${hubKnown ?? HUB}/account/`
/** The hub's address as a person reads it (hubcat.ghyeok.com, or a server's own site's) */
export const hubName = () => new URL(hubKnown ?? HUB).host

/** Why it failed, for a person: the hub's reason (HubError), the server's answer (ApiError) */
export function reasonOf(e: unknown): Reason | 'server' {
  if (e instanceof HubError) return e.reason ?? 'unreachable'
  return 'server'
}

/** The account's photo, as an address this page can show (fetched through the hub); null: none */
const photos = new Map<string, Promise<string | null>>()
export function photo(me: Me | null): Promise<string | null> {
  if (!me?.avatar) return Promise.resolve(null)
  if (!photos.has(me.avatar)) photos.set(me.avatar, hub.download(me.avatar).then((r) => (r.status < 300 && r.body instanceof Blob ? URL.createObjectURL(r.body) : null), () => null))
  return photos.get(me.avatar)!
}

export { hub, HubError }

/** Connected: whose library this is, and on which server, as a person reads them (null: this browser's own) */
export function useAccountWhere() {
  const c = useConn()
  if (!c.hub.server || !c.hub.user) return null
  let host = c.hub.server
  try { host = new URL(c.hub.server).host } catch { /* as it is */ }
  return { name: c.me?.name || c.me?.username || c.hub.user.name || c.hub.user.username, host }
}
