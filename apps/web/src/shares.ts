// Shared collections (as tabcat's shared workspaces: corecat's sharing, @corecat/client/share): a collection shared is a bundle of its own,
// its share's data, kept the same in each member's browser by an engine of its own (corecat's createShareStreams) beside the account's.
// Who owns what, the account's stub for each shared root, and where each change goes are corecat's flatShares (made from this file's
// first form); what stays bibcat's is what may move between bundles (`guard`):
//
// A reference belongs to one bundle: the account's own or a share's. Filed in collections of another as well (put in a shared collection
// from one's own, say), it's copied there: each bundle has its own. One filed nowhere any more, in a share, comes back to the account's
// own (taken out of the shared collection: it's the account's again, no longer the others'). Collections don't move between bundles.
// Shared, a collection's references come with it: those filed only there go, those filed elsewhere too are copied (corecat: the share's
// data as it starts). A viewer changes nothing in a share's bundle.
import { hub } from '@corecat/client'
import { createShareLive, createShareStreams, flatShares, shareApi, type FlatFrom, type Role, type ShareRef } from '@corecat/client/share'
import type { Applied, Kept } from '@corecat/client/sync'
import { toast } from 'sonner'
import { apply, isId, libraryStore, newId, read, write, type Change, type Collection, type From, type Item } from './library'
import { t } from './i18n'

export type Copy = { items: Item[]; collections: Collection[] }
type Thing = Item | Collection

export const api = shareApi('bibcat', (m, p, b, h) => hub.api(m, p, b, h))
/** The account's shares and mailbox, as this page shows them */
export const live = createShareLive(api)

const strip = <T extends Thing>(x: T): T => { const { share: _s, stub: _p, refused: _r, ...own } = x as T & { stub?: boolean; refused?: boolean }; return own as T }
const stubOf = (c: Collection, sid: string): Collection => ({ id: c.id, name: c.name, parent: c.parent, added: c.added, ...(c.rank !== undefined && { rank: c.rank }), share: sid, stub: true })

/** A share's changes, as they're taken in: each with the id it came under. In a collection someone else shares, a reference whose id isn't
 *  one is set aside (Library.refused), and the person's told how many there are */
function takenIn(changes: Change[]): Change[] {
  const odd = new Map<string, Set<string>>()
  const out = changes.map((c): Change => {
    if (!c.value) return c
    if (c.value.id !== c.id) c = { ...c, value: { ...c.value, id: c.id } } as Change
    const sid = c.value!.share
    if (c.kind !== 'item' || isId(c.id) || !sid || roleOf(sid) === 'owner') return c
    odd.set(sid, (odd.get(sid) ?? new Set()).add(c.id))
    return { ...c, value: { ...c.value!, refused: true } }
  })
  const there = [...libraryStore.get().refused.values()]
  for (const [sid, ids] of odd) {
    const had = there.filter((i) => i.share === sid).map((i) => i.id), all = new Set([...had, ...ids])
    if (all.size > had.length) setTimeout(() => toast.warning(t('shareOdd', { n: String(all.size), name: nameOfShare(sid) }), { id: `odd:${sid}`, duration: 15_000 }))
  }
  return out
}
const nameOfShare = (sid: string) => libraryStore.get().collections.get(flat.rootOf(sid) ?? '')?.name ?? ''

export const flat = flatShares<Thing>({
  lists: { item: 'items', collection: 'collections' },
  rootKind: 'collection',
  // (those refused too: they're the share's still, in a copy of it sent from here)
  all: (kind) => { const l = libraryStore.get(); return kind === 'item' ? (l.refused.size ? [...l.items.values(), ...l.refused.values()] : l.items.values()) : l.collections.values() },
  find: (kind, id) => { const l = libraryStore.get(); return kind === 'item' ? l.items.get(id) ?? l.refused.get(id) : l.collections.get(id) },
  stubs: () => libraryStore.get().stubs.values(),
  // (from an engine: as from elsewhere; from the list of shares (a stub put in, a share let go): sharing's own, sent to the account's only)
  apply: (changes, from: FlatFrom, how?: Applied) => apply(from === 'share' ? takenIn(changes as Change[]) : changes as Change[], from === 'list' ? 'share' : 'elsewhere', how),
  id: (e) => e.id,
  share: (e) => e.share || undefined,
  mark: (e, sid) => (sid ? { ...strip(e), share: sid } : strip(e)),
  isStub: (e) => !!(e as Collection).stub,
  stub: (root, sid) => stubOf(root as Collection, sid),
  newStub: (id, sid) => ({ id, name: '', parent: null, added: Date.now(), share: sid, stub: true }),
  asRoot: (root) => { const r = { ...(root as Collection), parent: null }; delete r.rank; return r },
  place: (root, where) => {
    const w = where as Collection | undefined, r: Collection = { ...(root as Collection), parent: w?.parent ?? null }
    if (w?.rank !== undefined) r.rank = w.rank; else delete r.rank
    return r
  },
})
export const isRoot = (c: Collection | null | undefined) => flat.isRoot(c)
/** The account's own part (shared collections: a stub each) */
export const personal = () => flat.personal() as unknown as Copy
/** Each share's root, as the account knew it last (the list kept), before the list is asked again */
export async function loadRoots() {
  const l = await read<{ account: string; refs: ShareRef[] }>('meta', 'shares:list').catch(() => undefined)
  for (const r of l?.refs ?? []) flat.roots.set(r.id, r.root)
}

