// Whether what was found is what's cited. A search's first answer is only its best guess: titles, names and years are compared here.
import type { Cited, Kind, Reference } from './list'
import { isCutShort, partedAs } from './mending'
import { isSeries } from './series'
import { knownVenue, otherVenue, venueAlone } from './venues'

export type SourceId = 'crossref' | 'datacite' | 'semantic' | 'openreview'
/** A work as one of them has it */
export type Found = {
  source: SourceId; title: string; subtitle?: string; authors: { family: string; name: string }[]; year: number | null; /** other years it has (online first, say) */ years?: number[]; venue: string; kind: Kind; doi: string; url: string
  /** what came of it later: 'retraction', 'expression_of_concern', 'correction' and the like */
  updates: { type: string; doi: string }[]
  /** not taken there, as OpenReview says: its venue says so too ("ICLR 2024 (Withdrawn)") */
  status?: 'withdrawn' | 'rejected' | 'submitted'
}
export type Difference = { field: 'title' | 'authors' | 'year' | 'venue' | 'doi'; cited: string; found: string }

const PLAIN: Record<string, string> = { ø: 'o', ł: 'l', ß: 'ss', æ: 'ae', œ: 'oe', ı: 'i', đ: 'd', ð: 'd', þ: 'th' }
const bare = (text: string) => text.replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&[a-z]+;/g, ' ').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/[øłßæœıđðþ]/g, (c) => PLAIN[c]!)
/** Letters and digits alone */
export const letters = (text: string) => bare(text).replace(/[^\p{L}\p{N}]/gu, '')
const words = (text: string) => bare(text).split(/[^\p{L}\p{N}]+/u).filter(Boolean)
const RETRACTED = /^\s*(?:\[?retracted(?:\s+article)?\]?|withdrawn|retraction)\s*[:.]\s*/i

/** How alike two texts are, letter by letter (1: the same) */
export function alike(a: string, b: string): number {
  if (a === b) return 1
  const long = Math.max(a.length, b.length)
  if (!a.length || !b.length || Math.abs(a.length - b.length) > long * 0.5) return 0
  let row = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const next = [i]
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j]! + 1, next[j - 1]! + 1, row[j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1))
    row = next
  }
  return 1 - row[b.length]! / long
}

/** The names before "et al.", each by all its words */
const namesIn = (authors: string) => authors.replace(/(\p{L})- (?=\p{L})/gu, '$1').replace(/,?\s*\b(?:et\.?\s*al|and others)\b.*$|\s*외\s*(?:\d+\s*[명인])?\s*\.?$/i, '').split(/\s*[;·]\s*|\s*,\s*(?:and\s+|&\s*)?|\s+and\s+|\s*&\s*/).map((n) => words(n).filter((w) => w.length > 1 && !/^(?:jr|sr|ii+|eds?|and|van|von|de|der|den|la|le|di|da)$/.test(w))).filter((n) => n.length)
const isShort = (authors: string) => /\bet\.?\s*al|and others|외\s*\d*\s*[명인]?\s*\.?$/i.test(authors)
/** Which letters it's in */
export const script = (text: string) => (/[가-힣ᄀ-ᇿ]/.test(text) ? 'ko' : /[぀-ヿ]/.test(text) ? 'ja' : /[一-鿿]/.test(text) ? 'zh' : 'la')

/** A word in one that's nothing like any in the other: not a slip, but something else */
const strays = (a: string, b: string) => { const there = words(b), run = there.join(''); return words(a).some((w) => w.length > 3 && !run.includes(w) && !there.some((o) => alike(o, w) > 0.6)) }

export type Fit = { title: 'same' | 'near' | 'other'; /** how alike */ by: number; first: boolean | null; authors: boolean | null; year: boolean | null }

