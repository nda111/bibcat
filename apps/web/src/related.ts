// What a paper stands on (the works it cites) and what came after it (those that cite it), from OpenAlex: asked right from the browser,
// and only as the person opens it. What's sent is the paper's DOI (or, without one, its title), then OpenAlex's own number for it.
//
// Tried 2026-12-17 on some twenty papers. OpenAlex has nearly all of them, sorts either list by citations or date and gives it by the
// page, and lets what it gives be kept and shown (CC0); without a key it answers 1,000 list questions a day from one address. Semantic
// Scholar hasn't several publishers' reference lists at all, can't sort those that cite a paper, and without a key often says no: asked
// only when OpenAlex can't be, or hasn't the paper, and for one thing more: now and then OpenAlex has two works' records in one
// ("Attention Is All You Need" cites microfluidics there). That shows in works cited that came out years after the paper; then only those
// Semantic Scholar has too are taken (`mixed`).
import { familyOf } from './verify/names'
import { editionsOf, firstOf, type Edition, type Record$ } from './editions'
import { identify } from './lookup'
import type { Item } from './library'
import { keep, keepEditions, keptEditions, keptOf, roundNow } from './related-kept'
import { fits, isIt, letters, type Found } from './verify/compare'
import type { Kind } from './verify/list'
import { ask, parted, Unanswered } from './verify/lookup'
import { referenceOf } from './verify/reference'

export type Work = {
  /** OpenAlex's (W…), or Semantic Scholar's (s2:…) */
  id: string
  title: string; /** the first thirty */ authors: string[]; /** how many there are */ people: number; year: number | null; venue: string; kind: Kind
  /** (the year, venue, DOI and address of the edition that counts: editions.ts) */ doi: string; url: string; /** how often it's cited */ cited: number
  /** its record's own DOI, where the edition that counts has another or none: what's known of it is asked by this */ record?: string
  // (for the drawing: what it's about, and what it cites itself, as OpenAlex's numbers; they come with the rest at no further asking)
  topics?: { id: string; name: string; field: string }[]; keywords?: string[]; refs?: number[]
}
export type Which = 'refs' | 'cites'
export type Order = 'cited' | 'year'
/** One list, as far as it's been asked for: `count`, all there are; `next`, the page to ask for next (null: that's all, or all that can be had) */
export type Page = { list: Work[]; count: number; next: number | null; /** what was left out, of how many: two works' records in one */ mixed?: { of: number; by: 'both' | 'guess' }; /** more than can be asked for */ cut?: boolean; /** its publisher doesn't let it be shown */ withheld?: boolean }
export type Entry = { work: Work; /** pdf: OpenAlex didn't know it, its list of references was read from its PDF (related-pdf.ts) */ from: 'openalex' | 'semantic' | 'pdf'; at: number; lists: Partial<Record<`${Which} ${Order}`, Page>> }
/** A paper to ask about: one of the library's, or one found */
export type Source = { item: Item } | { work: Work }

/** Why there's nothing to show: no DOI nor title; not known there; no network; asked too often today (`until`: when it may be again); no answer */
export class Trouble extends Error {
  constructor(public why: 'nothing' | 'unknown' | 'offline' | 'limit' | 'failed', public until?: number) { super(why) }
}

