// "Find PDF" in a reference's details: the paper looked for where it's free to read, and attached. As it was published first: where it came
// out is what the reference says, or else what the reference check finds. CVF has CVPR's, ICCV's and WACV's, ACL Anthology its own, and
// OpenAlex knows of others (PMLR, NeurIPS). arXiv's after that, by its number or what OpenAlex has of it, and that's said. arXiv and PMLR let
// any page fetch their PDFs; CVF, ACL and NeurIPS don't, so those come through one's own server (plugin.py: /cvf, /paper), where there's one.
// Attached at once, in AppData/bibcat/PDFs where there's a server, nothing asked; one that's only elsewhere is offered to be opened.
import { toast } from 'sonner'
import { detach } from './drive'
import { hub } from './hub'
import { t } from './i18n'
import { changeItems, keepFile, libraryStore, webLink, type Item } from './library'
import { asFound, FIELDS, fromOpenAlex, openAlex, Trouble, type Raw } from './related'
import { sendFiles } from './sync'
import { check, RULES } from './verify/check'
import { fits, isIt, letters, outIn } from './verify/compare'
import type { Reference } from './verify/list'
import { openReviewHere as connected, parted } from './verify/lookup'
import { referenceOf } from './verify/reference'
import { checkedOf } from './verify/store'

type Location = { pdf_url?: string | null; landing_page_url?: string | null; is_oa?: boolean; version?: string | null }
type Out = { title: string; first: string; venue: string; year: string; doi: string }
const arxivIn = (url?: string | null) => /arxiv\.org\/(?:abs|pdf)\/((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?\/\d{7}))/i.exec(url ?? '')?.[1] ?? /10\.48550\/arxiv\.(\d{4}\.\d{4,5})/i.exec(url ?? '')?.[1]
const isEarly = (venue: string) => !venue || /arxiv|\bcorr\b|biorxiv|medrxiv|openreview|withdrawn|reject|submitted/i.test(venue)
const surname = (authors: string) => (authors.split(/,|;|&|\band\b/)[0] ?? '').trim().split(/\s+/).at(-1) ?? ''

// ---- Where they can be fetched from
// (by the page itself: vite.config.ts lets it reach these)
const OPEN = /^https:\/\/(?:proceedings\.mlr\.press|raw\.githubusercontent\.com\/mlresearch)\//
// (through the server: plugin.py's PAPER_HOSTS)
const SERVED = /^https:\/\/(?:openaccess\.thecvf\.com|aclanthology\.org|proceedings\.neurips\.cc|papers\.nips\.cc)\//

const isPdf = async (b: Blob) => (await b.slice(0, 1024).text()).includes('%PDF-')
async function direct(url: string, signal: AbortSignal) {
  const got = await fetch(url, { signal, credentials: 'omit', referrerPolicy: 'no-referrer' }), blob = got.ok ? await got.blob() : null
  return blob && (await isPdf(blob)) ? blob : null
}
/** The PDF at an address; null: it can't be fetched from here, or didn't come */
async function bytes(url: string, signal: AbortSignal): Promise<Blob | null> {
  try {
    if (OPEN.test(url)) return await direct(url, signal)
    if (!SERVED.test(url) || !connected()) return null
    const { status, body } = await hub.download(`/api/bibcat/paper?url=${encodeURIComponent(url)}`)
    return status < 300 && body instanceof Blob && (await isPdf(body)) ? body : null
  } catch (e) {
    signal.throwIfAborted()
    console.warn('find PDF:', url, e)
    return null
  }
}

// ---- Where it came out
/** Where the reference says, or what the check found of it (looked up now, if it never was); none: only a preprint, as far as known */
async function outOf(item: Item, ref: Reference, signal: AbortSignal): Promise<Out | undefined> {
  if (!isEarly(ref.venue)) return { title: ref.title, first: surname(ref.authors), venue: ref.venue, year: ref.year, doi: ref.doi }
  const known = checkedOf(item)?.result
  const found = (known && (known.rules ?? 0) >= RULES && known.why !== 'failed' ? known : await check(ref, signal).catch((e) => { signal.throwIfAborted(); console.warn('find PDF:', e); return undefined }))?.found
  if (!found || found.status || (found.kind !== 'conference' && found.kind !== 'journal')) return undefined
  return { title: found.title, first: found.authors[0]?.family ?? '', venue: found.venue, year: String(found.year ?? ''), doi: found.doi }
}