/** What the account may do in share `sid` (as the page last heard; the sync's list else) */
export function roleOf(sid: string | undefined): Role | null {
  if (!sid) return null
  return live.get().rows.find((r) => r.id === sid)?.role ?? streams.refs.get(sid)?.role ?? null
}
/** One shared with this account by someone else (it may only be left) */
export const received = (c: Collection | null | undefined) => isRoot(c) && roleOf(c!.share) !== null && roleOf(c!.share) !== 'owner'
/** The shared collection a reference is in (its share's root), if it's in one */
export function sharedIn(i: Item): Collection | undefined {
  const root = i.share ? flat.rootOf(i.share) : undefined
  return root ? libraryStore.get().collections.get(root) : undefined
}

// ---------- the engines ----------
const keepOf = (sid: string) => ({
  load: () => read<Kept<Change>>('meta', `share:${sid}:kept`),
  save: (k: Kept<Change>) => write('meta', (tx) => tx.objectStore('meta').put(k, `share:${sid}:kept`)),
  drop: () => write('meta', (tx) => tx.objectStore('meta').delete(`share:${sid}:kept`)),
})
/**
 * A share's part of the library, for its engine. A collection this account shared in another browser: the share's data may come before the
 * account's own says it went there, and corecat's flat.ts leaves out what's still the account's own here; so nothing of it showed till the
 * page was loaded again. What's the account's own and comes as such a share's is the share's from then on. (Only its own shares': in one
 * someone else shares, an id that's one of the account's own changes nothing of it)
 */
function localOf(ref: ShareRef) {
  const local = flat.shareLocal(ref)
  const claim = (came: { kind: string; id: string }[]) => {
    if (ref.role !== 'owner') return
    const { items, collections } = libraryStore.get()
    const own = came.flatMap(({ kind, id }): Change[] => {
      const here = kind === 'item' ? items.get(id) : collections.get(id)
      return here && !here.share ? [{ kind, id, value: { ...here, share: ref.id } } as Change] : []
    })
    if (own.length) apply(own, 'elsewhere', { catchingUp: true })
  }
  return {
    ...local,
    apply: (changes: Parameters<typeof local.apply>[0], how?: Applied) => { claim(changes.filter((c) => c.value)); local.apply(changes, how) },
    replace: (copy: Parameters<typeof local.replace>[0], how?: Applied) => {
      const c = copy as unknown as Copy | null
      claim([...(c?.collections ?? []).map((x) => ({ kind: 'collection', id: x.id })), ...(c?.items ?? []).map((x) => ({ kind: 'item', id: x.id }))])
      local.replace(copy, how)
    },
  }
}
export const streams = createShareStreams<Copy, Change>({
  app: 'bibcat',
  local: (ref) => localOf(ref) as never,
  keep: keepOf,
  list: {
    load: () => read<{ account: string; refs: ShareRef[] }>('meta', 'shares:list'),
    save: (v) => write('meta', (tx) => tx.objectStore('meta').put(v, 'shares:list')),
  },
  onList: (refs, change) => flat.onList(refs, change),
  onRefused: () => toast(t('shareRefused')),
})

/** Where a change made here goes: the account's own engine, or a share's (corecat's route). Sharing's own ('share': a collection shared,
 *  left, a stub put in) goes to the account's only: the share has it already, or isn't this account's any more */
export function route(changes: Change[], before: (Item | Collection | null)[], from: From | undefined, own: (c: Change[]) => void) {
  const was = new Map(changes.map((c, k) => [c.id, (before[k] as Collection | null)?.name]))
  const { account, shares } = flat.route(changes, before, (sid, root) => {
    const name = (root as Collection).name
    // (the root renamed here: the server told, for mail about it to name it so)
    if (from !== 'share' && was.get(root.id) !== undefined && was.get(root.id) !== name) void api.about(sid, { name }).catch(() => {})
  })
  if (account.length) own(account as Change[])
  if (from === 'share') return
  for (const [sid, cs] of shares) void streams.change(sid, ...(cs as Change[]))
}