// ---- OpenAlex
const SITE = 'https://api.openalex.org', EACH = 50, MOST = 10_000
export const FIELDS = 'id,doi,display_name,publication_year,type,cited_by_count,primary_location,locations,authorships,topics,keywords,referenced_works'
export type Raw = Record$ & {
  id: string; display_name?: string | null; cited_by_count?: number
  authorships?: { author?: { display_name?: string } }[]; topics?: { id: string; display_name: string; field?: { display_name: string } }[]; keywords?: { display_name: string }[]; referenced_works?: string[]
}
const plain = (s = '') => s.replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ').trim()
/** A work as of this edition of it */
const asOf = (w: Work, e: Edition, own: string): Work => ({ ...w, year: e.year, venue: e.venue, kind: e.kind, doi: e.doi, url: e.doi ? `https://doi.org/${e.doi}` : e.url || w.url, ...(own && own.toLowerCase() !== e.doi.toLowerCase() && { record: own }) })
export function fromOpenAlex(w: Raw): Work {
  const own = (w.doi ?? '').replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, ''), id = w.id.split('/').at(-1)!
  return asOf({
    id, title: plain(w.display_name ?? ''), authors: (w.authorships ?? []).slice(0, 30).map((a) => a.author?.display_name ?? '').filter(Boolean), people: w.authorships?.length ?? 0,
    year: null, venue: '', kind: 'other', doi: '', url: `https://openalex.org/${id}`, cited: w.cited_by_count ?? 0,
    topics: (w.topics ?? []).map((x) => ({ id: x.id.split('/').at(-1)!, name: x.display_name, field: x.field?.display_name ?? '' })), keywords: (w.keywords ?? []).map((k) => k.display_name),
    refs: (w.referenced_works ?? []).map((r) => Number(r.split('/W').at(-1))),
  }, firstOf(editionsOf(w)), own)
}
/** Questions left for today, as last told (a list is one, a search by title ten) */
let left = 1000
/** What OpenAlex says to a question; null: it has none such */
export async function openAlex<T>(path: string, signal: AbortSignal): Promise<T | null> {
  for (let n = 1; ; n++) {
    signal.throwIfAborted()
    if (!navigator.onLine) throw new Trouble('offline')
    let answer: Response | null = null
    try { answer = await fetch(SITE + path, { signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]), credentials: 'omit', referrerPolicy: 'no-referrer' }) } catch { signal.throwIfAborted() }
    if (answer?.headers.get('x-ratelimit-remaining')) left = Number(answer.headers.get('x-ratelimit-remaining'))
    if (answer?.ok) { try { return (await answer.json()) as T } catch { signal.throwIfAborted(); answer = null } }
    if (answer?.status === 404) return null
    // (too many: for today, or only just now; a key asked for, should they come to want one of everyone, is as good as no more today)
    if (answer && [401, 402, 403, 429].includes(answer.status)) {
      const secs = Number(answer.headers.get('x-ratelimit-reset') || answer.headers.get('retry-after')) || 0
      if (answer.status !== 429 || answer.headers.get('x-ratelimit-remaining') === '0' || secs > 60 || n > 1) throw new Trouble('limit', secs ? Date.now() + secs * 1000 : undefined)
    } else if (answer && answer.status < 500) throw new Trouble('failed')
    if (n > 1) throw new Trouble(navigator.onLine ? 'failed' : 'offline')
    await new Promise((r) => setTimeout(r, 1200))
  }
}
const asFound = (w: Work): Found => ({ source: 'semantic', title: w.title, authors: w.authors.map((name) => ({ name, family: familyOf(name) })), year: w.year, venue: w.venue, kind: w.doi.toLowerCase().startsWith('10.48550/arxiv') ? 'arxiv' : w.kind, doi: w.doi, url: w.url, updates: [] })
export { asFound }

// ---- a paper's other editions, in records of their own
const family = (name: string) => letters(name.split(/\s+/).at(-1) ?? '')
const sameWork = (a: { title: string; authors: string[] }, b: { title: string; authors: string[] }) => letters(a.title) === letters(b.title) && (!a.authors.length || !b.authors.length || a.authors.some((x) => b.authors.some((y) => family(x) === family(y))))
/** Those that may well have come out elsewhere: only a preprint as far as its record says, and cited; or cited by some from before its year; or in a
 *  journal that prints again what conferences had, or with a preprint beside it */
