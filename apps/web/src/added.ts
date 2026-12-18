// Works another CSW Studio app asks bibcat to add (`add-once`: pdfcat's references, over the user's server or between tabs: corecat's family),
// and the `collections` there are to put them in. The contract is shared with pdfcat: bibcat's task 52, pdfcat's 102.
//
// The server passes an `add` to every bibcat page the account has open, in every browser, and again to one back after a drop. So it's
// made to come to the same whoever does it, and however often: each reference's id is made from the ask's `key` (one for each press
// in pdfcat) and the work's place in it, so the sync has one of each; and an id that's known already, one deleted since too, isn't
// written again. In one browser only the first page does it, and the others say what it said.
import { family } from '@corecat/client'
import { sharedWithOthers } from '@corecat/ui/share'
import { toast } from 'sonner'
import { relatedTo } from './handed'
import { startHub, state } from './hub'
import { t } from './i18n'
import { apply, byRank, clean, isId, isReady, libraryStore, rankOf, wasDeleted, type Attachment, type Change, type Collection, type Csl, type Item } from './library'
import { asRegistered, tidy, unstamped } from './lookup'
import { guessedIn, matching, MOST } from './Offered'
import { files as inFiles, sendFiles } from './sync'
import { isRoot, live, received, roleOf } from './shares'

const enough = (ms: number) => new Promise((r) => setTimeout(r, ms))
/** The library read, and in step with the account's where there's one (a moment at most: the asker waits) */
async function settled(most: number) {
  while (!isReady()) await enough(30)
  const until = Date.now() + most
  while (Date.now() < until) {
    const s = state()
    if (!s.hub.server || !s.hub.user || s.sync === 'synced' || s.sync === 'waiting') return
    await enough(50)
  }
}

