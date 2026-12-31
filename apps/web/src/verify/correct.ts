// A reference put right by what the check found: not only what makes it differ, but where it came out (a venue, its volume and pages),
// when, its DOI and address, all from the one record, so they go together
import { changeItems, checkKey, libraryStore, yearOf, type Csl, type Item } from '../library'
import { identify, idKey } from '../lookup'
import { cslOf } from '../online'
import { venueOf } from '../pdfrefs/references'
import type { Checked } from './check'
import { elsewhere, isOtherEdition, sameVenue, type Found } from './compare'
import { partedAs } from './mending'
import { referenceOf } from './reference'
import { checkedOf } from './store'

export type Off = 'title' | 'authors' | 'year' | 'venue' | 'doi' | 'url'

/** Found only as its preprint, and cited where it came out; or found in a journal, and cited as a conference's (or the other way): where it came
 *  out is left as it's cited; and so where OpenReview has only its submission to another venue */
const onlyPreprint = (venue: string, f: Found) => isOtherEdition(venue, f.venue) || f.kind === 'arxiv' && !!venue && !/arxiv|\bcorr\b/i.test(venue) || elsewhere(venue, f)
const plainUrl = (u: string) => u.trim().toLowerCase().replace(/^https?:\/\/(?:www\.|dx\.)?/, '').replace(/(arxiv\.org\/)(?:abs|pdf)\//, '$1').replace(/v\d+(?:\.pdf)?$|\.pdf$/, '').replace(/\/+$/, '')
const keyOfUrl = (u: string) => { try { const id = identify(u); return id && (id.kind === 'doi' ? id.doi : `10.48550/arxiv.${id.id}`).toLowerCase() } catch { return null } }

/** What in it isn't as found: what makes it differ, and besides (an address that's elsewhere, a venue left out) */
export function offIn(item: Item, r: Checked): Set<Off> {
  const out = new Set<Off>(r.differences.map((d) => d.field)), f = r.found, { csl } = item
  if (!f) return out
  const ref = referenceOf(item), doi = f.doi.toLowerCase()
  if (onlyPreprint(ref.venue, f)) return out
  if (f.venue && !(f.kind === 'arxiv' && !ref.venue) && !sameVenue(ref.venue, f.venue, venueOf)) out.add('venue')
  // (Semantic Scholar has a paper's venue with its preprint's year)
  if (f.year && String(f.year) !== ref.year && !(f.source === 'semantic' && Math.abs(f.year - Number(ref.year)) < 3) && r.edition === undefined) out.add('year')
  if (doi && !ref.doi && !/^10\.48550\//.test(doi)) out.add('doi')
  // (a publisher's own page is as good as the DOI's address, where the DOI is the one found)
  const url = String(csl.URL ?? ''), at = keyOfUrl(url)
  if (f.url && (url ? plainUrl(url) !== plainUrl(f.url) && !(doi && (at === doi || (!at && (csl.DOI ?? '').toLowerCase() === doi && !/semanticscholar\.org/i.test(url)))) : !idKey(csl) && !doi)) out.add('url')
  return out
}

// (what says where in a venue it is: another venue's isn't kept)
const WHERE = ['volume', 'issue', 'page', 'publisher', 'ISSN', 'ISBN', 'event-title', 'collection-title', 'number'] as const
/** All that's off in it, from the record found as it's registered (looked up here), to be written in; it's then as found (checked, confirmed) */
async function corrected(item: Item, r: Checked): Promise<(i: Item) => Partial<Item>> {
  const f = r.found!, off = offIn(item, r), found = await cslOf(f), { venue, arxiv } = referenceOf(item), keeps = onlyPreprint(venue, f)
  // (out at a conference or in a journal, but registered only as its preprint: what that record says of where and what it is isn't so of this)
  const kind = f.kind === 'conference' ? 'paper-conference' : f.kind === 'journal' ? 'article-journal' : undefined, early = !!kind && found.type === 'article'
  return (i) => {
    const csl: Csl = { ...i.csl }, set = (k: string, v: unknown) => { if (v !== undefined && v !== '') (csl as Record<string, unknown>)[k] = v }
    // (only parted otherwise: its own capitals kept)
    if (off.has('title')) set('title', partedAs(String(csl.title ?? ''), f.title) ?? f.title)
    if (off.has('authors') && f.authors.length) set('author', found.author?.length ? found.author : undefined)
    if (off.has('doi')) { if (f.doi) set('DOI', f.doi); else delete csl.DOI }
    if (!keeps || off.has('year')) if (off.has('year') || !csl.issued) set('issued', (early && f.year ? undefined : found.issued) ?? (f.year ? { 'date-parts': [[f.year]] } : undefined))
    if (!keeps) {
      if (off.has('venue')) {
        set('container-title', f.status ? f.venue : found['container-title'] ?? f.venue)
        if (!f.status && found.type) csl.type = early ? kind! : found.type
        for (const k of WHERE) if (k !== 'number' || !/arxiv/i.test(String(csl.number ?? ''))) delete (csl as Record<string, unknown>)[k] // (its preprint's number stays)
      }
      for (const k of WHERE) if ((k !== 'number' || !csl.number) && !(early && k === 'publisher')) set(k, (found as Record<string, unknown>)[k])
      if (off.has('url') || csl.URL || !csl.DOI) set('URL', f.doi ? f.url : found.URL || f.url)
      // (its preprint's number, where only the DOI or the address just replaced had it: kept)
      if (arxiv && !csl.number) set('number', `arXiv:${arxiv}`)
      if (!csl.DOI && f.doi) set('DOI', f.doi)
    }
    const now: Found = { ...f, venue: keeps ? f.venue : String(csl['container-title'] ?? f.venue), year: keeps ? f.year : Number(yearOf(csl)) || f.year, url: keeps ? f.url : String(csl.URL ?? f.url) }
    return { csl, checked: { result: { ...r, found: now, verdict: r.verdict === 'retracted' ? 'retracted' : 'confirmed', differences: [], wrongId: undefined, published: undefined }, of: checkKey(csl), at: Date.now() } }
  }
}
/** Put right as found */
export async function correct(item: Item, r: Checked) { changeItems([item.id], await corrected(item, r)) }

/** Whether it's put right with the rest, all at once: what its own button would do, but not where a person said that what was found isn't it */
export const isToCorrect = (item: Item) => { const k = checkedOf(item); return !!k?.result.found && k.own !== 'missing' && k.own !== 'unsure' && offIn(item, k.result).size > 0 }
/** All of them put right, in one step to undo; `tell`: how many are looked up so far (one after another, as Crossref asks). Those changed
 *  meanwhile are left. How many it was; null: stopped before the end, nothing written */
export async function correctAll(items: Item[], tell: (n: number) => void, signal: AbortSignal) {
  const ready = new Map<string, (i: Item) => Partial<Item>>(), keys = new Map(items.map((i) => [i.id, checkKey(i.csl)]))
  for (const [n, item] of items.entries()) {
    if (signal.aborted) return null
    const k = checkedOf(item)
    if (k) await corrected(item, k.result).then((put) => ready.set(item.id, put), (e) => console.warn('correct:', item.id, e))
    tell(n + 1)
  }
  if (signal.aborted) return null
  const now = libraryStore.get().items, ids = [...ready.keys()].filter((id) => { const i = now.get(id); return i && !i.trashed && checkKey(i.csl) === keys.get(id) })
  if (ids.length) changeItems(ids, (i) => ready.get(i.id)!(i))
  return ids.length
}
