// What a report says, in the language it's to be in; how it looks is each format's own (report-*.ts)
import { LANGS, tIn, type Lang, type TextKey } from '../i18n'
import { authorsOf, outIn } from './compare'
import { VERDICTS, type Verdict } from './check'
import { SOURCES } from './lookup'
import type { Item } from '../library'
import { remarksOn, referenceOf } from './reference'
import { checkedOf } from './store'

export type Row = {
  n: string; verdict: Verdict; /** a person's, not the app's */ byHand: boolean; kind: string
  /** as it's written */
  text: string; title: string; authors: string; year: string; doi: string
  found?: { title: string; authors: string; year: string; venue: string; doi: string; url: string }
  differences: { label: string; cited: string; found: string }[]
  /** what else there is to say, in sentences */
  remarks: string[]
  sources: string; note: string
}
/** (`short`: there's nothing to tell of each but what it is, where, and why) */
export type ReportData = { short?: boolean; lang: Lang; title: string; name: string; when: string; sources: string; version: string; counts: { verdict: Verdict; n: number }[]; attention: Row[]; all: Row[]; limits: string[]; t: (key: TextKey, vars?: Record<string, string>) => string }

/** In the list of all: what's told of each besides, in short */
export const aside = (r: Row, t: ReportData['t']) => [...r.differences.map((d) => `${d.label}: ${d.cited} → ${d.found}`), ...r.remarks, ...(r.note ? [`${t('refNote')}: ${r.note}`] : []), r.sources]
export const placeIn = (f: NonNullable<Row['found']>) => [f.authors, outIn(f)].filter(Boolean)
export const COLORS: Record<Verdict, string> = { retracted: '#b42318', differs: '#b45f06', missing: '#6941c6', unsure: '#5f6368', confirmed: '#1e7b45' }

/** Those of `items` that have been checked, as a report in `lang` */
export function reportOf(items: Item[], name: string, lang: Lang): ReportData {
  const t: ReportData['t'] = (key, vars) => tIn(lang, key, vars), done = items.map((i) => [i, checkedOf(i)] as const).filter((x): x is [Item, NonNullable<ReturnType<typeof checkedOf>>] => !!x[1])
  const all = done.map(([i, kept], at): Row => {
    const ref = referenceOf(i), r = kept.result, verdict = kept.own ?? r.verdict
    return {
      n: String(at + 1), verdict, byHand: !!kept.own, kind: t(`refKind_${r.kind}`), text: [ref.authors, ref.year, ref.title, ref.venue].filter(Boolean).join('. '), title: ref.title, authors: ref.authors, year: ref.year, doi: ref.doi || (ref.arxiv && `arXiv:${ref.arxiv}`),
      found: r.found && { title: r.found.title, authors: authorsOf(r.found), year: String(r.found.year ?? ''), venue: r.found.venue, doi: r.found.doi, url: r.found.url },
      differences: r.differences.map((d) => ({ label: t(`refField_${d.field}`), cited: d.cited, found: d.found || '–' })), remarks: remarksOn(r, t), sources: r.asked.map((a) => `${SOURCES[a.source].name} (${t(`refAnswer_${a.answer}`)})`).join(', ') || '–', note: '',
    }
  })
  const last = Math.max(0, ...done.map(([, k]) => k.at))
  return {
    lang, t, title: t('refReport'), name, version: __VERSION__, all, sources: Object.values(SOURCES).map((s) => s.name).join(', '), when: new Date(last || Date.now()).toLocaleString(lang === 'ko' ? 'ko-KR' : 'en-US', { dateStyle: 'long', timeStyle: 'short' }),
    counts: VERDICTS.map((verdict) => ({ verdict, n: all.filter((r) => r.verdict === verdict).length })), attention: VERDICTS.filter((v) => v !== 'confirmed').flatMap((v) => all.filter((r) => r.verdict === v)), limits: [t('refLimitMissing'), t('refLimitCited'), t('refLimitDate')],
  }
}

export const FORMATS = {
  docx: { ending: 'docx', mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', name: 'Word' },
  xlsx: { ending: 'xlsx', mime: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', name: 'Excel' },
  pdf: { ending: 'pdf', mime: 'application/pdf', name: 'PDF' },
  html: { ending: 'html', mime: 'text/html', name: 'HTML' },
  markdown: { ending: 'md', mime: 'text/markdown', name: 'Markdown' },
}
export type ReportFormat = keyof typeof FORMATS
export async function writeReport(items: Item[], name: string, as: ReportFormat, lang: Lang): Promise<Blob> {
  return writeData(reportOf(items, name, lang), as)
}
export async function writeData(data: ReportData, as: ReportFormat): Promise<Blob> {
  if (as === 'docx') return (await import('./report-docx')).toDocx(data)
  if (as === 'xlsx') return (await import('./report-xlsx')).toXlsx(data)
  if (as === 'pdf') return (await import('./report-pdf')).toPdf(data)
  const { toHtml, toMarkdown } = await import('./report-text')
  return new Blob([as === 'html' ? toHtml(data) : toMarkdown(data)], { type: `${FORMATS[as].mime};charset=utf-8` })
}
export const langName = (lang: Lang) => LANGS.find((l) => l.value === lang)!.label