/** An id made of some text: the same text, the same id (a UUID, version 8: "made its own way") */
async function idFrom(text: string) {
  const b = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))).slice(0, 16)
  b[6] = (b[6]! & 0x0f) | 0x80; b[8] = (b[8]! & 0x3f) | 0x80
  return [...b].map((x) => x.toString(16).padStart(2, '0')).join('').replace(/^(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-')
}

// ---- what was answered, by key: kept in this browser for its other pages, and for an ask that comes again
type Answered = { key: string; at: number; added: number; there: number }
const KEPT = 'bibcat:added', DAY = 86_400_000, MINUTE = 60_000
const answered = (): Answered[] => { try { const all: unknown = JSON.parse(localStorage.getItem(KEPT) ?? '[]'); return Array.isArray(all) ? (all as Answered[]).filter((a) => a && Date.now() - a.at < DAY) : [] } catch { return [] } }
const keepAnswer = (a: Answered) => { try { localStorage.setItem(KEPT, JSON.stringify([...answered(), a].slice(-50))) } catch { /* not allowed: not kept */ } }
/** One page of this browser at a time */
const inTurn = <T>(act: () => Promise<T>): Promise<T> => (navigator.locks ? navigator.locks.request('bibcat:add', act) as Promise<T> : act())

// ---- add
/** Files that come with works (the paper's PDF: task 53), in the account's own files already, by the work's place */
function filesIn(x: unknown) {
  const out = new Map<number, Attachment[]>()
  for (const f of Array.isArray(x) ? x as Record<string, unknown>[] : []) {
    if (!f || typeof f.work !== 'number' || !isId(f.node) || typeof f.hash !== 'string' || !/^[0-9a-f]{64}$/.test(f.hash)) continue
    out.set(f.work, [...(out.get(f.work) ?? []), { hash: f.hash, node: f.node, name: String(f.name || 'paper.pdf').slice(0, 250), size: Number(f.size) || 0 }])
  }
  return out
}
const lacks = (i: Item, a: Attachment) => !i.files.some((f) => f.hash === a.hash || f.node === a.node)

type Asked = { files?: unknown; works?: unknown; key?: unknown; into?: unknown; made?: unknown }
const strings = (x: unknown) => (Array.isArray(x) ? x.filter((s): s is string => typeof s === 'string') : [])

async function add(body: Asked | null, from: string | undefined) {
  if (!Array.isArray(body?.works)) return { ok: false, reason: 'works' }
  const works = (body.works as unknown[]).slice(0, MOST)
  await settled(3000)
  return inTurn(async () => {
    const said = answered()
    let key = isId(body.key) ? body.key : ''
    if (!key) {
      // (an older pdfcat gives none: made from the works. The same ones again within a minute are the same press, later ones another)
      const same = await idFrom(JSON.stringify(works)), minute = Math.floor(Date.now() / MINUTE), before = `${same}.${minute - 1}`
      const at = said.find((a) => a.key === before)?.at ?? libraryStore.get().items.get(await idFrom(`${before} 0`))?.added
      key = at !== undefined && Date.now() - at < MINUTE ? before : `${same}.${minute}`
    }
    const had = said.find((a) => a.key === key)
    if (had) return { ok: true, added: had.added, there: had.there }

    const { collections } = libraryStore.get(), now = Date.now()
    const made = (Array.isArray(body.made) ? body.made as Partial<Collection>[] : [])
      .filter((c) => c && isId(c.id) && typeof c.name === 'string' && c.name.trim() && !collections.has(c.id) && !wasDeleted(c.id))
      .map((c, k): Collection => ({ id: c.id!, name: c.name!.trim(), parent: null, added: now + k }))
    const fresh = new Set(made.map((c) => c.id))
    // (by whose they are: the account's own (''), or a share's. A reference is in one or the other, so in several there are copies of it,
    // made here with ids of their own from the key, and not left to the guard in shares.ts, which would give each page's another)
    const places = new Map<string, string[]>()
    for (const id of new Set(strings(body.into))) {
      const c = collections.get(id)
      if (!fresh.has(id) && (!c || roleOf(c.share) === 'viewer')) continue
      places.set(c?.share ?? '', [...(places.get(c?.share ?? '') ?? []), id])
    }
    if (!places.size) places.set('', [])
    const each = await Promise.all(works.map(async (x, k) => {
      if (!x || typeof x !== 'object' || Array.isArray(x)) return null
      const ids = new Map<string, string>()
      for (const place of places.keys()) ids.set(place, await idFrom(`${key} ${k}${place && ` ${place}`}`))
      return { csl: clean(unstamped(clean(tidy(x as Record<string, unknown>)))), guessed: guessedIn(x as Record<string, unknown>), ids }
    }))

    // (from here on at once, nothing else between: what's there is looked at as it is now)
    const files = filesIn(body.files), attached: { a: Attachment; id: string; title: string }[] = []
    const { items } = libraryStore.get(), all = [...items.values()], known = (id: string) => items.has(id) || wasDeleted(id)
    const changes: Change[] = made.map((value) => ({ kind: 'collection', id: value.id, value })), news: { csl: Csl; guessed: boolean; ids: string[] }[] = []
    let rank = Math.max(now, ...all.map(rankOf)), added = 0, there = 0, filed = 0
    for (const [k, w] of each.entries()) {
      if (!w) continue
      const its = files.get(k) ?? []
      if ([...w.ids.values()].some(known)) { added++; continue } // (another page's doing, come by sync)
      const mine = matching(w.csl, all)
      if (!mine.length) {
        added++
        for (const [place, id] of w.ids) changes.push({ kind: 'item', id, value: { id, csl: w.csl, tags: [], collections: places.get(place)!, files: its, note: '', added: now, modified: now, rank: ++rank } })
        for (const id of w.ids.values()) for (const a of its) attached.push({ a, id, title: String(w.csl.title ?? '') })
        news.push({ csl: w.csl, guessed: w.guessed, ids: [...w.ids.values()] })
        continue
      }
      // (there already: not made twice, but put where it's asked for)
      there++
      let moved = false
      const put = new Map<string, Item>()
      for (const [place, cols] of places) {
        if (!cols.length) continue
        const one = mine.find((i) => (i.share ?? '') === place)
        if (one && cols.every((c) => one.collections.includes(c))) continue
        moved = true
        if (one) put.set(one.id, { ...one, collections: [...new Set([...one.collections, ...cols])], modified: now })
        else { const { share: _s, ...own } = mine[0]!, id = w.ids.get(place)!; put.set(id, { ...own, id, collections: cols, added: now, modified: now, rank: ++rank }) }
      }
      // (its PDF, where it hasn't that one: to those put somewhere, else to one that may be changed)
      const to = its.length ? [...put.values()].length ? [...put.values()] : mine.filter((i) => !i.share || roleOf(i.share) !== 'viewer').slice(0, 1) : []
      for (const i of to) {
        const more = its.filter((a) => lacks(i, a))
        if (!more.length) continue
        put.set(i.id, { ...i, files: [...i.files, ...more], modified: now }); moved = true
        for (const a of more) attached.push({ a, id: i.id, title: String(i.csl.title ?? '') })
      }
      changes.push(...[...put.values()].map((value): Change => ({ kind: 'item', id: value.id, value })))
      if (moved) filed++
    }
    apply(changes)
    if (attached.length) void Promise.allSettled(attached.map(({ a, id, title }) => inFiles.use(a.node!, id, title))).then(() => sendFiles())
    keepAnswer({ key, at: now, added, there })
    if (news.length) toast.success(t('addedFrom', { n: String(news.length), app: String(from ?? 'pdfcat') }))
    else if (filed) {
      const into = [...places.values()].flat(), name = into.length === 1 ? libraryStore.get().collections.get(into[0]!)?.name : undefined
      toast.success(name ? t('toFiled', { n: String(filed), name }) : t('filedFrom', { n: String(filed) }))
    }
    void fillIn(news)
    return { ok: true, added, there }
  })
}

/** Filled in by their DOIs or arXiv numbers (what's found over what was told): only those still there, as they were put in. Not a change
 *  made: no step to undo, but sent as the rest */
async function fillIn(news: { csl: Csl; guessed: boolean; ids: string[] }[]) {
  const put = new Map(news.flatMap((n) => n.ids).map((id) => [id, JSON.stringify(libraryStore.get().items.get(id)?.csl)]))
  for (const n of news) {
    const found = await asRegistered(n.csl)
    for (const id of n.ids) {
      const it = libraryStore.get().items.get(id)
      if (!it || it.trashed || JSON.stringify(it.csl) !== put.get(id)) continue // (gone, or changed meanwhile: left as it is)
      const better: Partial<Item> | null = found ? { csl: clean({ ...it.csl, ...found }) } : n.guessed && it.csl.title && !it.note ? { note: t('titleGuessed') } : null
      if (better) apply([{ kind: 'item', id, value: { ...it, ...better, modified: Date.now() } }], 'aside')
    }
  }
}

// ---- collections
/** Those a reference may be put in, as the sidebar has them: one's own first, then those shared with one; each before what's in it.
 *  `shared`: how many people are in it, this one too, where there are others */
function places() {
  const all = [...libraryStore.get().collections.values()].filter((c) => roleOf(c.share) !== 'viewer'), shares = live.get().rows
  const out: { id: string; name: string; parent: string | null; shared?: number }[] = []
  const put = (c: Collection, parent: string | null) => {
    const share = isRoot(c) ? shares.find((r) => r.id === c.share) : undefined
    out.push({ id: c.id, name: c.name, parent, ...(sharedWithOthers(share) && { shared: share!.members + share!.invited }) })
    for (const x of all.filter((y) => y.parent === c.id && !received(y)).sort(byRank)) put(x, c.id)
  }
  for (const c of all.filter((x) => !x.parent && !received(x)).sort(byRank)) put(c, null)
  for (const c of all.filter(received).sort((a, b) => a.name.localeCompare(b.name))) put(c, null)
  return out
}

/** Answers what the family's other apps ask. Asked by one of them, not by an address any site could make, works are added at once */
export function answerFamily() {
  void startHub().then(() => {
    // (a paper to show the related works of, not added: as #related= is; handed.ts)
    family.answer('related', (body) => ({ ok: relatedTo((body as { work?: unknown } | null)?.work) }))
    // (`add-once` is what pdfcat asks. `add` is an older pdfcat's, and is left for it alone: bibcat pages still open from before 2.3 answer
    // that one too, each adding the works under ids of its own, while they don't know `add-once` and leave it be)
    for (const ask of ['add-once', 'add']) family.answer(ask, (body, from) => add(body as Asked | null, from))
    family.answer('collections', async () => { await settled(1500); return { collections: places() } })
  })
}