const unsure = (w: Work, earlier: Map<number, number>) => letters(w.title).length > 11 && (w.kind === 'preprint' || (!w.venue && w.kind !== 'book') ? w.cited >= 50 : w.kind === 'journal' && ((earlier.get(Number(w.id.slice(1))) ?? 0) > 1 || /communications of the acm|transactions on/i.test(w.venue)))
const FEW = 25, SPARE = 150
let queue: { works: Work[]; done: (found: Map<string, Edition>) => void }[] = [], soon = 0
/** Asked together, whoever wants to know in the same moment (a paper's two lists): one question for as many as 25 titles */
function editions(works: Work[], signal: AbortSignal): Promise<Map<string, Edition>> {
  return new Promise((done) => {
    queue.push({ works, done })
    clearTimeout(soon)
    soon = window.setTimeout(() => {
      const all = queue
      queue = []
      const some = [...new Map(all.flatMap((q) => q.works).map((w) => [w.id, w])).values()].sort((a, b) => b.cited - a.cited).slice(0, FEW), out = new Map<string, Edition>()
      const titles = some.map((w) => `"${w.title.replace(/[^\p{L}\p{N}\s-]+/gu, ' ').replace(/\s+/g, ' ').trim()}"`)
      const got = some.length && left > SPARE ? openAlex<{ results: Raw[] }>(`/works?filter=title.search:${encodeURIComponent(titles.join('|'))},cited_by_count:>10&sort=cited_by_count:desc&per-page=100&select=id,doi,display_name,publication_year,type,cited_by_count,primary_location,locations,authorships`, AbortSignal.timeout(12_000)) : Promise.resolve(null)
      got.then((answer) => {
        if (!answer) return
        const records = answer.results.map((raw) => ({ raw, as: fromOpenAlex(raw) }))
        for (const w of some) {
          const same = records.filter((x) => x.as.id === w.id || sameWork(w, x.as)), own = same.find((x) => x.as.id === w.id)
          // (its own record first: it's the one that stays, if nothing else is known to have come out)
          if (own) out.set(w.id, firstOf([own, ...same.filter((x) => x !== own)].flatMap((x) => editionsOf(x.raw))))
        }
        void keepEditions(out)
      }).catch(() => { /* (the years stay as their records have them) */ }).finally(() => all.forEach((q) => q.done(out)))
    }, 350)
    signal.addEventListener('abort', () => done(new Map()), { once: true })
  })
}
/** Works each as of the edition that counts, as far as it can be told; the same one found twice (its preprint's record beside it) once */
async function settled(works: Work[], around: Work[], signal: AbortSignal): Promise<Work[]> {
  const earlier = new Map<number, number>(), year = new Map([...works, ...around].map((w) => [Number(w.id.slice(1)), w.year ?? 0]))
  for (const w of [...works, ...around]) for (const r of w.refs ?? []) if (w.year && w.year < (year.get(r) ?? 0)) earlier.set(r, (earlier.get(r) ?? 0) + 1)
  const doubtful = works.filter((w) => unsure(w, earlier)), known = await keptEditions(doubtful.map((w) => w.id)), rest = doubtful.filter((w) => !known.has(w.id))
  if (rest.length) for (const [id, e] of await editions(rest, signal)) known.set(id, e)
  signal.throwIfAborted()
  const out: Work[] = [], at = new Map<string, number>()
  for (const was of works) {
    const e = known.get(was.id), w = e ? asOf(was, e, was.record ?? was.doi) : was, k = letters(w.title), there = at.get(k)
    if (there === undefined || k.length < 12 || !sameWork(out[there]!, w)) { at.set(k, out.length); out.push(w); continue }
    // (the one cited more stays, as the one that counts of the two; what either cites, both do)
    const a = out[there]!, [more$, less] = a.cited >= w.cited ? [a, w] : [w, a], rank = (x: Work) => (x.kind === 'preprint' ? 1 : 0) * 10_000 + (x.year ?? 9999), first = rank(less) < rank(more$) ? less : more$
    out[there] = { ...more$, year: first.year, venue: first.venue, kind: first.kind, doi: first.doi, url: first.url, record: more$.record ?? (more$.doi !== first.doi ? more$.doi : undefined), refs: [...new Set([...(more$.refs ?? []), ...(less.refs ?? [])])] }
  }
  return out
}

// ---- Semantic Scholar
type Paper = { paperId: string | null; title?: string | null; year?: number | null; venue?: string; citationCount?: number | null; externalIds?: { DOI?: string; ArXiv?: string } | null; authors?: { name: string }[]; publicationTypes?: string[] | null; journal?: { name?: string } | null }
const PAPER = 'title,year,venue,citationCount,externalIds,authors,publicationTypes,journal'
function fromSemantic(p: Paper): Work {
  const doi = p.externalIds?.DOI ?? '', arxiv = p.externalIds?.ArXiv, types = p.publicationTypes ?? []
  return {
    id: `s2:${p.paperId}`, title: plain(p.title ?? ''), authors: (p.authors ?? []).slice(0, 30).map((a) => a.name), people: p.authors?.length ?? 0, year: p.year ?? null, venue: p.venue || p.journal?.name || '',
    kind: types.includes('Conference') ? 'conference' : types.includes('Book') ? 'book' : types.includes('JournalArticle') ? 'journal' : 'other', doi: doi || (arxiv ? `10.48550/arXiv.${arxiv}` : ''), cited: p.citationCount ?? 0,
    url: doi ? `https://doi.org/${doi}` : arxiv ? `https://arxiv.org/abs/${arxiv}` : `https://www.semanticscholar.org/paper/${p.paperId}`,
  }
}
async function semantic<T>(path: string, signal: AbortSignal) {
  try { return await ask<T>('semantic', `/graph/v1/paper/${path}`, signal) } catch (e) { signal.throwIfAborted(); throw e instanceof Unanswered ? new Trouble(navigator.onLine ? 'failed' : 'offline') : e }
}
const semanticList = async (paper: string, which: Which, from: number, signal: AbortSignal) => {
  const got = await semantic<{ data: { citedPaper?: Paper; citingPaper?: Paper }[] | null; next?: number }>(`${paper}/${which === 'refs' ? 'references' : 'citations'}?fields=${PAPER}&limit=100&offset=${from}`, signal)
  return { works: (got?.data ?? []).map((x) => x.citedPaper ?? x.citingPaper!).filter((p) => p?.paperId && p.title).map(fromSemantic), next: got?.next ?? null, withheld: got?.data === null }
}

