// References handed to bibcat from outside: by its address (#add=<what>: a DOI or arXiv number, several one a line, a reference as
// CSL-JSON, or an array of them; asked about first, see Offered.tsx), or by the extension, which talks to the page (window messages from its script in it: see apps/extension/bibcat.ts):
// references to add, each with what identifies it, what's known of it, or files (PDFs, looked into for a DOI), into a collection if
// one's named; and the collections there are, for it to offer. Nothing comes from another site's page: only the page itself (the
// extension's script, in it) posts these.
import { toast } from 'sonner'
import { fromText } from './dialogs'
import { t } from './i18n'
import { addItems, clean, isReady, keepFile, libraryStore, type Csl, type Item } from './library'
import { referenceOfPdf, tidy } from './lookup'
import { offer, offersIn } from './Offered'
import { sendFile } from './sync'

type Given = { what?: string; csl?: Record<string, unknown>; files?: { name: string; type: string; data: string }[] }
type Asked = { source: 'bibcat-ext'; id: string } & ({ type: 'add'; items: Given[]; collection?: string } | { type: 'collections' } | { type: 'ping' })

/** One reference, from what's given of it: looked up, or as told, or from its first file */
async function referenceOf(g: Given, files: File[]): Promise<Csl | null> {
  if (g.what) { const { found } = await fromText(g.what); if (found[0]) return found[0] }
  if (g.csl) return clean(tidy(g.csl))
  if (files[0]) {
    return referenceOfPdf(files[0])
  }
  return null
}
// (base64, as the extension has to send it: decoded here, not fetched, which the page's rules wouldn't let it)
const fileOf = async (f: { name: string; type: string; data: string }) => {
  const raw = atob(f.data.replace(/^data:[^,]*,/, '')), bytes = new Uint8Array(raw.length)
  for (let k = 0; k < raw.length; k++) bytes[k] = raw.charCodeAt(k)
  return new File([bytes], f.name, { type: f.type || 'application/pdf' })
}

async function add(given: Given[], collection: string | undefined, onAdded: (items: Item[]) => void) {
  const id = toast.loading(t('adding')), added: Item[] = [], missed: string[] = []
  for (const g of given) {
    try {
      const files = await Promise.all((g.files ?? []).map(fileOf)), csl = await referenceOf(g, files)
      if (!csl) { missed.push(g.what ?? '?'); continue }
      const kept = await Promise.all(files.map(async (f) => { const a = await keepFile(f); void sendFile(a.hash, f); return a }))
      const into = collection && libraryStore.get().collections.has(collection) ? [collection] : []
      added.push(...addItems([csl], { files: kept, collections: into }))
    } catch (e) {
      console.error(e)
      missed.push(g.what ?? g.files?.[0]?.name ?? '?')
    }
  }
  if (added.length) { onAdded(added); toast.success(t('added', { n: String(added.length) }), { id }) }
  else toast.error(t('notFound', { what: missed.join(', ').slice(0, 120) }), { id, duration: 10_000 })
  return added.length
}

async function fromAddress() {
  const m = /^#add=(.*)$/s.exec(location.hash)
  if (!m) return
  history.replaceState(history.state, '', location.pathname + location.search)
  let what = ''
  try { what = decodeURIComponent(m[1]!).trim() } catch { return }
  // (asked about first: any site could make such a link)
  if (!what) return
  try { offer(offersIn(what)) } catch (e) { console.error(e); toast.error(t('offeredBad')) }
}

/** Takes what's handed now, and whatever's handed later to this page */
export function takeHanded(onAdded: (items: Item[]) => void) {
  void fromAddress()
  const changed = () => void fromAddress()
  // (the extension says the same again until it's answered: each once)
  const done = new Map<string, unknown>()
  const message = async (e: MessageEvent<Asked>) => {
    if (e.source !== window || e.origin !== location.origin || e.data?.source !== 'bibcat-ext' || typeof e.data.id !== 'string') return
    const asked = e.data, answer = (body: Record<string, unknown>) => window.postMessage({ source: 'bibcat-page', id: asked.id, ...body }, location.origin)
    if (done.has(asked.id)) return void (done.get(asked.id) !== null && answer(done.get(asked.id) as Record<string, unknown>))
    done.set(asked.id, null)
    while (!isReady()) await new Promise((r) => setTimeout(r, 50))
    let body: Record<string, unknown> = { ok: true }
    if (asked.type === 'collections') body = { collections: [...libraryStore.get().collections.values()].map(({ id, name, parent }) => ({ id, name, parent })) }
    else if (asked.type === 'add') body = { added: await add(asked.items, asked.collection, onAdded) }
    done.set(asked.id, body)
    answer(body)
  }
  window.addEventListener('hashchange', changed)
  window.addEventListener('message', message)
  return () => { window.removeEventListener('hashchange', changed); window.removeEventListener('message', message) }
}
