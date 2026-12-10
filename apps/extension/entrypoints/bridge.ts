// In the pages of an app of the family at an address the user has linked (see linked.ts): what the page asks bibcat's extension, handed on,
// and the answer handed back. The page says { source: 'csw-family', to: 'bibcat', id, message }; it's told { source: 'csw-family', from: 'bibcat', id, answer }.
// Nothing else of the page is read. (As pdfcat's bridge.ts, to and from 'pdfcat': the two don't mix in a page that has both.)
export default defineUnlistedScript(() => {
  const tell = (what: object) => window.postMessage({ source: 'csw-family', from: 'bibcat', ...what }, location.origin)
  window.addEventListener('message', (e) => {
    const asked = e.data as { source?: string; to?: string; id?: unknown; message?: unknown }
    if (e.source !== window || e.origin !== location.origin || asked?.source !== 'csw-family' || asked.to !== 'bibcat' || !asked.message) return
    void browser.runtime.sendMessage({ type: 'family', message: asked.message }).then(
      (answer) => tell({ id: asked.id, answer }),
      () => tell({ id: asked.id, answer: { ok: false, reason: 'failed' } }),
    )
  })
  tell({ type: 'here' }) // (it may be asked before this is there: the page waits for this, or asks hello.json)
})
