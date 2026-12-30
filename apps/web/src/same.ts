// References being added that the library has already (task 63): for each, merged into the one there, put over it, or the one there
// kept; and everything added at once, as one step to undo. Whichever is chosen, nothing of the one there that's the person's own is
// lost: its id, notes, tags, collections and attachments stay, and the new one's are added to them.
import { apply, checkKey, clean, libraryStore, newId, rankOf, type Attachment, type Change, type Collection, type Csl, type Item, type Name } from './library'
import { idKey } from './lookup'
import { roleOf } from './shares'
import { t } from './i18n'

// ('apart': added as a reference of its own after all, as another edition the person keeps apart)
export type Choice = 'merge' | 'overwrite' | 'keep' | 'apart'
export const CHOICES: Choice[] = ['merge', 'overwrite', 'keep', 'apart']
/** One being added: its reference, with what it comes with */
export type Incoming = { csl: Csl; tags?: string[]; note?: string; collections?: string[]; files?: Attachment[] }

const norm = (s = '') => s.toLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const firstOf = (c: Csl) => norm(c.author?.[0]?.family ?? c.author?.[0]?.literal ?? '')
/** Those in the library that are the same work: its DOI or arXiv number, or its title with its first author (the trash left out) */
export function matching(c: Csl, items: Iterable<Item>): Item[] {
  const key = idKey, id = key(c), title = norm(c.title).replace(/ /g, '')
  return [...items].filter((i) => !i.trashed && ((id && key(i.csl) === id) || (title && norm(i.csl.title).replace(/ /g, '') === title && firstOf(i.csl) === firstOf(c))))
}
/** Whether the one there may be changed here: not one of a collection shared to view only */
export const changeable = (i: Item) => !i.share || roleOf(i.share) !== 'viewer'
/** The one there to compare with: the account's own first, else one that may be changed, else any */
export const thereOf = (same: Item[]) => same.find((i) => !i.share) ?? same.find(changeable) ?? same[0]

// ---- what differs, for the person to choose by: fields both have, written otherwise; and those only the new one has
const SHOWN: [keyof Csl & string, () => string][] = [
  ['title', () => t('colTitle')], ['author', () => t('authorsField')], ['issued', () => t('date')], ['container-title', () => t('colSource')],
  ['volume', () => t('volume')], ['issue', () => t('issue')], ['page', () => t('pages')], ['publisher', () => t('publisher')],
  ['DOI', () => 'DOI'], ['URL', () => 'URL'], ['abstract', () => t('abstract')],
]
const empty = (v: unknown) => v === undefined || v === null || v === '' || (Array.isArray(v) && !v.length)
const names = (ns: Name[]) => ns.map((n) => n.literal ?? [n.family, n.given].filter(Boolean).join(', ')).join('; ')
export function shown(k: string, v: unknown): string {
  if (empty(v)) return ''
  if (k === 'author' || k === 'editor') return names(v as Name[])
  if (k === 'issued') return ((v as { 'date-parts'?: number[][] })['date-parts']?.[0] ?? []).join('-') || String((v as { literal?: string }).literal ?? '')
  const s = typeof v === 'string' ? v : JSON.stringify(v)
  return s.length > 140 ? `${s.slice(0, 139)}…` : s
}
export type Difference = { field: string; label: string; was: string; now: string }
export function differences(was: Csl, now: Csl): Difference[] {
  const out: Difference[] = []
  for (const [k, label] of SHOWN) {
    const a = shown(k, was[k]), b = shown(k, now[k])
    if (b && a !== b && norm(a) !== norm(b)) out.push({ field: k, label: label(), was: a, now: b })
  }
  return out
}

// ---- one there, and one added, made one
const union = <T,>(a: T[], b: T[] = [], key: (x: T) => string = String) => { const seen = new Set(a.map(key)); return [...a, ...b.filter((x) => !seen.has(key(x)) && seen.add(key(x)))] }
const fileKey = (f: Attachment) => f.node ?? f.hash
/** What the one there becomes: merged (its own fields kept, those it hasn't filled from the new one), overwritten (the new one's fields
 *  over its own, those the new one hasn't kept), or kept (as it is, only put where the add puts it). Its notes, tags, collections and
 *  attachments are kept each time, and the new one's added */
