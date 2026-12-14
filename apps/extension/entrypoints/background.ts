// The menus: a page (a paper, a PDF, or pdfcat's documents), a link, or what's selected, to bibcat; the tab in front stays in front
import { address, filesOfPage, givenOf, hand, readPage, type Given } from '../bibcat'
import { answerFamily } from '@corecat/extension/family'
import { followSites } from '@corecat/extension/sites'

export default defineBackground(() => {
  // (the sites of servers' own sites allowed for bibcat, as every app's extension: their connection scripts put back after an update, a
  // reload or the browser's start, which Chrome loses; corecat 1.4.0)
  followSites()
  browser.runtime.onInstalled.addListener(({ reason }) => {
    if (reason === 'update') void forget1x()
    browser.contextMenus.removeAll(() => {
      browser.contextMenus.create({ id: 'page', title: browser.i18n.getMessage('addPage'), contexts: ['page'] })
      browser.contextMenus.create({ id: 'link', title: browser.i18n.getMessage('addLink'), contexts: ['link'] })
      browser.contextMenus.create({ id: 'selection', title: browser.i18n.getMessage('addSelection', '%s'), contexts: ['selection'] })
    })
  })
  /** What 0.1 left of linking servers of one's own (2.0 has no such link: the apps reach each other through the user's server, or the hub
   *  in this browser): its connection script, and the addresses linked and ignored */
  async function forget1x() {
    const old = await browser.scripting.getRegisteredContentScripts({ ids: ['bridge'] }).catch(() => [])
    if (old.length) await browser.scripting.unregisterContentScripts({ ids: ['bridge'] }).catch(() => {})
    await browser.storage.local.remove(['linked', 'ignored'])
    // (where bibcat was, as 0.1 let it be set: always bibcat.ghyeok.com now)
    if (import.meta.env.MODE !== 'test') await browser.storage.sync.remove('address')
  }
  browser.contextMenus.onClicked.addListener(async (info, tab) => {
    // (a link or a selection: bibcat looks for a DOI or an arXiv number in it)
    if (info.menuItemId === 'link' && info.linkUrl) return void hand([{ what: info.linkUrl }], undefined, tab?.id)
    if (info.menuItemId === 'selection' && info.selectionText) return void hand([{ what: info.selectionText }], undefined, tab?.id)
    if (info.menuItemId !== 'page' || !tab?.id) return
    const [read] = await browser.scripting.executeScript({ target: { tabId: tab.id }, func: readPage }).catch(() => [])
    const found = read?.result
    if (!found) return
    let given: Given[] = []
    if (found.kind === 'paper') given = [givenOf(found)]
    else {
      const [files] = await browser.scripting.executeScript({ target: { tabId: tab.id }, func: filesOfPage, args: [found.kind === 'pdfcat' ? found.docs.map((d) => d.id) : null] }).catch(() => [])
      given = (files?.result ?? []).map((f) => ({ files: [f], ...(found.kind === 'pdf' && found.arxiv && { what: `arXiv:${found.arxiv}` }) }))
    }
    if (given.length) await hand(given, undefined, tab.id)
  })
  // ---- the CSW Studio apps (family protocol 1, corecat's): their pages at *.ghyeok.com may ask it `hello`, and are told where bibcat is.
  // References come to bibcat's page itself (pdfcat's #add=, asked about there; or through the user's server): not through here.
  answerFamily({ app: 'bibcat', local: import.meta.env.MODE === 'test' || import.meta.env.DEV, more: async () => ({ address: await address() }) })
  // (for the tests, which can't update it)
  if (import.meta.env.MODE === 'test') Object.assign(globalThis, { forget1x })
})