// ---- which paper it is
/** What identifies it: its DOI (an arXiv number has one); or its title, as it's written */
function nameOf(s: Source): { doi: string; title: string } {
  if ('work' in s) return { doi: (s.work.record ?? s.work.doi).toLowerCase(), title: s.work.title }
  const { csl } = s.item, id = [csl.DOI, csl.number, csl.URL].map((x) => { try { return typeof x === 'string' ? identify(x) : null } catch { return null } }).find(Boolean)
  return { doi: id ? (id.kind === 'doi' ? id.doi : `10.48550/arxiv.${id.id}`).toLowerCase() : '', title: String(csl.title ?? '').trim() }
}
const titled = (title: string) => `title ${letters(title)}`
/** Whether there's anything to ask about it by, and what that is */
export const askedBy = (s: Source) => { const n = nameOf(s); return n.doi ? 'doi' as const : letters(n.title).length > 5 ? 'title' as const : null }

async function inOpenAlex(s: Source, signal: AbortSignal): Promise<Work | null> {
  if ('work' in s && s.work.id.startsWith('W')) return s.work
  const { doi, title } = nameOf(s)
  if (doi) {
    const it = await openAlex<Raw>(`/works/doi:${encodeURIComponent(doi)}?select=${FIELDS}`, signal)
    if (it) return (await settled([fromOpenAlex(it)], [], signal))[0]!
  }
  const words = title.replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
  if (letters(title).length < 6) return null
  const look = async (w: string) => (await openAlex<{ results: Raw[] }>(`/works?filter=title.search:${encodeURIComponent(w)}&sort=cited_by_count:desc&per-page=8&select=${FIELDS}`, signal))?.results.map(fromOpenAlex) ?? []
  let some = await look(words)
  if (!some.length && parted(words)) some = await look(parted(words).replace(/-/g, ' '))
  if ('work' in s) return some.find((w) => letters(w.title) === letters(title) && (!w.year || !s.work.year || Math.abs(w.year - s.work.year) < 3)) ?? null
  const ref = referenceOf(s.item)
  return some.find((w) => { const fit = fits(ref, asFound(w)); return fit.title === 'same' && isIt(fit, ref) && fit.year !== false }) ?? null
}
async function inSemantic(s: Source, signal: AbortSignal): Promise<Work | null> {
  if ('work' in s && s.work.id.startsWith('s2:')) return s.work
  const { doi, title } = nameOf(s), arxiv = /^10\.48550\/arxiv\.(.+)$/i.exec(doi)?.[1]
  const it = doi ? await semantic<Paper>(`${arxiv ? `ARXIV:${arxiv}` : `DOI:${encodeURIComponent(doi)}`}?fields=${PAPER}`, signal) : (await semantic<{ data: Paper[] }>(`search/match?query=${encodeURIComponent(title.replace(/[^\p{L}\p{N}]+/gu, ' ').trim())}&fields=${PAPER}`, signal))?.data?.[0]
  return it?.paperId && (doi || letters(it.title ?? '') === letters(title)) ? fromSemantic(it) : null
}