const CVF: [RegExp, string][] = [[/\bCVPR\b|computer vision and pattern recognition/i, 'CVPR'], [/\bICCV\b|international conference on computer vision\b/i, 'ICCV'], [/\bWACV\b|winter conference on applications of computer vision/i, 'WACV']]
/** Which of CVF's conferences it was in (not their workshops'), and when: in its name; else the year given, or the one after, as that may be
 *  its preprint's (Semantic Scholar often says so) */
function cvfOf({ venue, year }: Out) {
  const conf = /workshop|findings/i.test(venue) ? undefined : CVF.find(([is]) => is.test(venue))?.[1], named = /\b20\d\d\b/.exec(venue)?.[0]
  const years = (named ? [Number(named)] : [Number(year), Number(year) + 1]).filter((y) => y >= (conf === 'WACV' ? 2020 : 2013))
  return conf && years.length ? { conf, years } : undefined
}
async function atCvf(out: Out, at: { conf: string; year: number }, signal: AbortSignal): Promise<string | undefined> {
  try {
    const { status, body } = await hub.api('GET', `/api/bibcat/cvf?${new URLSearchParams({ title: out.title, first: out.first, conf: at.conf, year: String(at.year) })}`)
    return status < 300 ? ((body as { pdf?: string | null }).pdf ?? undefined) : undefined
  } catch (e) {
    signal.throwIfAborted()
    console.warn('find PDF:', e)
    return undefined
  }
}

