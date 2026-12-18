// A reference made from what identifies it: a DOI (or an address with one in it), an arXiv number. Looked up where DOIs are
// registered, Crossref first and then DataCite (which has arXiv's): only the identifier is sent, nothing else of the library.
import { clean, type Csl } from './library'
import { bookOf, isSeries } from './verify/series'

export type Identifier = { kind: 'doi'; doi: string } | { kind: 'arxiv'; id: string }

/** What a line of text identifies, if anything: a DOI, doi.org addresses, arXiv numbers and arXiv's addresses */
export function identify(text: string): Identifier | null {
  const s = text.trim()
  const arxiv = /(?:arxiv\.org\/(?:abs|pdf)\/|arxiv:\s*)?(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?$/i.exec(s) ?? /^(?:arxiv:\s*)?([a-z-]+(?:\.[A-Z]{2})?\/\d{7})(?:v\d+)?$/i.exec(s)
  if (arxiv && (/arxiv/i.test(s) || /^\d{4}\.\d{4,5}(v\d+)?$/.test(s))) return { kind: 'arxiv', id: arxiv[1]! }
  const doi = /\b(10\.\d{4,9}\/[^\s"<>]+)/.exec(decodeURIComponent(s))
  if (doi) {
    const d = doi[1]!.replace(/[.,;)\]]+$/, '')
    const fromArxiv = /^10\.48550\/arxiv\.(.+)$/i.exec(d)
    return fromArxiv ? { kind: 'arxiv', id: fromArxiv[1]! } : { kind: 'doi', doi: d }
  }
  return null
}

/** The number in what arXiv prints up a first page's margin, taken for a title by some program ("arXiv:2508.10104v1 [cs.CV] 13 Aug 2025"); null: a title like any other */
export const stampOf = (title?: string): string | null => /^\s*arxiv\s*:\s*(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?\/\d{7})(?:v\d+)?(?:\s*\[[\w.-]+\])?(?:\s+\d{1,2}\s+\p{L}{3,9}\.?\s+\d{4})?\s*$/iu.exec(title ?? '')?.[1] ?? null
const known = (s: unknown) => { try { return typeof s === 'string' ? identify(s) : null } catch { return null } }
/** What identifies a reference: its DOI; or its arXiv number, in its number, its address, or (a stamp) its title */
export function idOf(csl: Csl): Identifier | null {
  const stamp = stampOf(csl.title)
  return known(csl.DOI) ?? [csl.number, csl.URL].map(known).find((i) => i?.kind === 'arxiv') ?? (stamp ? { kind: 'arxiv', id: stamp } : null)
}
/** The same, as a word to compare by */
export const idKey = (csl: Csl) => { const i = idOf(csl); return i && (i.kind === 'doi' ? i.doi : `arxiv ${i.id}`).toLowerCase() }
/** A reference as it's registered, by what identifies it, over what was told of it; null: not found. `told`: without a title that's a stamp */
export async function asRegistered(csl: Csl, signal?: AbortSignal): Promise<Csl | null> {
  const id = idOf(csl), found = id && (await lookUp(id, signal).catch(() => null))
  return found ? clean({ ...csl, ...found }) : null
}
/** Without a title that's only a stamp; its number kept */
export function unstamped(csl: Csl): Csl {
  const id = stampOf(csl.title)
  if (!id) return csl
  const { title: _, ...rest } = csl
  return clean({ ...rest, ...(!rest.number && { number: `arXiv:${id}` }), ...(!rest.URL && { URL: `https://arxiv.org/abs/${id}` }) })
}

// What of CSL is kept: the variables citation styles know (what else the registries send, their reference lists and records, isn't)
const FIELDS = new Set(['type', 'title', 'title-short', 'author', 'editor', 'translator', 'issued', 'accessed', 'container-title', 'container-title-short', 'collection-title',
  'volume', 'issue', 'page', 'number', 'edition', 'publisher', 'publisher-place', 'event-title', 'event-place', 'genre', 'DOI', 'URL', 'ISBN', 'ISSN', 'PMID', 'PMCID', 'abstract', 'language', 'note', 'number-of-pages', 'archive', 'archive_location'])
const PERSON = new Set(['family', 'given', 'literal', 'suffix', 'dropping-particle', 'non-dropping-particle', 'comma-suffix', 'static-ordering', 'parse-names'])
export function tidy(csl: Record<string, unknown>): Csl {
  const out: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(csl)) if (FIELDS.has(k)) out[k] = v
  if (typeof out.ISSN === 'object' && Array.isArray(out.ISSN)) out.ISSN = out.ISSN[0]
  if (typeof out.ISBN === 'object' && Array.isArray(out.ISBN)) out.ISBN = out.ISBN[0]
  if (Array.isArray(out['container-title'])) Object.assign(out, inBook(out['container-title'] as string[], String(out.type ?? '')))
  if (Array.isArray(out.title)) out.title = out.title[0]
  // (people: their names alone, not what else a registry keeps of them: affiliations, their order, their ORCID)
  for (const k of ['author', 'editor', 'translator']) if (Array.isArray(out[k])) out[k] = (out[k] as Record<string, unknown>[]).map((n) => (typeof n !== 'object' || !n ? n : Object.fromEntries(Object.entries(n).flatMap(([p, v]) => (PERSON.has(p) ? [[p, v]] : p === 'name' && !n.family && !n.literal ? [['literal', v]] : [])))))
  if (typeof out.abstract === 'string') out.abstract = out.abstract.replace(/<\/?jats:[^>]+>/g, '').replace(/\s+/g, ' ').trim()
  if (typeof out.DOI === 'string') out.DOI = out.DOI.toLowerCase()
  return clean(out as Csl)
}