/** The same wanted by two at once (the list, the drawing): asked for once. One that no longer wants it lets go; what comes is kept all the same */
const flying = new Map<string, Promise<unknown>>()
function once<T>(key: string, signal: AbortSignal, run: (signal: AbortSignal) => Promise<T>): Promise<T> {
  let on = flying.get(key) as Promise<T> | undefined
  if (!on) { on = run(new AbortController().signal).finally(() => flying.delete(key)); on.catch(() => {}); flying.set(key, on) }
  return new Promise<T>((done, fail) => { if (signal.aborted) return fail(signal.reason as Error); signal.addEventListener('abort', () => fail(signal.reason as Error), { once: true }); on.then(done, fail) })
}
/** The paper, as OpenAlex (or, that failing, Semantic Scholar) has it; its lists asked for apart (more). As it's kept, if it is and isn't to be found `anew` */
export function find(s: Source, signal: AbortSignal, anew = false): Promise<Entry> {
  const name = nameOf(s), known = 'work' in s ? s.work.id : name.doi || titled(name.title)
  return once(`find ${roundNow()} ${known} ${'item' in s && s.item.id} ${anew}`, signal, (all) => findNow(s, name, known, all, anew))
}
async function findNow(s: Source, name: { doi: string; title: string }, known: string, signal: AbortSignal, anew: boolean): Promise<Entry> {
  const round = roundNow()
  if (!('work' in s) && !askedBy(s)) throw new Trouble('nothing')
  const kept = anew ? undefined : await keptOf(known)
  if (kept) return kept
  let trouble: unknown = null
  for (const [from, look] of [['openalex', inOpenAlex], ['semantic', inSemantic]] as const) {
    try {
      const work = await look(s, signal)
      if (!work) continue
      const entry: Entry = { work, from, at: Date.now(), lists: {} }
      names.set(entry.work.id, [...(names.get(entry.work.id) ?? []), known])
      rounds.set(entry.work.id, round)
      return entry
    } catch (e) {
      signal.throwIfAborted()
      // (the first one's is told: it's the one that matters)
      trouble ??= e
      if (e instanceof Trouble && e.why === 'offline') break
    }
  }
  // (not known there: its list of references, from its PDF, if it has one)
  if ((!trouble || (trouble instanceof Trouble && trouble.why === 'unknown')) && 'item' in s && s.item.files.some((f) => /\.pdf$/i.test(f.name))) {
    const { fromPdf } = await import('./related-pdf'), entry = await fromPdf(s.item, signal).catch(() => null)
    if (entry) return entry
  }
  throw trouble ?? new Trouble('unknown')
}
const names = new Map<string, string[]>(), rounds = new Map<string, number>()

// ---- its lists
export const bySort = (list: Work[], order: Order) => [...list].sort(order === 'cited' ? (a, b) => b.cited - a.cited : (a, b) => (b.year ?? 0) - (a.year ?? 0) || b.cited - a.cited)
const without = (list: Work[], there: Work[]) => { const ids = new Set(there.map((w) => w.id)); return list.filter((w) => !ids.has(w.id) && ids.add(w.id)) }
/** Works said to be cited that came out well after the paper: so many only where another's record is in it too */
const late = (work: Work, list: Work[]) => (work.year ? list.filter((w) => w.year && w.year > work.year! + 1) : [])
const isMixed = (work: Work, list: Work[]) => { const n = late(work, list).length; return n >= 3 && n >= list.length * 0.05 }

