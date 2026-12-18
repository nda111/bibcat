// Related works of a paper OpenAlex doesn't know, which has a PDF: its list of references read from that (as pdfcat reads it: pdfrefs/),
// each found at OpenAlex by its DOI (or arXiv number) or its title, a few questions for all; those not found, as the PDF writes them.
// What cites it isn't known so.
import { fileFor } from './sync'
import { authorsOf, yearOf, type Item } from './library'
import { referencesIn } from './pdfrefs/list'
import { pagesOf } from './pdfrefs/source'
import { FIELDS, fromOpenAlex, openAlex, type Entry, type Raw, type Work } from './related'
import { letters } from './verify/compare'

const bare = (t: string) => t.replace(/[^\p{L}\p{N}\s-]+/gu, ' ').replace(/\s+/g, ' ').trim()

export async function fromPdf(item: Item, signal: AbortSignal): Promise<Entry | null> {
  const pdf = item.files.find((f) => /\.pdf$/i.test(f.name)), blob = pdf && (await fileFor(pdf))
  if (!blob) return null
  const refs = referencesIn(await pagesOf(await blob.arrayBuffer()))
  if (!refs.length) return null
  signal.throwIfAborted()
  const byId = new Map<string, Work>(), byTitle = new Map<string, Work>()
  // (by DOI, arXiv's too: 50 a question)
  const ids = [...new Set(refs.map((r) => (r.doi || (r.arxiv && `10.48550/arxiv.${r.arxiv}`)).toLowerCase()).filter(Boolean))]
  for (let k = 0; k < ids.length; k += 50) {
    for (const raw of (await openAlex<{ results: Raw[] }>(`/works?filter=doi:${ids.slice(k, k + 50).map(encodeURIComponent).join('|')}&per-page=50&select=${FIELDS}`, signal))?.results ?? []) {
      const w = fromOpenAlex(raw); byId.set((raw.doi ?? '').replace(/^https:\/\/doi\.org\//, '').toLowerCase(), w)
    }
  }
  // (the rest by their titles: 25 a question)
  const rest = refs.filter((r) => !byId.has((r.doi || (r.arxiv && `10.48550/arxiv.${r.arxiv}`)).toLowerCase()) && letters(r.title).length > 8)
  for (let k = 0; k < rest.length; k += 25) {
    const titles = rest.slice(k, k + 25).map((r) => `"${bare(r.title)}"`)
    for (const raw of (await openAlex<{ results: Raw[] }>(`/works?filter=title.search:${encodeURIComponent(titles.join('|'))}&sort=cited_by_count:desc&per-page=100&select=${FIELDS}`, signal))?.results ?? []) {
      const w = fromOpenAlex(raw), key = letters(w.title).toLowerCase()
      if (!byTitle.has(key)) byTitle.set(key, w)
    }
  }
  const seen = new Set<string>(), list: Work[] = []
  refs.forEach((r, k) => {
    const w = byId.get((r.doi || (r.arxiv && `10.48550/arxiv.${r.arxiv}`)).toLowerCase()) ?? byTitle.get(letters(r.title).toLowerCase()) ?? {
      id: `pdf:${k}`, title: r.title, authors: r.authors ? [r.authors] : [], people: r.authors ? 1 : 0, year: Number(r.year) || null, venue: r.venue, kind: r.kind,
      doi: r.doi, url: r.doi ? `https://doi.org/${r.doi}` : r.arxiv ? `https://arxiv.org/abs/${r.arxiv}` : '', cited: 0,
    }
    if (!seen.has(w.id)) { seen.add(w.id); list.push(w) }
  })
  const work: Work = { id: `pdf:${item.id}`, title: String(item.csl.title ?? ''), authors: authorsOf(item.csl, 30) ? [authorsOf(item.csl, 30)] : [], people: item.csl.author?.length ?? 0, year: Number(yearOf(item.csl)) || null, venue: String(item.csl['container-title'] ?? ''), kind: 'other', doi: String(item.csl.DOI ?? ''), url: '', cited: 0, refs: list.flatMap((w) => (/^W\d+$/.test(w.id) ? [Number(w.id.slice(1))] : [])) }
  const page = (sorted: Work[]) => ({ list: sorted, count: sorted.length, next: null })
  return {
    work, from: 'pdf', at: Date.now(), lists: {
      'refs cited': page([...list].sort((a, b) => b.cited - a.cited)), 'refs year': page([...list].sort((a, b) => (b.year ?? 0) - (a.year ?? 0))),
      'cites cited': page([]), 'cites year': page([]),
    },
  }
}
