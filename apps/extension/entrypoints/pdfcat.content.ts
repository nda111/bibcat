// In pdfcat's page (pdfcat.ghyeok.com: the CSW Studio family's PDF editor), only this: which bibcat this extension adds to, so that pdfcat's
// "Add to bibcat" goes there too (see pdfcat's apps/web/src/bibcat.tsx). Said once it's there, again when pdfcat asks (it may ask
// before or after), and again when it's changed here. Nothing else of the page is read, nothing of it sent anywhere.
import { address } from '../bibcat'

export default defineContentScript({
  // (pdfcat's; while it's made, its own on this computer)
  matches: ['https://pdfcat.ghyeok.com/*', ...(import.meta.env.MODE === 'development' ? ['http://localhost:5173/*'] : [])],
  runAt: 'document_idle',
  main() {
    const tell = async () => window.postMessage({ source: 'bibcat-ext', type: 'bibcat', address: await address(), version: browser.runtime.getManifest().version }, location.origin)
    void tell()
    window.addEventListener('message', (e: MessageEvent<{ source?: string; type?: string }>) => {
      if (e.source === window && e.origin === location.origin && e.data?.source === 'pdfcat' && e.data.type === 'bibcat?') void tell()
    })
    browser.storage.onChanged.addListener((changes, area) => { if (area === 'sync' && 'address' in changes) void tell() })
  },
})