/** One list, with the next page of it (or its first): kept with the rest. The same page as before: there's no more */
export function more(entry: Entry, which: Which, order: Order, signal: AbortSignal, /** its first page, if that's here already */ first = false): Promise<Page> {
  const had = entry.lists[`${which} ${order}`]
  if (had && (first || had.next === null)) return Promise.resolve(had)
  return once(`more ${roundNow()} ${entry.at} ${entry.work.id} ${which} ${order} ${had?.next ?? 1}`, signal, (all) => moreNow(entry, which, order, all))
}
async function moreNow(entry: Entry, which: Which, order: Order, signal: AbortSignal): Promise<Page> {
  const key = `${which} ${order}` as const, had = entry.lists[key], other = entry.lists[`${which} ${order === 'cited' ? 'year' : 'cited'}`]
  const put = (page: Page) => { entry.lists[key] = page; void keep(entry, names.get(entry.work.id) ?? [], rounds.get(entry.work.id) ?? roundNow()); return page }
  // (all of it here in the other order: sorted here)
  if (!had && other && other.next === null && !other.cut) return put({ ...other, list: bySort(other.list, order) })
  if (entry.from === 'semantic') {
    const got = await semanticList(entry.work.id.slice(3), which, had?.next ?? 0, signal), list = [...(had?.list ?? []), ...without(got.works, had?.list ?? [])]
    return put({ list: which === 'refs' || got.next === null ? bySort(list, order) : list, count: got.next === null ? list.length : Math.max(list.length, which === 'cites' ? entry.work.cited : 0), next: got.next, ...(got.withheld && { withheld: true }) })
  }
  const page = had?.next ?? 1
  const ask$ = async (n: number, each: number) => await openAlex<{ meta: { count: number }; results: Raw[] }>(`/works?filter=${which === 'refs' ? 'cited_by' : 'cites'}:${entry.work.id}&sort=${order === 'cited' ? 'cited_by_count:desc' : 'publication_date:desc'}&per-page=${each}&page=${n}&select=${FIELDS}`, signal) ?? { meta: { count: 0 }, results: [] }
  const each = which === 'refs' ? 100 : EACH, got = await ask$(page, each), works = got.results.map(fromOpenAlex), count = got.meta.count
  const all = page === 1 ? await settled(works, entry.lists['refs cited']?.list ?? entry.lists['cites cited']?.list ?? [], signal) : works, joined = [...(had?.list ?? []), ...without(all, had?.list ?? [])], list = order === 'year' ? bySort(joined, 'year') : joined
  const next = page * each < count && works.length ? ((page + 1) * each <= MOST ? page + 1 : null) : null
  if (which === 'refs' && page === 1 && isMixed(entry.work, list)) {
    // (the rest of it too, so as to know all there is, then what both have)
    const rest = next ? (await ask$(2, each)).results.map(fromOpenAlex) : [], whole = [...list, ...without(rest, list)]
    // (not waited for long: it often says no)
    const soon = AbortSignal.any([signal, AbortSignal.timeout(9_000)]), doi = entry.work.record ?? entry.work.doi, arxiv = /^10\.48550\/arxiv\.(.+)$/i.exec(doi)?.[1]
    const theirs = doi ? await semanticList(arxiv ? `ARXIV:${arxiv}` : `DOI:${encodeURIComponent(doi)}`, 'refs', 0, soon).catch(() => null) : null
    signal.throwIfAborted()
    const titles = new Set(theirs?.works.map((w) => letters(w.title))), dois = new Set(theirs?.works.map((w) => w.doi.toLowerCase()).filter(Boolean))
    const both = whole.filter((w) => titles.has(letters(w.title)) || (w.doi && dois.has(w.doi.toLowerCase())) || (w.record && dois.has(w.record.toLowerCase()))), after = new Set(late(entry.work, whole)), by = both.length >= 5 ? 'both' : 'guess'
    // (it can't tell: what's of no field the paper is of goes, with what came out after it)
    const fields = new Set(entry.work.topics?.map((x) => x.field)), near = (w: Work) => !fields.size || !w.topics?.length || w.topics.some((x) => fields.has(x.field))
    const good = by === 'both' ? both : whole.filter((w) => !after.has(w) && near(w))
    const page$: Page = { list: good, count: good.length, next: null, mixed: { of: whole.length, by } }
    // (a guess isn't kept: asked again another time, it may be told)
    if (by === 'guess') { entry.lists[key] = page$; return page$ }
    return put(page$)
  }
  // (all of them here: as many as there are, the doubles one)
  return put({ list, count: next === null && page * each < MOST ? list.length : count, next, ...(next === null && list.length < count && page * each >= MOST - each && { cut: true }), ...(had?.mixed && { mixed: had.mixed }) })
}