const MEETING = /proceedings|conference|workshop|symposium|lecture notes in (?:computer science|artificial intelligence|bioinformatics)|communications in computer and information/i
/** Where it came out, of the names there are for that: the book, and the series it's in apart */
function inBook(names: string[], type: string) {
  const book = bookOf(names, type), series = names.find((n) => n !== book)
  return { 'container-title': book, ...(series && { 'collection-title': series }) }
}

const CSL = 'application/vnd.citationstyles.csl+json'
async function fromCrossref(doi: string, signal?: AbortSignal) {
  const r = await fetch(`https://api.crossref.org/works/${encodeURIComponent(doi)}/transform/${CSL}`, { signal, referrerPolicy: 'no-referrer' })
  if (!r.ok) return null
  const said = (await r.json()) as Record<string, unknown>, named = said['container-title']
  // (as CSL it names one place only, a chapter's series and not its book ("Lecture Notes in Computer Science", for ECCV's): the book's name
  // is in the record itself)
  if (typeof named === 'string' && (isSeries(named) || /chapter/.test(String(said.type)))) {
    const full = await fetch(`https://api.crossref.org/works/${encodeURIComponent(doi)}`, { signal, referrerPolicy: 'no-referrer' }).then((x) => (x.ok ? x.json() : null)).catch(() => null) as { message?: { 'container-title'?: string[]; type?: string } } | null
    signal?.throwIfAborted()
    const names = full?.message?.['container-title']
    if (Array.isArray(names) && names.length > 1) Object.assign(said, inBook(names, full!.message!.type ?? ''), names.some((n) => MEETING.test(n)) && { type: 'paper-conference' })
  }
  return tidy(said)
}
async function fromDatacite(doi: string, signal?: AbortSignal) {
  const r = await fetch(`https://api.datacite.org/dois/${CSL}/${encodeURIComponent(doi)}`, { signal, referrerPolicy: 'no-referrer' })
  return r.ok ? tidy(await r.json()) : null
}

/** The reference it identifies; null: it isn't registered (or isn't there) */
export async function lookUp(id: Identifier, signal?: AbortSignal): Promise<Csl | null> {
  if (id.kind === 'arxiv') {
    const found = await fromDatacite(`10.48550/arXiv.${id.id}`, signal)
    return found && { ...found, type: found.type === 'article' ? 'article' : found.type, URL: `https://arxiv.org/abs/${id.id}`, number: `arXiv:${id.id}`, publisher: 'arXiv' }
  }
  return (await fromCrossref(id.doi, signal)) ?? (await fromDatacite(id.doi, signal))
}

/** A DOI written in a PDF (its own record of itself, uncompressed in most; else on its first page): only looked for, not read */
/** What a PDF says it is, in what it says of itself (its metadata: XMP's prism:doi or dc:identifier, its info's /Subject or /DOI), or
 * in its name; not what's in its pages' links (those are mostly to the works it cites) */
