// What was found of papers' related works (related.ts), kept in this browser for some weeks so it isn't asked for again: with the
// library's other things ("meta"), but never synced, and gone as the account is signed out of (library.ts: clearHere).
import type { Edition } from './editions'
import type { Entry } from './related'

export const KEPT_FOR = 28 * 864e5
const MOST = 120 // (papers; the ones found longest ago go first)
const PREFIX = 'related ', all = () => IDBKeyRange.bound(PREFIX, `${PREFIX}￿`)
// (library.ts has the database, and calls here as it's cleared: asked for only as it's used, as each needs the other)
const library = () => import('./library')

const here = new Map<string, Entry>()
let round = 0 // (one more each time all is forgotten: what was on its way then isn't kept after it)
export const roundNow = () => round

/** What's kept under one of its names (a DOI, a title, OpenAlex's own id), if it isn't too old */
export async function keptOf(name: string): Promise<Entry | undefined> {
  const { read } = await library(), found = here.get(name) ?? (await read<Entry | { is: string }>('meta', PREFIX + name).catch(() => undefined))
  if (found && 'is' in found) return found.is === name ? undefined : keptOf(found.is)
  return found && Date.now() - found.at < KEPT_FOR ? found : undefined
}
/** Kept, under its own id and the name it was asked by; those too old, or too many, go */
export async function keep(entry: Entry, names: string[], of = round) {
  // (Semantic Scholar's only stands in: OpenAlex is asked again next time)
  if (of !== round || entry.from === 'semantic') return
  here.set(entry.work.id, entry)
  const { write } = await library()
  if (of !== round) return
  await write('meta', (tx) => {
    const store = tx.objectStore('meta'), seen: { key: IDBValidKey; at: number }[] = []
    store.put(entry, PREFIX + entry.work.id)
    for (const name of names) if (name !== entry.work.id) store.put({ is: entry.work.id, at: entry.at }, PREFIX + name)
    const each = store.openCursor(all())
    each.onsuccess = () => {
      const at = each.result
      if (at) { seen.push({ key: at.key, at: (at.value as { at: number }).at }); return at.continue() }
      seen.sort((a, b) => b.at - a.at)
      seen.forEach((s, k) => { if (k >= MOST * 2 || Date.now() - s.at > KEPT_FOR) store.delete(s.key) })
    }
  }).catch(() => { /* (no room, or not allowed: asked for again next time) */ })
}
// (which edition of a paper counts, where it had to be asked: by OpenAlex's number)
const EDITIONS = `${PREFIX}editions`
let known: Map<string, Edition> | null = null
export async function keptEditions(ids: string[]): Promise<Map<string, Edition>> {
  if (!known) { const { read } = await library(), of = round, kept = await read<{ at: number; all: [string, Edition][] }>('meta', EDITIONS).catch(() => undefined); if (of === round) known ??= new Map(kept && Date.now() - kept.at < KEPT_FOR ? kept.all : []) }
  return new Map(ids.flatMap((id) => { const e = known?.get(id); return e ? [[id, e] as const] : [] }))
}
export async function keepEditions(found: Map<string, Edition>) {
  const of = round
  if (!known || !found.size) return
  for (const [id, e] of found) known.set(id, e)
  const all = [...known].slice(-3000), { write } = await library()
  if (of === round) await write('meta', (tx) => tx.objectStore('meta').put({ at: Date.now(), all }, EDITIONS)).catch(() => {})
}
/** All of it forgotten (signed out) */
export async function forgetFound() {
  round++
  here.clear(); known = null
  try { localStorage.removeItem('bibcat:add-to') } catch { /* (not allowed: it wasn't kept) */ }
  await (await library()).write('meta', (tx) => { tx.objectStore('meta').delete(all()) }).catch(() => {})
}
