// What the extension shares: where bibcat is, what's found on a page, and handing it to bibcat.
// bibcat is handed references by the extension's script in a bibcat tab (one open, or one opened beside, not brought forward), which
// posts them to the page and waits for its answer (see apps/web/src/handed.ts). The tab in front stays in front.

/** Where bibcat is: the published one, always (2.0: connected to a server, what's added there is the account's, kept the same in
 *  its browsers). Only a test build is told another, in storage ('address': tests/test_extension.py's bibcat on this computer) */
export const DEFAULT_ADDRESS = 'https://bibcat.ghyeok.com/'
export async function address() {
  if (import.meta.env.MODE !== 'test') return DEFAULT_ADDRESS
  const { address } = await browser.storage.sync.get('address') as { address?: string }
  return normalized(address || DEFAULT_ADDRESS)
}
export const normalized = (a: string) => { const u = new URL(/^https?:\/\//.test(a.trim()) ? a.trim() : `https://${a.trim()}`); return `${u.origin}${u.pathname.replace(/\/?$/, '/')}` }

/** A file, as it's sent (base64: what crosses from the extension to a page) */
export type Sent = { name: string; type: string; data: string }
/** A reference to be added: what identifies it, what's known of it, or files of it */
export type Given = { what?: string; csl?: Record<string, unknown>; files?: Sent[] }
/** What a page has: a paper, a PDF itself, or pdfcat with its documents */
export type Found =
  | { kind: 'paper'; doi?: string; arxiv?: string; csl?: Record<string, unknown>; title?: string }
  | { kind: 'pdf'; name: string; arxiv?: string; /** in its address, or its publisher's page */ doi?: string; /** where the file is, when the page only shows it (in a frame) */ url?: string }
  | { kind: 'pdfcat'; docs: { id: string; name: string; pages: number }[] }

/** Runs in the page (scripting): pdfcat's documents, if it's pdfcat (what it keeps in the browser, which its page can read, and so its
 * script here); a PDF, shown as itself; else its citation tags (Highwire's, Dublin Core's, PRISM's, as Google Scholar reads them),
 * DOIs and arXiv's addresses */
export async function readPage(): Promise<Found> {
  // pdfcat: the editor's documents, or the viewer's (its own name: in its address)
  const space = /^#view\/([\w-]+)/.exec(location.hash) ? `pdfcat-view-${/^#view\/([\w-]+)/.exec(location.hash)![1]}` : 'pdfcat'
  const names = await indexedDB.databases?.().catch(() => []) ?? []
  if (document.querySelector('#root') && names.some((d) => d.name === space)) {
    const state = await new Promise<{ docs?: { id: string; name: string; pages: unknown[] }[] } | undefined>((resolve) => {
      const open = indexedDB.open(space)
      open.onerror = () => resolve(undefined)
      open.onsuccess = () => {
        const db = open.result
        if (!db.objectStoreNames.contains('session')) return resolve(undefined)
        const got = db.transaction('session').objectStore('session').get('state')
        got.onsuccess = () => { resolve(got.result as never); db.close() }
        got.onerror = () => resolve(undefined)
      }
    })
    if (state?.docs?.length) return { kind: 'pdfcat', docs: state.docs.map((d) => ({ id: d.id, name: d.name, pages: d.pages.length })) }
  }
  const arxivAt = /arxiv\.org\/(?:abs|pdf|html)\/(\d{4}\.\d{4,5})/.exec(location.href)?.[1]
  // (a DOI in a text or an address: up to where it ends, not with what follows it there (".pdf", a query))
  const doiIn = (s: string) => { let t = s; try { t = decodeURIComponent(s) } catch { /* as it is */ } return /\b(10\.\d{4,9}\/[^\s"<>?#&]+)/.exec(t)?.[1]?.replace(/\.pdf$/i, '').replace(/[.,;)\]]+$/, '') }
  const fileName = (href: string) => decodeURIComponent(new URL(href).pathname.split('/').pop() || 'paper.pdf').replace(/(\.pdf)?$/i, '.pdf')
  // A PDF shown as itself (its DOI in its address, as Springer's)
  if (document.contentType === 'application/pdf') return { kind: 'pdf', name: fileName(location.href), arxiv: arxivAt, doi: arxivAt ? undefined : doiIn(location.href) }
  // IEEE's page of a paper's PDF (stamp.jsp: the PDF in a frame, nothing said of it): its DOI from the paper's own page there
  const arnumber = /(^|\.)ieeexplore\.ieee\.org$/.test(location.hostname) ? new URLSearchParams(location.search).get('arnumber') : null
  // (any page that only shows a PDF in a frame)
  const framed = [...document.querySelectorAll<HTMLIFrameElement | HTMLEmbedElement>('iframe[src], embed[src]')].map((f) => f.src).find((src) => /\.pdf(\?|#|$)|getPDF|\/pdf\//i.test(src))
  if (arnumber) {
    const page = await fetch(`/document/${arnumber}`, { credentials: 'include', signal: AbortSignal.timeout(10_000) }).then((r) => r.text()).catch(() => '')
    const doi = /"doi"\s*:\s*"(10\.[^"]+)"/.exec(page)?.[1], title = /"(?:formulaStrippedArticleTitle|title)"\s*:\s*"([^"]+)"/.exec(page)?.[1]
    if (framed) return { kind: 'pdf', name: `${(title ?? arnumber).replace(/[\\/:*?"<>|]+/g, ' ').slice(0, 120)}.pdf`, doi, url: framed }
    if (doi) return { kind: 'paper', doi, title: title ?? document.title }
  }
  const meta = (...names: string[]) => names.flatMap((n) => [...document.querySelectorAll<HTMLMetaElement>(`meta[name="${n}" i], meta[property="${n}" i]`)].map((m) => m.content.trim())).filter(Boolean)
  if (framed && !meta('citation_title').length && document.body.innerText.trim().length < 400) return { kind: 'pdf', name: fileName(framed), doi: doiIn(framed) ?? doiIn(location.href), url: framed }
  const arxiv = arxivAt ?? meta('citation_arxiv_id')[0]
  const doi = [...meta('citation_doi', 'dc.identifier', 'prism.doi', 'bepress_citation_doi', 'doi'), location.href].map(doiIn).find(Boolean)
  const title = meta('citation_title', 'dc.title', 'og:title')[0] ?? document.title
  if (doi || arxiv) return { kind: 'paper', doi, arxiv, title }
  // (none: the page's own tags, as a reference)
  const authors = meta('citation_author', 'dc.creator').map((a) => (a.includes(',') ? { family: a.split(',')[0]!.trim(), given: a.split(',').slice(1).join(',').trim() } : { literal: a }))
  const date = meta('citation_publication_date', 'citation_date', 'dc.date', 'article:published_time')[0]
  const year = date && /\d{4}/.exec(date)?.[0]
  const csl: Record<string, unknown> = {
    type: meta('citation_conference_title').length ? 'paper-conference' : meta('citation_journal_title').length ? 'article-journal' : 'webpage',
    title, author: authors.length ? authors : undefined, issued: year ? { 'date-parts': [[Number(year)]] } : undefined,
    'container-title': meta('citation_journal_title', 'citation_conference_title', 'og:site_name')[0], volume: meta('citation_volume')[0], issue: meta('citation_issue')[0],
    page: [meta('citation_firstpage')[0], meta('citation_lastpage')[0]].filter(Boolean).join('-') || undefined, publisher: meta('citation_publisher', 'dc.publisher')[0],
    URL: location.href, accessed: { 'date-parts': [[new Date().getFullYear(), new Date().getMonth() + 1, new Date().getDate()]] },
  }
  return { kind: 'paper', csl: Object.fromEntries(Object.entries(csl).filter(([, v]) => v !== undefined && v !== '')), title }
}

/** Runs in the page: the files themselves, base64 (a PDF shown as itself: fetched again, as it came; pdfcat's documents: the files they're
 * of, as pdfcat keeps them) */
export async function filesOfPage(ids: string[] | null, from?: { url?: string; name?: string }): Promise<{ name: string; type: string; data: string }[]> {
  const encode = (blob: Blob) => new Promise<string>((resolve, reject) => { const r = new FileReader(); r.onload = () => resolve(String(r.result)); r.onerror = () => reject(r.error); r.readAsDataURL(blob) })
  if (!ids) {
    // (only a PDF: a page in its place (a sign-in, a check that it's a person) isn't one)
    // (not for ever: a site may keep it coming, or never; nor one too big to hand on)
    const answer = await fetch(from?.url ?? location.href, { credentials: 'include', signal: AbortSignal.timeout(30_000) }), blob = await answer.blob(), head = new Uint8Array(await blob.slice(0, 5).arrayBuffer())
    if (blob.size > 64 * 1024 * 1024) throw new Error('too big')
    if (!answer.ok || String.fromCharCode(...head) !== '%PDF-') throw new Error('not a PDF')
    return [{ name: from?.name ?? decodeURIComponent(location.pathname.split('/').pop() || 'paper.pdf').replace(/(\.pdf)?$/i, '.pdf'), type: 'application/pdf', data: await encode(blob) }]
  }
  const space = /^#view\/([\w-]+)/.exec(location.hash) ? `pdfcat-view-${/^#view\/([\w-]+)/.exec(location.hash)![1]}` : 'pdfcat'
  const db = await new Promise<IDBDatabase>((resolve, reject) => { const o = indexedDB.open(space); o.onsuccess = () => resolve(o.result); o.onerror = () => reject(o.error) })
  const get = <T,>(store: string, key: string) => new Promise<T | undefined>((resolve) => { const g = db.transaction(store).objectStore(store).get(key); g.onsuccess = () => resolve(g.result as T); g.onerror = () => resolve(undefined) })
  const state = await get<{ docs: { id: string; name: string; baseId: string }[] }>('session', 'state')
  const out = []
  for (const id of ids) {
    const doc = state?.docs.find((d) => d.id === id), source = doc && (await get<{ blob: Blob }>('sources', doc.baseId))
    if (doc && source?.blob) out.push({ name: doc.name.replace(/(\.pdf)?$/i, '.pdf'), type: 'application/pdf', data: await encode(source.blob) })
  }
  db.close()
  return out
}

/** What's handed to bibcat for a paper found on a page */
export const givenOf = (f: Extract<Found, { kind: 'paper' }>): Given => (f.doi ? { what: f.doi } : f.arxiv ? { what: `arXiv:${f.arxiv}` } : { csl: f.csl })

// ---- bibcat: talked to in a tab of its own
/** Runs in bibcat's page: says it again until it's answered (the page may still be starting) */
function talk(message: Record<string, unknown>) {
  return new Promise<Record<string, unknown> | null>((resolve) => {
    const id = message.id as string
    const heard = (e: MessageEvent) => { if (e.source === window && e.data?.source === 'bibcat-page' && e.data.id === id) { stop(); resolve(e.data) } }
    const say = () => window.postMessage({ ...message, source: 'bibcat-ext' }, location.origin)
    const timer = setInterval(say, 400), late = setTimeout(() => { stop(); resolve(null) }, 60_000)
    const stop = () => { clearInterval(timer); clearTimeout(late); removeEventListener('message', heard) }
    addEventListener('message', heard)
    say()
  })
}
/** A tab of bibcat: one open; or, `open`, a new one beside `beside`, behind it */
async function bibcatTab(open: boolean, beside?: number) {
  const base = await address()
  const [there] = await browser.tabs.query({ url: `${base}*` }).catch(() => [])
  if (there?.id) return there.id
  if (!open) return null
  const here = beside === undefined ? undefined : await browser.tabs.get(beside).catch(() => undefined)
  const made = await browser.tabs.create({ url: base, active: false, index: here ? here.index + 1 : undefined, windowId: here?.windowId })
  // (loaded, or 20 seconds on: what's said to it is said again until it answers, anyway)
  await new Promise<void>((resolve) => {
    const done = (id: number, info: { status?: string }) => { if (id === made.id && info.status === 'complete') { browser.tabs.onUpdated.removeListener(done); clearTimeout(late); resolve() } }
    const late = setTimeout(() => { browser.tabs.onUpdated.removeListener(done); resolve() }, 20_000)
    browser.tabs.onUpdated.addListener(done)
  })
  return made.id!
}
async function ask(tab: number, message: Record<string, unknown>) {
  const [done] = await browser.scripting.executeScript({ target: { tabId: tab }, func: talk, args: [{ ...message, id: crypto.randomUUID() }] })
  return done?.result as Record<string, unknown> | null
}

/** Handed to bibcat (a tab of it opened behind if there's none): how many it added */
export async function hand(items: Given[], collection?: string, beside?: number) {
  const tab = (await bibcatTab(true, beside))!
  const said = await ask(tab, { type: 'add', items, collection })
  return Number(said?.added ?? 0)
}
export type Collection = { id: string; name: string; parent: string | null }
/** bibcat's collections: from a tab of it that's open (and kept, for when there's none) */
export async function collections(): Promise<Collection[]> {
  const tab = await bibcatTab(false)
  if (tab) {
    const said = await ask(tab, { type: 'collections' }).catch(() => null)
    if (said?.collections) { await browser.storage.local.set({ collections: said.collections }); return said.collections as Collection[] }
  }
  const { collections: kept } = await browser.storage.local.get('collections') as { collections?: Collection[] }
  return kept ?? []
}