// ---------- what may be changed (a change made here, as library.ts asks) ----------
const tell = (key: 'shareReadOnly' | 'shareNoMove' | 'shareRootDelete') => toast(t(key))
const ofShare = (x: { share?: string } | null | undefined) => x?.share || undefined
export function guard(changes: Change[], from: From | undefined): Change[] | null {
  const { items, collections } = libraryStore.get()
  const ownerOf = (cid: string) => collections.get(cid)?.share
  const out: Change[] = []
  for (const c of changes) {
    const was = (c.kind === 'item' ? items : collections).get(c.id) as Item | Collection | undefined
    // (a viewer changes nothing of a share's)
    for (const sid of [ofShare(was), ofShare(c.value)]) if (sid && roleOf(sid) === 'viewer') { tell('shareReadOnly'); return null }
    if (from === 'history' || from === 'final') { out.push(c); continue }
    if (c.kind === 'collection') {
      if (!c.value) {
        if (was && isRoot(was as Collection)) { tell('shareRootDelete'); return null }
        out.push(c); continue
      }
      // (made in a shared collection: that share's; none moves between bundles, but the root, which goes anywhere of the account's)
      const v = c.value, inside = v.parent ? ownerOf(v.parent) : undefined
      if (was && isRoot(was as Collection)) {
        if (inside) { tell('shareNoMove'); return null }
        out.push(c); continue
      }
      const mine = was ? ofShare(was) : inside
      if (was && inside !== ofShare(was) && v.parent !== (was as Collection).parent) { tell('shareNoMove'); return null }
      out.push({ ...c, value: { ...v, ...(mine ? { share: mine } : {}) } }); continue
    }
    if (!c.value) { out.push(c); continue }
    // A reference: in the bundle of the collections it's filed in; filed in another's too, copied there
    const v = c.value, now = ofShare(was) ?? (v.collections.length ? ownerOf(v.collections[0]!) : undefined)
    const groups = new Map<string, string[]>()
    for (const cid of v.collections) { const k = ownerOf(cid) ?? ''; groups.set(k, [...(groups.get(k) ?? []), cid]) }
    const stay = groups.get(now ?? '') ?? []
    groups.delete(now ?? '')
    if (!stay.length && groups.size === 1 && (!was || !ofShare(was) || !v.collections.length)) {
      // (all in one other bundle: it moves there)
      const [k, cols] = [...groups][0]!
      out.push({ ...c, value: { ...strip(v), collections: cols, ...(k ? { share: k } : {}) } })
      continue
    }
    if (now && !stay.length && !groups.size) { out.push({ ...c, value: strip({ ...v, collections: [] }) }); continue } // (out of its share: the account's own again)
    out.push({ ...c, value: { ...strip(v), collections: stay, ...(now ? { share: now } : {}) } })
    for (const [k, cols] of groups) {
      const id = newId()
      out.push({ kind: 'item', id, value: { ...strip(v), id, collections: cols, ...(k ? { share: k } : {}) } })
    }
  }
  return out
}

// ---------- sharing, leaving, deleting ----------
/** Collection `cid` shared from now on (its owner this account): its share's id. Shared already: that one */
export async function shareCollection(cid: string): Promise<string> {
  const { items, collections } = libraryStore.get()
  const c = collections.get(cid)
  if (!c) throw new Error('no such collection')
  if (c.share) return c.share
  const tree = new Set([cid]), walk = (of: string) => { for (const x of collections.values()) if (x.parent === of && !x.share) { tree.add(x.id); walk(x.id) } }
  walk(cid)
  const moved: Item[] = [], copies: Item[] = [], kept: Item[] = []
  for (const i of items.values()) {
    if (i.share) continue
    const inside = i.collections.filter((x) => tree.has(x)), rest = i.collections.filter((x) => !tree.has(x))
    if (!inside.length) continue
    if (!rest.length) moved.push(i)
    else { const id = newId(); copies.push({ ...i, id, collections: inside }); kept.push({ ...i, collections: rest }) }
  }
  const sharedColls = [...tree].map((id) => collections.get(id)!)
  const body: Copy = { items: [...moved, ...copies], collections: sharedColls.map((x) => (x.id === cid ? { ...x, parent: null, rank: undefined } : x)) }
  const r = await api.create(cid, body, { name: c.name })
  flat.roots.set(r.id, cid)
  // (here: the bundle marked as the share's; the account's own data keeps a stub for it, and loses what went)
  apply([
    ...sharedColls.map((x): Change => ({ kind: 'collection', id: x.id, value: { ...x, share: r.id } })),
    ...[...moved, ...copies].map((i): Change => ({ kind: 'item', id: i.id, value: { ...i, share: r.id } })),
    ...kept.map((i): Change => ({ kind: 'item', id: i.id, value: i })),
  ], 'share')
  streams.changed()
  void live.refreshShares()
  return r.id
}
/** Leaving share `sid` (anyone but its owner): gone from here */
export async function leave(sid: string) {
  await api.drop(sid)
  apply(flat.drop(sid) as Change[], 'share')
  streams.changed()
  void live.refreshShares()
}
/** Its owner deleting share `sid`, for everyone: the collections go, as a collection deleted does; the references stay, the account's own */
export async function deleteShared(sid: string) {
  await api.drop(sid)
  const { items, collections } = libraryStore.get()
  apply([
    ...[...items.values()].filter((i) => i.share === sid).map((i): Change => ({ kind: 'item', id: i.id, value: { ...strip(i), collections: [] } })),
    ...[...collections.values()].filter((c) => c.share === sid).map((c): Change => ({ kind: 'collection', id: c.id, value: null })),
  ], 'share')
  streams.changed()
  void live.refreshShares()
}