export async function doiInPdf(file: Blob & { name?: string }): Promise<Identifier | null> {
  const text = new TextDecoder('latin1').decode(await file.slice(0, 4 * 1024 * 1024).arrayBuffer())
  const meta = /prism:doi>\s*(?:doi:)?(10\.\d{4,9}\/[^<\s]+)/i.exec(text) ?? /dc:identifier>\s*(?:<rdf:\w+>\s*<rdf:li>)?\s*(?:doi:|https?:\/\/doi\.org\/)(10\.\d{4,9}\/[^<\s]+)/i.exec(text)
    ?? /\/(?:DOI|doi)\s*\((10\.\d{4,9}\/[^)\s]+)\)/.exec(text) ?? /\/Subject\s*\([^)]*?(10\.\d{4,9}\/[^;)\s]+)/.exec(text)
  if (meta) return identify(meta[1]!)
  const name = file.name ?? ''
  const named = identify(name.replace(/\.pdf$/i, '').replace(/_/g, '/')) // (a DOI in the name, its slash as _ ; an arXiv number)
  if (named && (named.kind === 'arxiv' || /10\.\d{4,9}\//.test(name.replace(/_/g, '/')))) return named
  const arxiv = /arxiv:\s*(\d{4}\.\d{4,5})/i.exec(/<x:xmpmeta[\s\S]*?<\/x:xmpmeta>/.exec(text)?.[0] ?? '') // (as arXiv's own PDFs say it of themselves)
  return arxiv ? { kind: 'arxiv', id: arxiv[1]! } : null
}

/** A PDF's title and first author, as it says them of itself (its metadata), or as its name has them (CVF's: Author_Title_CONF_YEAR_paper) */
export async function titleOfPdf(file: Blob & { name?: string }): Promise<{ title: string; name: string; year: string } | null> {
  const text = new TextDecoder('latin1').decode(await file.slice(0, 4 * 1024 * 1024).arrayBuffer())
  const unescape = (s: string) => s.replace(/\\([()\\])/g, '$1').trim()
  const meta = /dc:title>\s*<rdf:Alt>\s*<rdf:li[^>]*>([^<]{8,300})</.exec(text)?.[1] ?? (/\/Title\s*\(((?:[^()\\]|\\.){8,300})\)/.exec(text)?.[1] && unescape(/\/Title\s*\(((?:[^()\\]|\\.){8,300})\)/.exec(text)![1]!))
  const author = /dc:creator>\s*<rdf:Seq>\s*<rdf:li[^>]*>([^<]+)</.exec(text)?.[1] ?? /\/Author\s*\(([^)]{2,200})\)/.exec(text)?.[1] ?? ''
  // (a title said by a program that made it, a file's name, or nothing much: not one)
  const good = (t?: string | false) => !!t && /\s/.test(t.trim()) && !/^(microsoft word|untitled|document\d*|.*\.(docx?|tex|pdf|dvi))\b/i.test(t.trim())
  if (good(meta)) return { title: meta as string, name: author.split(/[,;]| and /)[0]!.trim().split(/\s+/).at(-1) ?? '', year: '' }
  const base = (file.name ?? '').replace(/\.pdf$/i, ''), cvf = /^([A-Z][\p{L}'-]*)_(.+?)_(CVPR|ICCV|WACV|ECCV|CVPRW|ICCVW|ACCV)_(\d{4})_paper$/u.exec(base)
  if (cvf) return { title: cvf[2]!.replace(/_/g, ' '), name: cvf[1]!, year: cvf[4]! }
  const words = base.replace(/[_-]+/g, ' ').trim()
  return words.split(/\s+/).length >= 4 ? { title: words, name: '', year: '' } : null
}

/**
 * What a PDF is, as a reference: by what identifies it, said of itself; or found by its title (its metadata's, or its name's), where only
 * one that's it is taken (its title the same, near enough, and its first author too if that's known); or, none, as its title alone.
 */
export async function referenceOfPdf(file: File): Promise<Csl> {
  const id = await doiInPdf(file), csl = id && (await lookUp(id).catch(() => null))
  if (csl) return csl
  const said = await titleOfPdf(file)
  if (said) {
    const { bySearch } = await import('./verify/lookup'), { fits, isIt } = await import('./verify/compare')
    const ref = { title: said.title, authors: said.name, year: said.year, venue: '', doi: '', arxiv: '', text: said.title, kind: 'other' as const }
    for (const source of ['crossref', 'semantic'] as const) {
      const some = await bySearch[source]({ title: said.title, name: said.name, broken: [] }, AbortSignal.timeout(20_000)).catch(() => [])
      const it = some.map((found) => ({ found, fit: fits(ref, found) })).find(({ fit }) => isIt(fit, ref) && fit.title !== 'other' && fit.first !== false)
      const found = it?.found.doi ? await lookUp({ kind: 'doi', doi: it.found.doi }).catch(() => null) : null
      if (found) return found
    }
    return { type: 'article-journal', title: said.title, ...(said.name ? { author: [{ family: said.name }] } : {}), ...(said.year ? { issued: { 'date-parts': [[Number(said.year)]] } } : {}) }
  }
  return { type: 'article-journal', title: file.name.replace(/\.pdf$/i, '') }
}
