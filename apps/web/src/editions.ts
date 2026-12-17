// Which edition of a paper counts: the earliest at a conference or in a journal, whatever came before it as a preprint (ResNet is CVPR 2016,
// not arXiv 2015) or after it as a reprint (AlexNet is NeurIPS 2012, not CACM 2017); one that's only a preprint is of the preprint's year.
// (The user's rule, 2026-12-17.) OpenAlex has a paper's editions in two ways: places in one record, where the year is told by the name or
// the address of one ("NIPS2012_0534.pdf", "ICLR 2015: accepted papers"); or records of their own, of the same title and authors.
// Nothing is asked here (related.ts does). Not known to the records (some of ICLR's): the preprint's year stays.
import type { Kind } from './verify/list'

export type Edition = { year: number | null; venue: string; kind: Kind; doi: string; url: string; published: boolean }
type Place = { landing_page_url?: string | null; raw_source_name?: string | null; source?: { display_name?: string; type?: string } | null }
/** What of a record is read here */
export type Record$ = { doi?: string | null; publication_year?: number | null; type?: string; primary_location?: Place | null; locations?: Place[] }

const KINDS: Record<string, Kind> = { article: 'journal', review: 'journal', letter: 'journal', editorial: 'journal', 'conference-paper': 'conference', preprint: 'preprint', book: 'book', 'book-chapter': 'book', dissertation: 'thesis', report: 'report', dataset: 'data', software: 'software' }
const NAMES: Record<string, string> = { nips: 'NeurIPS', neurips: 'NeurIPS' }
// (conferences told by their letters, with the year beside them)
const CONFERENCE = /(?<![a-z])(nips|neurips|iclr|icml|aistats|uai|colt|aaai|ijcai|cvpr|iccv|eccv|wacv|bmvc|miccai|siggraph|acl|emnlp|naacl|eacl|coling|interspeech|icassp|kdd|www|wsdm|sigir|cikm|recsys|sigmod|vldb|icde|osdi|sosp|nsdi|eurosys|sigcomm|infocom|mobicom|isca|micro|asplos|hpca|pldi|popl|oopsla|icse|fse|stoc|focs|soda|crypto|eurocrypt|ccs|ndss|usenix|chi|uist|icra|iros|rss|corl)[\s._'’-]{0,3}((?:19|20)\d\d)(?!\d)/i
const ADDRESS = /(?:papers?|files|hash|proceedings|conference|content)[^\d]{0,12}((?:19|20)\d\d)(?!\d)/i
const PREPRINT = /^10\.(?:48550|1101|2139|26434|21203|31219|20944|5281)\//
const plain = (s = '') => s.replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ').trim()
/** Some are named twice over, "A/Proceedings - A"; some all in small letters */
export const venueOf = (s = '') => {
  const all = plain(s), one = all.length > 40 ? all.split(/\s*\/\s*(?=proceedings)/i)[0]! : all
  return one === one.toLowerCase() ? one.replace(/(^|\s)(?!(?:of|the|and|in|on|for)\s)\p{L}/gu, (c) => c.toUpperCase()) : one
}
const doiOf = (s?: string | null) => /^https?:\/\/(?:dx\.)?doi\.org\/(.+)$/i.exec(s ?? '')?.[1] ?? ''
const webOf = (s?: string | null) => (/^https?:\/\//i.test(s ?? '') ? s! : '')
const said = (p: Place) => `${p.raw_source_name ?? ''} ${p.landing_page_url ?? ''}`
function yearIn(p: Place): number | null {
  const told = CONFERENCE.exec(said(p))?.[2] ?? ADDRESS.exec(said(p))?.[1] ?? (p.raw_source_name && !/^https?:/i.test(p.raw_source_name) ? /(?<!\d)((?:19|20)\d\d)(?!\d)/.exec(p.raw_source_name)?.[1] : undefined)
  return told ? Number(told) : null
}
const isPlace = (p?: Place | null) => p?.source?.type === 'conference' || p?.source?.type === 'journal'

/** The editions one record tells of, its own first */
export function editionsOf(w: Record$): Edition[] {
  const doi = doiOf(w.doi), first = w.primary_location, kind = KINDS[w.type ?? ''] ?? 'other', year = w.publication_year ?? null, stored = first?.source?.type === 'repository'
  // (a preprint's DOI and no place it came out in: its date is the preprint's, whatever kind it's said to be)
  const published = kind !== 'preprint' && !stored && (!PREPRINT.test(doi) || isPlace(first)), archive = plain(first?.source?.display_name)
  const own: Edition = {
    year: (published && isPlace(first) && PREPRINT.test(doi) && yearIn(first!)) || year, kind, doi, published, url: doi ? `https://doi.org/${doi}` : webOf(first?.landing_page_url),
    venue: stored && !/arxiv|biorxiv|medrxiv|ssrn|chemrxiv/i.test(archive) ? '' : venueOf(archive), // (a university's archive isn't where it came out)
  }
  const others = (w.locations ?? []).flatMap((p): Edition[] => {
    const at = CONFERENCE.exec(said(p)), y = yearIn(p)
    if (!y || (!at && !isPlace(p)) || (year && Math.abs(y - year) > 15) || (isPlace(first) && p.landing_page_url === first!.landing_page_url)) return []
    const d = doiOf(p.landing_page_url)
    return [{ year: y, kind: at || p.source?.type === 'conference' ? 'conference' : 'journal', venue: isPlace(p) ? venueOf(p.source!.display_name) : at ? NAMES[at[1]!.toLowerCase()] ?? at[1]!.toUpperCase() : '', doi: PREPRINT.test(d) ? '' : d, url: webOf(p.landing_page_url), published: true }]
  })
  return [own, ...others]
}

/** The one that counts, of all that are known; books, theses and the like as they are */
export function firstOf(all: Edition[]): Edition {
  const own = all[0]!
  if (['book', 'thesis', 'report', 'data', 'software'].includes(own.kind)) return own
  const out = all.filter((e) => e.published && e.year && (e.kind === 'journal' || e.kind === 'conference'))
  if (!out.length) return own
  const year = Math.min(...out.map((e) => e.year!)), then = out.filter((e) => e.year === year)
  // (of one year: the record's own, else one that says where, and has a DOI)
  return then.includes(own) && own.venue ? own : [...then].sort((a, b) => Number(!!b.venue) - Number(!!a.venue) || Number(!!b.doi) - Number(!!a.doi))[0]!
}
