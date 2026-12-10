// The menus: a page (a paper, a PDF, or pdfcat's documents), a link, or what's selected, to bibcat; the tab in front stays in front
import { address, filesOfPage, givenOf, hand, readPage, type Given } from '../bibcat'
import { hello, isFamily } from '../family'
import { keep, link, linkedIn, originOf, patternOf } from '../linked'

export default defineBackground(() => {
  browser.runtime.onInstalled.addListener(() => {
    browser.contextMenus.removeAll(() => {
      browser.contextMenus.create({ id: 'page', title: browser.i18n.getMessage('addPage'), contexts: ['page'] })
      browser.contextMenus.create({ id: 'link', title: browser.i18n.getMessage('addLink'), contexts: ['link'] })
      browser.contextMenus.create({ id: 'selection', title: browser.i18n.getMessage('addSelection', '%s'), contexts: ['selection'] })
      // (the family's apps on servers of one's own, from the button's menu: see linked.ts. Under one item: that menu has room for six)
      browser.contextMenus.create({ id: 'linked', contexts: ['action'], title: browser.i18n.getMessage('menuLinked') })
      browser.contextMenus.create({ id: 'linked here', parentId: 'linked', contexts: ['action'], title: browser.i18n.getMessage('menuLinkHere') })
      browser.contextMenus.create({ id: 'linked find', parentId: 'linked', contexts: ['action'], title: browser.i18n.getMessage('menuFind') })
      browser.contextMenus.create({ id: 'linked manage', parentId: 'linked', contexts: ['action'], title: browser.i18n.getMessage('menuManage') })
    })
  })
  /** The settings (setup.html), at a part of it: the tab it's open in, if it is, brought to the front */
  async function setUp(part = '') {
    const url = browser.runtime.getURL('/setup.html'), [there] = await browser.runtime.getContexts({ contextTypes: ['TAB' as never], documentUrls: [url] })
    if (!there) return void (await browser.tabs.create({ url: url + part }))
    await browser.tabs.update(there.tabId, { active: true, ...(part && { url: url + part }) })
    await browser.windows.update(there.windowId, { focused: true })
  }
  browser.contextMenus.onClicked.addListener(async (info, tab) => {
    // (the site in front linked, asked right away (only right after a click can it be): then where they're listed. One that can't be is shown there too.)
    const [what, part] = String(info.menuItemId).split(' ')
    if (what === 'linked') {
      const origin = part === 'here' ? originOf(tab?.url ?? '') : ''
      if (origin) return void link(origin).finally(() => void setUp('#linked'))
      return void setUp(part === 'find' ? '#find' : '#linked')
    }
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
  // ---- the family's apps (see family.ts): what one of them may ask, from its page at *.ghyeok.com, or through bridge.ts at an address the
  // user has linked (linked.ts); told where bibcat is
  async function asked(message: { type?: unknown } | undefined): Promise<object> {
    const type = String(message?.type ?? '')
    if (type === 'hello') return { ...hello(browser.runtime.getManifest().version), address: await address() }
    return { ok: false, reason: 'unknown' } // (nothing else it does yet: CAPS)
  }
  browser.runtime.onMessageExternal.addListener((message, sender, answer) => {
    const origin = sender.origin ?? (sender.url ? new URL(sender.url).origin : '')
    const here = (import.meta.env.MODE === 'test' || import.meta.env.DEV) && /^http:\/\/localhost(:\d+)?$/.test(origin) // (see wxt.config.ts)
    if (!isFamily(origin) && !here) return void answer({ ok: false, reason: 'origin' })
    return void asked(message as never).then(answer), true
  })
  browser.runtime.onMessage.addListener((message: { type?: string; message?: { type?: unknown } }, sender, answer) => {
    if (message?.type === 'setup' && sender.url?.startsWith(browser.runtime.getURL('/'))) return void setUp('#linked') // (from the popup: the extension's own page)
    // (from bridge.ts: answered only for the very origin linked, its port too)
    if (message?.type === 'family' && sender.id === browser.runtime.id && sender.tab && sender.origin) {
      const origin = sender.origin
      return void linkedIn().then((all) => (all.includes(origin) ? asked(message.message) : { ok: false, reason: 'origin' })).then(answer), true
    }
  })
  // (where bibcat is, a server of one's own, allowed in the popup: linked too, the popup being perhaps closed by the browser's asking)
  browser.permissions.onAdded.addListener(async ({ origins }) => {
    const mine = originOf(await address())
    if (mine && origins?.includes(patternOf(mine))) await keep(mine)
  })
})