/** How well it fits what's cited (null: that can't be told) */
export function fits(ref: Cited & Pick<Reference, 'text' | 'kind'>, found: Found): Fit {
  const own = found.title.replace(RETRACTED, ''), cited = letters(ref.title), plain = letters(own), full = letters(`${own} ${found.subtitle ?? ''}`), raw = letters(ref.text)
  const by = cited ? Math.max(alike(cited, plain), alike(cited, full)) : 0
  // ---- who
  const known = words(ref.authors || ref.text.slice(0, 160)), run = known.join('')
  // (or in two parts, broken at a line's end)
  const has = (family: string) => { const all = words(family), whole = all.join(''); return all.length > 0 && (all.every((w) => known.includes(w)) || (whole.length > 3 && run.includes(whole))) }
  const comparable = found.authors.length > 0 && known.length > 0 && script(found.authors[0]!.family) === script(ref.authors || ref.text.slice(0, 40))
  // (names may be the wrong way round there, or here)
  const there = (a: Found['authors'][number]) => has(a.family) || words(a.name).some((w) => w.length > 3 && known.includes(w))
  const first = comparable ? there(found.authors[0]!) : null
  let authors = first
  if (first && ref.authors && !isShort(ref.authors)) {
    const names = namesIn(ref.authors), all = new Set(found.authors.flatMap((a) => [letters(a.family), ...words(`${a.family} ${a.name}`)])), lost = found.authors.filter((a) => !there(a)).length, strange = names.filter((n) => !all.has(n.join('')) && !n.some((w) => all.has(w) || (w.length > 3 && [...all].some((o) => o.length > 3 && (alike(o, w) > 0.8 || o.includes(w) || w.includes(o)))))).length
    const few = Math.max(1, Math.floor(found.authors.length / 5))
    authors = !(strange >= few && strange > 0) && !(lost > few)
  }
  // ---- when
  const years = [found.year, ...(found.years ?? [])].filter((y): y is number => !!y), said = Number(ref.year), early = found.kind === 'arxiv' || found.kind === 'preprint', wasEarly = ref.kind === 'arxiv' || ref.kind === 'preprint'
  // (what was a preprint first comes out later, and may be cited as either)
  // (a book's later edition: that's seldom there by itself)
  const edition = (ref.kind === 'book' || found.kind === 'book') && years.length > 0 && said > Math.max(...years)
  const year = !said || !years.length || edition ? null : years.some((y) => Math.abs(y - said) <= 1 || (early && said > y && said - y <= 4) || (wasEarly && said < y && y - said <= 4))
  // ---- what: its title may be told apart wrongly in the entry, but is in there
  const within = plain.length >= 15 && raw.includes(plain) && plain.length >= 0.8 * cited.length
  const shortened = cited.length >= 12 && full.startsWith(cited) && first === true && year !== false && /[:.?–—-]/.test(`${own} ${found.subtitle ? ':' : ''}`)
  const near = (by >= 0.72 || (cited.length >= 18 && plain.startsWith(cited) && authors === true)) && first === true && year !== false
  return { title: (by >= 0.93 && !strays(ref.title, `${own} ${found.subtitle ?? ''}`)) || within || shortened ? 'same' : near ? 'near' : 'other', by: within ? 1 : by, first, authors, year }
}

/** Whether nothing more has to be looked for */
export const isGood = (f: Fit) => f.title === 'same' && f.authors !== false && f.year !== false
/** Whether it's that work at all. (A title as short or common as "Deep learning" is many works': who wrote it has to be right.) */
export const isIt = (f: Fit, ref: Pick<Cited, 'title'>) => f.title !== 'other' && (f.first !== false || (letters(ref.title).length > 16 && f.by > 0.95 && f.year !== false))
export const score = (f: Fit) => (f.title === 'same' ? 4 : f.title === 'near' ? 2 : 0) + f.by + (f.first ? 2 : f.first === false ? -2 : 0) + (f.authors ? 1 : 0) + (f.year ? 1.5 : f.year === false ? -1 : 0)

