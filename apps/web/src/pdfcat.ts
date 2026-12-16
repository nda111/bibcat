// A reference's PDF opened in pdfcat (pdfcat.ghyeok.com, the CSW Studio family's PDF editor): in a viewer of its own, which asks this page, the
// one that opened it, for its file (pdfcat's windows.ts: a file handed to a window). Nothing needs to be installed: it's a web page (an
// installed pdfcat opens it as itself, if the browser's set so).
import { appOrigin, family, type Peer } from '@corecat/client'
import { toast } from 'sonner'
import { t } from './i18n'
import type { Attachment } from './library'
import { hubOrigin, onConn, startHub, state } from './hub'
import { fileFor } from './sync'

/** pdfcat's page: pdfcat.ghyeok.com, or pdfcat at the server's own site this page is at */
let pdfcatAt = 'https://pdfcat.ghyeok.com/'
// (asked of the site only where there may be one: hub.ts's hubOrigin says none at localhost itself)
void hubOrigin().then((h) => (h && !['localhost', '127.0.0.1'].includes(location.hostname) ? appOrigin('pdfcat') : null)).then((at) => { if (at) pdfcatAt = `${at}/` }, () => {})

/** A reference's PDF opened in pdfcat (told which of the person's files it is, `node`: saved there, it's a new version of that one, which
 *  the reference then has). Neither here nor on the server (attached in a browser that hasn't sent it yet, say): said so, and,
 *  if it's known where the paper's published (`from`: its address, or its DOI's), opened from there instead, in that same window */
export function openInPdfcat(a: Attachment, from?: string) {
  const id = crypto.randomUUID(), origin = new URL(pdfcatAt).origin
  // (opened at once, as it was asked for: the file's had meanwhile, from here or the server)
  const viewer = window.open(`${pdfcatAt}#view/${id}`, '_blank')
  if (!viewer) return void toast.error(t('pdfcatBlocked'))
  const blob = fileFor(a)
  const answer = async (e: MessageEvent<{ type?: string; id?: string }>) => {
    if (e.source !== viewer || e.origin !== origin || e.data?.type !== 'want' || e.data.id !== id) return
    viewer.postMessage({ type: 'coming', id }, origin)
    const file = await blob
    if (!file && from) {
      done()
      toast.error(t('fileMissingFrom', { name: a.name }))
      // (pdfcat asked to open it from there (its extension reads it, signed in there); not able to: the address itself, in this window)
      const said = await (await peer)?.ask('open', { url: from, mode: 'view' }).catch(() => null) as { ok?: boolean } | null | undefined
      if (said?.ok === true) viewer.close()
      else viewer.location.href = from
      return
    }
    viewer.postMessage(file ? { type: 'given', id, file: { blob: file.type ? file : new Blob([file], { type: 'application/pdf' }), name: a.name, saved: true, node: a.node } } : { type: 'failed', id }, origin)
    if (!file) toast.error(t('fileMissing', { name: a.name }))
    done()
  }
  const done = () => { window.removeEventListener('message', answer); clearTimeout(timer) }
  const timer = setTimeout(done, 120_000)
  window.addEventListener('message', answer)
}

// pdfcat, asked to open a paper from where it's published (corecat's family: through the user's server, a pdfcat tab open here, or
// pdfcat's extension, which reads the paper as the user, signed in there). Found ahead, and again as the connection changes.
let peer: Promise<Peer | null> = Promise.resolve(null)
const seenPeers = new Set<() => void>()
let found: Peer | null = null
// (no hub here (localhost itself, web only): not asked, as family.find would put in one of its own choosing)
const look = () => {
  peer = startHub().then((c) => (c.hub.hub ? family.find('pdfcat') : null)).then((p) => (p && (!p.caps || p.caps.includes('open')) ? p : null), () => null)
  void peer.then((p) => { found = p; seenPeers.forEach((f) => f()) })
}
let seen = ''
const conn = () => { const { hub } = state(); return `${hub.hub} ${hub.server ?? ''} ${hub.user?.id ?? ''}` }
if (typeof window !== 'undefined') { look(); onConn(() => { const s = conn(); if (s !== seen) { seen = s; look() } }) }
/** pdfcat can be asked to open a paper from here (now): told as that changes */
export const pdfcatOpens = () => !!found
export const onPdfcat = (fn: () => void) => { seenPeers.add(fn); return () => void seenPeers.delete(fn) }

/** Where a reference is published, for one with no PDF of its own: its address, or its DOI's */
export const paperAt = (csl: { URL?: string; DOI?: string }) => (/^https?:\/\//i.test(csl.URL ?? '') ? csl.URL! : csl.DOI ? `https://doi.org/${csl.DOI}` : undefined)
/** A paper opened in pdfcat from where it's published (as the user, signed in there); where pdfcat can't (its extension may not read
 * that site yet) or says nothing, the address is opened instead, in a tab (pdfcat's then, if it's set to open PDFs) */
export async function openPaperInPdfcat(url: string) {
  const p = await peer
  const said = await p?.ask('open', { url, mode: 'view' }).catch(() => null) as { ok?: boolean } | null | undefined
  if (said?.ok !== true) window.open(url, '_blank', 'noopener')
}