// ---- a collection's papers
const together = new Map<string, Work | null>() // (by DOI, for as long as the page is open, and no one signs out)
let togetherOf = 0
/** Those of the library that OpenAlex knows by their DOIs, asked for fifty at a time; `left`: how many have none, or aren't known */
export const findAll = (items: Item[], signal: AbortSignal) => once(`all ${roundNow()} ${items.map((i) => i.id).join(' ')}`, signal, (all) => findAllNow(items, all))
async function findAllNow(items: Item[], signal: AbortSignal): Promise<{ works: Work[]; left: number }> {
  if (togetherOf !== roundNow()) { together.clear(); togetherOf = roundNow() }
  const dois = [...new Set(items.map((item) => nameOf({ item }).doi).filter((d) => d && !/[,|!]/.test(d)))], todo = dois.filter((d) => !together.has(d)), round = roundNow()
  for (let k = 0; k < todo.length; k += EACH) {
    const some = todo.slice(k, k + EACH), got = await openAlex<{ results: Raw[] }>(`/works?filter=doi:${some.map(encodeURIComponent).join('|')}&per-page=100&select=${FIELDS}`, signal)
    if (round !== roundNow()) throw new Trouble('failed')
    for (const d of some) together.set(d, null)
    const found = await settled((got?.results ?? []).map(fromOpenAlex), [], signal), other = found.filter((w) => !some.includes((w.record ?? w.doi).toLowerCase()))
    for (const w of found) together.set((w.record ?? w.doi).toLowerCase(), w)
    // (one it has under another DOI of the same paper: which it is, if there's only one it can be)
    const none = some.filter((d) => !together.get(d))
    if (other.length === 1 && none.length === 1) together.set(none[0]!, other[0]!)
  }
  const works = [...new Map(dois.flatMap((d) => { const w = together.get(d); return w ? [[w.id, w] as const] : [] })).values()]
  return { works, left: items.length - works.length }
}

// ---- the field round a paper: two steps out (the Field view, strands.ts)
type WithAbstract = Raw & { abstract_inverted_index?: Record<string, number[]> | null }
const told = (w: WithAbstract) => { const a = w.abstract_inverted_index; if (!a) return ''; const at: string[] = []; for (const [word, places] of Object.entries(a)) for (const p of places) at[p] = word; return at.filter(Boolean).join(' ') }
const fields = new Map<string, Promise<(Work & { abstract?: string })[]>>()
/** All that's known round a paper two steps out: what it cites and what cites it (its lists' first pages), the works these lean on most, and
 *  the most cited that cite what's on either side of it. Three questions more than its lists, 3 of the day's 1,000; the abstracts come
 *  with them (strands.ts learns a field's short forms from them). Kept while the page is open */
export function wide(entry: Entry, signal: AbortSignal): Promise<(Work & { abstract?: string })[]> {
  const key = `${roundNow()} ${entry.work.id}`
  if (!fields.has(key)) {
    const got = (async () => {
      const all = new AbortController().signal, [refs, cites] = await Promise.all([more(entry, 'refs', 'cited', all, true), more(entry, 'cites', 'cited', all, true)])
      const known = new Map<string, Work & { abstract?: string }>([[entry.work.id, entry.work], ...[...refs.list, ...cites.list].map((w) => [w.id, w] as const)])
      const ask = async (filter: string, extra = '') => (await openAlex<{ results: WithAbstract[] }>(`/works?filter=${filter}${extra}&per-page=100&select=${FIELDS},abstract_inverted_index`, all))?.results ?? []
      const leanedOn = new Map<number, number>()
      for (const w of known.values()) for (const r of w.refs ?? []) leanedOn.set(r, (leanedOn.get(r) ?? 0) + 1)
      const most = (ids: string[]) => [...ids].sort((a, b) => (leanedOn.get(Number(b.slice(1))) ?? 0) - (leanedOn.get(Number(a.slice(1))) ?? 0)).slice(0, 50).join('|')
      const shared = [...leanedOn].sort((a, b) => b[1] - a[1]).map(([r]) => `W${r}`).filter((id) => !known.has(id)).slice(0, 100)
      const sorted = '&sort=cited_by_count:desc'
      const answers = await Promise.all([
        shared.length ? ask(`openalex:${shared.join('|')}`) : [],
        cites.list.length ? ask(`cites:${most(cites.list.map((w) => w.id))}`, sorted) : [],
        refs.list.length ? ask(`cites:${most(refs.list.map((w) => w.id))}`, sorted) : [],
      ])
      for (const raw of answers.flat()) if (!known.has(raw.id.split('/').at(-1)!)) known.set(raw.id.split('/').at(-1)!, { ...fromOpenAlex(raw), abstract: told(raw) })
      return [...known.values()]
    })()
    got.catch(() => fields.delete(key))
    fields.set(key, got)
  }
  const on = fields.get(key)!
  return new Promise((done, fail) => { if (signal.aborted) return fail(signal.reason as Error); signal.addEventListener('abort', () => fail(signal.reason as Error), { once: true }); on.then(done, fail) })
}
/** Those shown, each as of the edition that counts (one question for all: editions.ts) */
export const asShown = (works: Work[], signal: AbortSignal) => settled(works, [], signal)
