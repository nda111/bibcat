// A reference's PDF opened in pdfcat (pdfcat.ghyeok.com, the CSW Studio family's PDF editor): in a viewer of its own, which asks this page, the
// one that opened it, for its file (pdfcat's windows.ts: a file handed to a window). Nothing needs to be installed: it's a web page (an
// installed pdfcat opens it as itself, if the browser's set so).
import { toast } from 'sonner'
import { t } from './i18n'
import { fileOf, type Attachment } from './library'
import { fetchFile } from './sync'

export const PDFCAT = 'https://pdfcat.ghyeok.com/'

export function openInPdfcat(a: Attachment) {
  const id = crypto.randomUUID(), origin = new URL(PDFCAT).origin
  // (opened at once, as it was asked for: the file's had meanwhile, from here or the server)
  const viewer = window.open(`${PDFCAT}#view/${id}`, '_blank')
  if (!viewer) return void toast.error(t('pdfcatBlocked'))
  const blob = fileOf(a, fetchFile)
  const answer = async (e: MessageEvent<{ type?: string; id?: string }>) => {
    if (e.source !== viewer || e.origin !== origin || e.data?.type !== 'want' || e.data.id !== id) return
    viewer.postMessage({ type: 'coming', id }, origin)
    const file = await blob
    viewer.postMessage(file ? { type: 'given', id, file: { blob: file.type ? file : new Blob([file], { type: 'application/pdf' }), name: a.name, saved: true } } : { type: 'failed', id }, origin)
    if (!file) toast.error(t('fileMissing', { name: a.name }))
    done()
  }
  const done = () => { window.removeEventListener('message', answer); clearTimeout(timer) }
  const timer = setTimeout(done, 120_000)
  window.addEventListener('message', answer)
}

// pdfcat's extension, if it's installed (the CSW Studio family's protocol: see .claude/tasks/10_family.md and 11_family_private.md). At the family's
// own addresses (*.ghyeok.com) it's asked by a message; at an address of one's own (a server of one's own), through the bridge it puts in
// the pages of an address the user has linked with it (in its link.html, once), which hands on the same messages. Either way it may open a
// paper's PDF from where it's published, as the user (signed in there). Not linked yet, only whether it's there can be known (hello.json).
export const PDFCAT_EXTENSION = 'bpbdkmakflggdmadmhpgodbfncgbfacb' // (the store's; another, one built to be tried: bibcat:ext-id:pdfcat)
const extensionId = () => { try { return localStorage.getItem('bibcat:ext-id:pdfcat') || PDFCAT_EXTENSION } catch { return PDFCAT_EXTENSION } }
type Runtime = { sendMessage?: (id: string, message: unknown, answer: (said: unknown) => void) => void; lastError?: unknown }
const runtime = () => (globalThis as { chrome?: { runtime?: Runtime } }).chrome?.runtime
// (where its manifest lets a page talk to it: the family's, and this computer while bibcat's made)
const isFamily = () => (location.protocol === 'https:' && /(^|\.)ghyeok\.com$/.test(location.hostname)) || (import.meta.env.DEV && location.hostname === 'localhost')

/** Said to pdfcat's extension (straight, or through its bridge); its answer, or null (none there, none to talk to, or no answer soon) */
export function askPdfcat(message: Record<string, unknown>, wait = 1500) {
  return new Promise<Record<string, unknown> | null>((resolve) => {
    let late = 0
    const said = (answer: unknown) => { clearTimeout(late); removeEventListener('message', heard); resolve(answer && typeof answer === 'object' ? (answer as Record<string, unknown>) : null) }
    const heard = (e: MessageEvent<{ source?: string; from?: string; id?: string; answer?: unknown }>) => { if (e.source === window && e.origin === location.origin && e.data?.source === 'csw-family' && e.data.from === 'pdfcat' && e.data.id === id) said(e.data.answer) }
    const id = crypto.randomUUID()
    late = window.setTimeout(() => said(null), wait)
    if (isFamily()) {
      const send = runtime()?.sendMessage
      if (!send) return said(null)
      // (its error read, as it's expected: else the browser complains of it)
      try { send(extensionId(), message, (answer) => { void runtime()?.lastError; said(answer) }) } catch { said(null) }
      return
    }
    addEventListener('message', heard)
    postMessage({ source: 'csw-family', to: 'pdfcat', id, message }, location.origin)
  })
}

/** What the extension said of itself; `talks`: it can be asked things from here (else it's there, but this address isn't linked with it) */
export type PdfcatExtension = { version: string; caps: string[]; talks: boolean }
let known: Promise<PdfcatExtension | null> | undefined
/** pdfcat's extension, if it's there (asked once) */
export const pdfcatExtension = () => (known ??= (async () => {
  const of = (hello: Record<string, unknown> | null, talks: boolean) => (hello?.app === 'pdfcat' ? { version: String(hello.version ?? ''), caps: Array.isArray(hello.caps) ? hello.caps.map(String) : [], talks } : null)
  const said = of(await askPdfcat({ type: 'hello' }), true)
  if (said || isFamily()) return said
  return of(await fetch(`chrome-extension://${extensionId()}/hello.json`).then((r) => (r.ok ? r.json() : null), () => null).catch(() => null) as Record<string, unknown> | null, false)
})())

/** This address linked with pdfcat's extension: in its own page, where the user allows it; used from here once this page is loaded again
 * (its bridge is put in this site's pages as they're loaded) */
export function linkPdfcat() {
  const page = window.open(`chrome-extension://${extensionId()}/link.html?origin=${encodeURIComponent(location.origin)}`, '_blank')
  if (!page) return void toast.error(t('pdfcatBlocked'))
  const shut = window.setInterval(() => {
    if (!page.closed) return
    clearInterval(shut)
    toast(t('pdfcatLinked'), { action: { label: t('reload'), onClick: () => location.reload() } })
  }, 500)
}

/** Where a reference is published, for one with no PDF of its own: its address, or its DOI's */
export const paperAt = (csl: { URL?: string; DOI?: string }) => (/^https?:\/\//i.test(csl.URL ?? '') ? csl.URL! : csl.DOI ? `https://doi.org/${csl.DOI}` : undefined)
/** A paper opened in pdfcat from where it's published, by the extension (as the user, signed in there); where it may not read that site
 * yet (it can't ask, as nothing was clicked there) or says nothing, the address is opened instead, in a tab (pdfcat's then, if it's set
 * to open PDFs) */
export async function openPaperInPdfcat(url: string) {
  const said = await askPdfcat({ type: 'open', url, mode: 'view' }, 3000)
  if (said?.ok !== true) window.open(url, '_blank', 'noopener')
}