/** ACL Anthology's, by its DOI (the older ones' letter is a capital there) */
const aclOf = (doi: string) => { const id = /^10\.(?:18653|3115)\/v1\/([\w.-]+)$/i.exec(doi)?.[1]; return id && `https://aclanthology.org/${/^[a-z]\d\d-\d+$/i.test(id) ? id.toUpperCase() : id}.pdf` }
/** The PDF of a place OpenAlex knows it's published at: as it says, or by what the place's page is called */
function pdfAt(l: Location): string | undefined {
  const page = (l.landing_page_url ?? '').replace(/^http:/, 'https:')
  const nips = /^(https:\/\/(?:proceedings\.neurips\.cc|papers\.nips\.cc)\/paper(?:_files\/paper)?\/\d{4})\/hash\/(\w+)-Abstract([\w-]*)\.html$/.exec(page)
  return webLink(l.pdf_url)?.replace(/^http:(?=\/\/proceedings\.mlr\.press\/)/, 'https:') ?? (nips ? `${nips[1]}/file/${nips[2]}-Paper${nips[3]}.pdf` : aclOf(page.replace(/^https:\/\/doi\.org\//, '')))
}

/** What OpenAlex has of it: PDFs as published, its arXiv number, a free PDF of another kind */
async function inOpenAlex(ref: Reference, out: Out | undefined, signal: AbortSignal) {
  const published: string[] = []
  let arxiv = ref.arxiv || undefined, other: string | undefined
  const see = (raw: Raw | null | undefined) => {
    for (const l of (raw as { locations?: Location[] } | null)?.locations ?? []) {
      const number = arxivIn(l.pdf_url) ?? arxivIn(l.landing_page_url), pdf = l.is_oa && !number ? pdfAt(l) : undefined
      arxiv ??= number
      if (pdf && l.version === 'publishedVersion') { if (!published.includes(pdf)) published.push(pdf) } else other ??= pdf
    }
  }
  for (const doi of new Set([ref.doi, out?.doi ?? ''].filter((d) => d && !/^10\.48550\//.test(d)).map((d) => d.toLowerCase()))) see(await openAlex<Raw>(`/works/doi:${encodeURIComponent(doi)}?select=${FIELDS}`, signal))
  // (its preprint, or where it came out, may be a record of its own there: by its title, taken only if it's surely this one)
  if ((!arxiv || !published.length) && letters(ref.title).length >= 8) for (const title of [ref.title, parted(ref.title)].filter(Boolean)) {
    const words = title.replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
    const same = ((await openAlex<{ results: Raw[] }>(`/works?filter=title.search:${encodeURIComponent(words)}&sort=cited_by_count:desc&per-page=8&select=${FIELDS}`, signal))?.results ?? [])
      .filter((raw) => { const fit = fits(ref, asFound(fromOpenAlex(raw))); return fit.title === 'same' && isIt(fit, ref) && fit.first !== false && (fit.first || letters(ref.title).length > 24) })
    same.forEach(see)
    if (same.length) break
  }
  return { published, arxiv, other }
}

type Got = { blob: Blob; said: string; /** why it isn't the published one */ more?: string }
async function look(item: Item, signal: AbortSignal): Promise<Got | { elsewhere?: string }> {
  const ref = referenceOf(item), out = await outOf(item, ref, signal), cvf = out && cvfOf(out)
  let where = cvf ? (cvf.years.length > 1 ? cvf.conf : `${cvf.conf} ${cvf.years[0]}`) : out ? outIn(out) : ''
  const tried = new Set<string>()
  const published = async (url: string | undefined): Promise<Got | undefined> => {
    if (!url || tried.has(url)) return
    tried.add(url)
    const blob = await bytes(url, signal)
    return blob ? { blob, said: t('pdfFoundAt', { where: where || new URL(url).host }) } : undefined
  }
  if (cvf && connected()) for (const year of cvf.years) {
    const url = await atCvf(out, { conf: cvf.conf, year }, signal)
    if (!url) continue
    where = `${cvf.conf} ${year}`
    const got = await published(url)
    if (got) return got
    break
  }
  const first = await published(aclOf(out?.doi || ref.doi))
  if (first) return first
  // (OpenAlex not answering doesn't keep arXiv's from being fetched, where its number is known)
  const known = await inOpenAlex(ref, out, signal).catch((e) => { signal.throwIfAborted(); if (!ref.arxiv) throw e; console.warn('find PDF:', e); return { published: [] as string[], arxiv: ref.arxiv, other: undefined } })
  for (const url of known.published) { const got = await published(url); if (got) return got }
  if (known.arxiv) {
    const blob = await direct(`https://arxiv.org/pdf/${known.arxiv}`, signal)
    if (!blob) throw new Error('arXiv')
    const through = !connected() && (!!cvf || [...tried].some((u) => SERVED.test(u)))
    return { blob, said: t('pdfFound', { id: known.arxiv }), ...((where || known.published.length > 0) && { more: t(through ? 'pdfNeedsServer' : 'pdfNotPublished', { where: where || new URL(known.published[0]!).host }) }) }
  }
  return { elsewhere: [...known.published, known.other, ...tried].find(Boolean) }
}

export async function findPdf(item: Item) {
  const signal = AbortSignal.timeout(120_000)
  try {
    const got = await look(item, signal)
    if (!('blob' in got)) {
      const open = webLink(got.elsewhere)
      if (open) toast(t('pdfElsewhere'), { duration: 12_000, action: { label: t('pdfOpen'), onClick: () => window.open(open, '_blank', 'noopener,noreferrer') } })
      else toast(t('pdfNone'))
      return
    }
    const { blob, said, more } = got
    const name = `${String(item.csl.title ?? '').replace(/[\\/:*?"<>|\x00-\x1f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 150) || 'PDF'}.pdf`
    const a = await keepFile(new File([blob], name, { type: 'application/pdf' })), now = libraryStore.get().items.get(item.id)
    if (!now) return // (deleted meanwhile)
    if (now.files.some((f) => f.hash === a.hash)) return void toast(t('pdfThere'))
    changeItems([item.id], (i) => ({ files: [...i.files, a] }))
    const mine = () => libraryStore.get().items.get(item.id)?.files.find((f) => f.hash === a.hash)
    const tell = (more?: string, id?: string | number) => toast.success(said, {
      id, description: more, duration: more ? 12_000 : 8_000, action: { label: t('undo'), onClick: () => { const i = libraryStore.get().items.get(item.id), f = i?.files.find((x) => x.hash === a.hash); if (i && f) void detach(i, f, !i.share) } },
    })
    const id = tell(more)
    // (known once it's sent: the same file was there already, and that one's attached. Undone meanwhile: nothing to say)
    void sendFiles().then(() => { if (mine()?.linked) tell([t('pdfLinked'), more].filter(Boolean).join(' '), id) })
  } catch (e) {
    console.warn('find PDF:', e)
    toast.error(t(!navigator.onLine || (e instanceof Trouble && e.why === 'offline') ? 'pdfOffline' : e instanceof Trouble && e.why === 'limit' ? 'pdfLimit' : 'pdfFailed'))
  }
}