export function combined(have: Item, inc: Incoming, how: Choice, at: number): Item {
  const csl = clean(inc.csl)
  const fields: Csl = how === 'keep' ? have.csl : how === 'merge' ? { ...csl, ...Object.fromEntries(Object.entries(have.csl).filter(([, v]) => !empty(v))), type: have.csl.type || csl.type } : { ...have.csl, ...csl }
  const note = how === 'keep' || !inc.note?.trim() || have.note.includes(inc.note.trim()) ? have.note : have.note.trim() ? `${have.note.trimEnd()}\n\n${inc.note.trim()}` : inc.note.trim()
  const value: Item = {
    ...have, csl: fields, note,
    tags: how === 'keep' ? have.tags : union(have.tags, inc.tags), collections: union(have.collections, inc.collections),
    files: how === 'keep' ? have.files : union(have.files, inc.files, fileKey), modified: at,
  }
  if (value.checked && value.checked.of !== checkKey(value.csl)) delete value.checked
  return value
}
/** Whether it'd change anything */
export const changes = (have: Item, inc: Incoming, how: Choice) => {
  const v = combined(have, inc, how, have.modified)
  return JSON.stringify({ ...v, checked: undefined }) !== JSON.stringify({ ...have, checked: undefined })
}

/** Those added, all as one step: each new one made; each the library has, as its choice says (none: merged). The collections made for
 *  it first. What's made, the new references */
export function addAll(list: { inc: Incoming; have?: Item; how?: Choice }[], made: Collection[] = []): Item[] {
  const at = Date.now(), all = [...libraryStore.get().items.values()]
  let rank = Math.max(0, at, ...all.map(rankOf))
  const out: Change[] = made.map((value) => ({ kind: 'collection', id: value.id, value })), news: Item[] = [], put = new Map<string, Item>()
  list.forEach(({ inc, have, how = 'merge' }, k) => {
    if (!have || how === 'apart') {
      const value: Item = { id: newId(), csl: clean(inc.csl), tags: inc.tags ?? [], collections: inc.collections ?? [], files: inc.files ?? [], note: inc.note ?? '', added: at + k, modified: at + k, rank: ++rank }
      news.push(value); out.push({ kind: 'item', id: value.id, value })
      return
    }
    // (two added the same: the second on what the first made of it)
    if (!changeable(have)) return // (one shared to view only: as it is)
    put.set(have.id, combined(put.get(have.id) ?? have, inc, how, at))
  })
  for (const [id, value] of put) out.push({ kind: 'item', id, value })
  if (out.length) apply(out)
  return news
}

/** Those added, the person asked first about each the library has (Same.tsx): null if they didn't go on, nothing added then. `made`:
 *  collections made for it, in the same step. What was added, and how many of those there were merged or put over */
export async function addAsked(list: Incoming[], made: Collection[] = []): Promise<{ added: Item[]; updated: number; there: string[] } | null> {
  const { chooseSame } = await import('./Same')
  const items = [...libraryStore.get().items.values()]
  const each = list.map((inc) => ({ inc, have: thereOf(matching(inc.csl, items)) }))
  const rows = each.filter((e): e is { inc: Incoming; have: Item } => !!e.have)
  const chosen = await chooseSame(rows)
  if (!chosen) return null
  const how = new Map(rows.map((r, k) => [r, chosen[k]!]))
  const updated = rows.filter((r) => how.get(r) !== 'keep' && how.get(r) !== 'apart' && changeable(r.have) && changes(r.have, r.inc, how.get(r)!)).length
  return { added: addAll(each.map((e) => ({ ...e, how: how.get(e as { inc: Incoming; have: Item }) })), made), updated, there: rows.filter((r) => how.get(r) !== 'apart').map((r) => r.have.id) }
}
