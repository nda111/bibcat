// A reference of the library as the check takes it, and what's said of what it found (as pdfcat says it)
import { t } from '../i18n'
import { familyOf, nameOf, yearOf, type Item } from '../library'
import { stampOf } from '../lookup'
import type { Checked } from './check'
import type { Kind, Reference } from './list'
import { SOURCES } from './lookup'

const KIND_OF: Record<string, Kind> = { 'article-journal': 'journal', 'paper-conference': 'conference', book: 'book', chapter: 'book', thesis: 'thesis', report: 'report', dataset: 'data', software: 'software', webpage: 'web', 'post-weblog': 'web' }

/** A reference as the check takes it */
export function referenceOf(i: Item): Reference {
  // (a title that's arXiv's stamp is none: known by the number in it)
  const stamp = stampOf(i.csl.title), c = stamp ? { ...i.csl, title: '' } : i.csl, doi = (c.DOI ?? '').trim(), arxiv = /10\.48550\/arxiv\.(\S+)/i.exec(doi)?.[1] ?? /arxiv\.org\/(?:abs|pdf)\/([\w.\-/]+?)(?:v\d+)?(?:\.pdf)?$/i.exec(c.URL ?? '')?.[1] ?? stamp ?? ''
  const authors = (c.author ?? []).map(nameOf).join(', '), year = yearOf(c), venue = String(c['container-title'] ?? '')
  // (one that's only an address, not in anything (a page of documentation, say): a web page)
  const kind: Kind = arxiv && !c['container-title'] ? 'arxiv' : KIND_OF[c.type ?? ''] ?? (c.URL && !doi && !c['container-title'] && !c.publisher ? (/github\.com|gitlab\.|pypi\.org|npmjs\./i.test(c.URL) ? 'software' : 'web') : 'other')
  return { id: i.id, families: (c.author ?? []).map(familyOf), title: String(c.title ?? ''), authors, year, venue, doi: arxiv && /10\.48550/i.test(doi) ? '' : doi, arxiv, kind, broken: [], text: [authors, year, c.title, venue, doi].filter(Boolean).join('. ') }
}

/** What's remarkable about one, besides its verdict (as pdfcat tells it) */
export function remarksOn(r: Checked, tr: typeof t = t): string[] {
  const out: string[] = []
  if (r.wrongId) out.push(r.wrongId.title ? tr('refWrongId', { id: r.wrongId.id, title: r.wrongId.title }) : tr('refNoId', { id: r.wrongId.id }))
  if (r.verdict === 'retracted') out.push(tr(r.found?.updates.some((u) => /concern/.test(u.type)) && !r.found.updates.some((u) => /retract|withdraw|remov/.test(u.type)) ? 'refConcern' : 'refRetracted'))
  if (r.published) out.push(tr('refPublished', { venue: r.published }))
  if (r.found?.status) out.push(tr(r.found.status === 'withdrawn' ? 'refWithdrawn' : r.found.status === 'rejected' ? 'refRejected' : 'refSubmitted', { venue: r.found.venue.replace(/\s*\([^)]*\)$/, '') }))
  if (r.edition) out.push(tr('refEdition', { year: String(r.edition) }))
  if (r.corrected && r.verdict !== 'retracted') out.push(tr('refCorrected'))
  if (r.why) out.push(tr(r.why === 'failed' ? 'refWhyFailed' : r.why === 'web' ? 'refWhyWeb' : r.why === 'language' ? 'refWhyLanguage' : r.why === 'untitled' ? 'refWhyUntitled' : 'refWhyKind', { names: r.asked.filter((a) => a.answer === 'failed').map((a) => SOURCES[a.source].name).join(', ') }))
  return out
}