/** Where it came out, and when */
export const outIn = ({ venue, year }: { venue: string; year: number | string | null }) => [venue, year && !venue.includes(String(year)) ? year : ''].filter(Boolean).join(' ')
export const authorsOf = (found: Found) => found.authors.map((a) => a.name || a.family).join(', ')
export function differences(ref: Cited & { families?: string[] }, found: Found, f: Fit): Difference[] {
  const out: Difference[] = []
  if (f.title === 'near') out.push({ field: 'title', cited: ref.title, found: found.title })
  // (the same letters, its words not parted as they are: a hyphen lost at a line's end)
  else if (partedAs(ref.title, found.title)) out.push({ field: 'title', cited: ref.title, found: found.title })
  if (f.first === false || f.authors === false) out.push({ field: 'authors', cited: ref.authors, found: authorsOf(found) })
  if (f.year === false) out.push({ field: 'year', cited: ref.year, found: String(found.year ?? '') })
  if (!out.some((d) => d.field === 'authors') && cutShort(ref, found)) out.push({ field: 'authors', cited: ref.authors, found: authorsOf(found) })
  if (isVenueOff(ref, found)) out.push({ field: 'venue', cited: ref.venue, found: found.venue })
  return out
}
/** A surname cited without its particles (only where it's registered apart from the given name: else it's a guess there too) */
const cutShort = (ref: { families?: string[] }, found: Found) => (found.source === 'crossref' || found.source === 'datacite') && !!ref.families?.some((f, k) => isCutShort(f, found.authors[k]?.family ?? ''))

const STATUS = /\((?:Withdrawn|Desk Rejected|Rejected|Submitted)\)/i, EARLY = /arxiv|\bcorr\b/i
const cameOut = (f: Found) => f.kind === 'conference' || f.kind === 'journal'
/** OpenReview's record of one cited as out in another venue (proceedings, a journal): its submission there, not what came out. Only its title
 *  and authors are gone by: not its year, venue or address */
export function elsewhere(venue: string, f: Pick<Found, 'source' | 'venue'>) {
  if (f.source !== 'openreview' || !venue || EARLY.test(venue)) return false
  const there = f.venue.replace(STATUS, '').trim(), a = knownVenue(venue), b = knownVenue(there)
  if (a && b) return a.name !== b.name
  const x = letters(venue), y = letters(there)
  return !x || !y || !(x.includes(y) || y.includes(x))
}
/** Whether where it came out is wrong as it's cited: surely another place, the series its book is in, how it was taken there ("ICLR 2022
 *  Oral"), a place that didn't take it; or not said (one known by its arXiv number is cited as that: `published` says it) */
function isVenueOff(ref: Cited, found: Found): boolean {
  const { venue } = ref
  if (!venue) return !ref.arxiv && cameOut(found) && !found.status && !!found.venue
  if (EARLY.test(venue)) return false
  if (found.status) return found.status !== 'submitted' && !STATUS.test(venue)
  if (!cameOut(found) && found.kind !== 'book') return false
  return venueAlone(venue) !== venue || (isSeries(venue) && !!found.venue && !isSeries(found.venue)) || otherVenue(venue, found.venue)
}
/** One's a conference's and the other a journal's: it often came out in both, and which is meant is the one who cites it's to say */
export const isOtherEdition = (a: string, b: string) => { const x = knownVenue(a), y = knownVenue(b); return !!x && !!y && x.journal !== y.journal }
/** The same venue, however it's written ("CVPR", in full, with its year); `short`: what it's known as. One where it wasn't taken isn't */
export function sameVenue(a: string, b: string, short: (venue: string, year: string) => string) {
  const x = letters(a), y = letters(b)
  if (x === y) return true
  if (!x || !y || STATUS.test(a) !== STATUS.test(b) || /workshop/i.test(a) !== /workshop/i.test(b) || isSeries(a) !== isSeries(b) || venueAlone(a) !== a) return false
  const p = letters(short(a, '')), q = letters(short(b, '')), k = knownVenue(a), l = knownVenue(b)
  if (k && l) return k.name === l.name && k.workshop === l.workshop
  return x.includes(y) || y.includes(x) || (p.length > 1 && p === q)
}

const GONE = /retract|withdraw|removal|concern/i
/** Taken back, or doubted by its publisher */
export const takenBack = (found: Found) => found.updates.find((u) => GONE.test(u.type)) ?? (RETRACTED.test(found.title) ? { type: 'retraction', doi: '' } : undefined)
