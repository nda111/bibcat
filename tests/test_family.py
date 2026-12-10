"""pdfcat's extension, as bibcat's page at the family's address (*.ghyeok.com) asks it (see .claude/tasks/10_family.md): there (its hello
saying it can open), a reference with no PDF but an address, or a DOI, has "Open in pdfcat", which asks it to open that; where it may not
read the site yet, the address is opened in a tab instead. Not there: no such item. (The extension stood in for: chrome.runtime.sendMessage,
as a page with it installed has it; its ID, as bibcat:ext-id:pdfcat says.) Build first (npm run build), then: uv run python tests/test_family.py"""
import json, mimetypes, re, tempfile
from urllib.parse import quote, urlparse
from playwright.sync_api import expect, sync_playwright
from app import ROOT, App, recorded

DIST = ROOT / 'apps/web/dist'
STUB = """(() => {
  // (pdfcat's extension, as a page at *.ghyeok.com would have it: none, if it's not said to be there)
  window.sent = []; window.openSays = { ok: true }
  let wrong, read = false
  const there = localStorage.getItem('stub:pdfcat') === 'there', id = localStorage.getItem('bibcat:ext-id:pdfcat')
  Object.defineProperty(window, 'chrome', { value: { runtime: {
    get lastError() { read = true; return wrong },
    sendMessage(to, message, answer) {
      sent.push({ to, message })
      setTimeout(() => {
        if (!there || to !== id) { wrong = { message: 'Could not establish connection. Receiving end does not exist.' }; read = false; answer(undefined); wrong = undefined; return }
        if (message.type === 'hello') return answer({ app: 'pdfcat', version: '1.0.1', protocol: 1, caps: ['hello', 'open'], editor: 'https://pdfcat.ghyeok.com/' })
        if (message.type === 'open') return answer(window.openSays)
        answer({ ok: false, reason: 'unknown' })
      }, 20)
    },
  } }, configurable: true })
})()"""
BRIDGE = """(() => {
  // (at an address of one's own: pdfcat's extension there (its hello.json), and its bridge, if this address is said to be linked)
  if (location.hostname !== 'mine.example') return
  const there = localStorage.getItem('stub:linked') === 'yes'
  window.sent = []; window.opened = []
  const fetched = window.fetch
  window.fetch = (url, ...more) => String(url) === 'chrome-extension://bpbdkmakflggdmadmhpgodbfncgbfacb/hello.json'
    ? Promise.resolve(new Response(JSON.stringify({ app: 'pdfcat', version: '1.0.1', protocol: 1, caps: ['hello', 'open'] }), { headers: { 'content-type': 'application/json' } }))
    : fetched(url, ...more)
  const opening = window.open
  window.open = (url, ...more) => { opened.push(String(url)); return String(url).startsWith('chrome-extension://') ? { closed: true } : opening(url, ...more) }
  if (!there) return
  const tell = (what) => window.postMessage({ source: 'csw-family', from: 'pdfcat', ...what }, location.origin)
  addEventListener('message', (e) => {
    const asked = e.data
    if (e.source !== window || asked?.source !== 'csw-family' || asked.to !== 'pdfcat') return
    sent.push(asked.message)
    tell({ id: asked.id, answer: asked.message.type === 'hello' ? { app: 'pdfcat', version: '1.0.1', protocol: 1, caps: ['hello', 'open'], editor: 'https://pdfcat.ghyeok.com/' } : asked.message.type === 'open' ? { ok: true } : { ok: false, reason: 'unknown' } })
  })
  tell({ type: 'here' })
})()"""
URL_ONLY = {'type': 'article-journal', 'title': 'A Paper At An Address', 'URL': 'https://papers.example.org/paper.pdf'}
DOI_ONLY = {'type': 'article-journal', 'title': 'A Paper With A DOI', 'DOI': '10.1234/example.5678'}
NEITHER = {'type': 'article-journal', 'title': 'A Paper Of Nowhere'}

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(f'{tmp}/profile', channel='chromium', headless=True, locale='ko-KR', viewport={'width': 1400, 'height': 860}, service_workers='block')
    a = None
    def elsewhere(route): a.problems.append(f'asked elsewhere: {route.request.url}'); route.abort()
    def bibcat(route):
        path = urlparse(route.request.url).path.lstrip('/') or 'index.html'
        f = DIST / path
        if not f.is_file(): return route.fulfill(status=404, body='')
        route.fulfill(status=200, content_type=mimetypes.guess_type(f.name)[0] or 'application/octet-stream', body=f.read_bytes())
    opened = []
    def papers(route): opened.append(route.request.url); route.fulfill(content_type='text/html', body='<html><body>a paper</body></html>')
    ctx.route(re.compile(r'^https?://(?!localhost).*'), elsewhere)
    ctx.route(re.compile(r'https://api\.(crossref|datacite)\.org/.*'), lambda r: r.fulfill(status=200 if recorded(r.request.url) else 404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=recorded(r.request.url) or '{}'))
    # (what a reference with nothing to identify it by is looked up as, when it's shown: not found)
    ctx.route(re.compile(r'https://api\.semanticscholar\.org/.*'), lambda r: r.fulfill(status=404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body='{}'))
    ctx.route(re.compile(r'https://(bibcat\.ghyeok\.com|mine\.example)/.*'), bibcat)
    ctx.route(re.compile(r'https://(papers\.example\.org|doi\.org)/.*'), papers)
    ctx.add_init_script(STUB); ctx.add_init_script(BRIDGE)

    a = App(ctx, 'https://bibcat.ghyeok.com/')
    page, items, dialog = a.use('page items dialog')
    offered = page.locator('[data-offered]')
    page.evaluate('(h) => { location.hash = h }', '#add=' + quote(json.dumps([URL_ONLY, DOI_ONLY, NEITHER])))
    offered.get_by_role('button', name='3개 추가').click(); expect(items).to_have_count(3)
    menu = lambda title: (a.items.filter(has_text=title).click(button='right'), a.page.get_by_role('menu'))[1]
    item = lambda m: m.get_by_role('menuitem', name='pdfcat으로 열기')

    # pdfcat's extension not there: asked (at its store ID), and no such item
    assert page.evaluate('window.sent') == [{'to': 'bpbdkmakflggdmadmhpgodbfncgbfacb', 'message': {'type': 'hello'}}], page.evaluate('window.sent')
    m = menu('A Paper At An Address'); expect(m).to_be_visible(); expect(item(m)).to_have_count(0); page.keyboard.press('Escape')

    # there (another ID, as bibcat:ext-id:pdfcat says): a reference at an address opened by it, in pdfcat
    page.evaluate("localStorage.setItem('stub:pdfcat', 'there'); localStorage.setItem('bibcat:ext-id:pdfcat', 'abcdefghijklmnopabcdefghijklmnop')")
    page.reload(); expect(items).to_have_count(3)
    page.wait_for_function('() => window.sent.length === 1')
    pages = len(ctx.pages); m = menu('A Paper At An Address'); item(m).click()
    page.wait_for_function('() => window.sent.length === 2')
    assert page.evaluate('window.sent[1]') == {'to': 'abcdefghijklmnopabcdefghijklmnop', 'message': {'type': 'open', 'url': 'https://papers.example.org/paper.pdf', 'mode': 'view'}}, page.evaluate('window.sent')
    page.wait_for_timeout(500); assert len(ctx.pages) == pages and not opened, (ctx.pages, opened)

    # with a DOI only: its DOI's address; pdfcat not allowed to read that site yet: the address, in a tab
    page.evaluate("window.openSays = { ok: false, reason: 'permission' }")
    with ctx.expect_page() as tab:
        m = menu('A Paper With A DOI'); item(m).click()
    tab.value.wait_for_load_state()
    assert page.evaluate('window.sent[2].message') == {'type': 'open', 'url': 'https://doi.org/10.1234/example.5678', 'mode': 'view'}, page.evaluate('window.sent')
    assert tab.value.url == 'https://doi.org/10.1234/example.5678', tab.value.url
    tab.value.close(); page.bring_to_front(); expect(page.get_by_role('menu')).to_have_count(0)

    # (its key: the same, the reference picked)
    page.evaluate("window.openSays = undefined")  # (no answer: a tab too)
    items.filter(has_text='A Paper At An Address').click()
    with ctx.expect_page() as tab: page.keyboard.press('Shift+Enter')
    tab.value.wait_for_load_state(); assert tab.value.url == 'https://papers.example.org/paper.pdf', tab.value.url
    tab.value.close(); page.bring_to_front()

    # nowhere to open it from: no such item
    m = menu('A Paper Of Nowhere'); expect(m).to_be_visible(); expect(item(m)).to_have_count(0); page.keyboard.press('Escape')
    assert not a.problems, a.problems

    # at an address of one's own (a server of one's own): pdfcat's extension there, not linked with it: offered to be, in its own page
    a = App(ctx, 'https://mine.example/')
    page, items = a.use('page items')
    offered = page.locator('[data-offered]')
    page.evaluate('(h) => { location.hash = h }', '#add=' + quote(json.dumps([URL_ONLY])))
    offered.get_by_role('button', name='1개 추가').click(); expect(items).to_have_count(1)
    m = menu('A Paper At An Address'); expect(item(m)).to_have_count(0); m.get_by_role('menuitem', name='pdfcat과 연결…').click()
    page.wait_for_function('() => window.opened.length === 1')
    assert page.evaluate('window.opened') == ['chrome-extension://bpbdkmakflggdmadmhpgodbfncgbfacb/link.html?origin=https%3A%2F%2Fmine.example'], page.evaluate('window.opened')
    expect(page.get_by_text('연결했다면 이 페이지를 새로 고친 뒤')).to_be_visible()
    # linked (its bridge there): asked through it, and opened by it
    page.evaluate("localStorage.setItem('stub:linked', 'yes')"); page.get_by_role('button', name='새로 고침').click()
    expect(items).to_have_count(1); page.wait_for_function('() => window.sent.length === 1')
    m = menu('A Paper At An Address'); expect(m.get_by_role('menuitem', name='pdfcat과 연결…')).to_have_count(0); item(m).click()
    page.wait_for_function('() => window.sent.length === 2')
    assert page.evaluate('window.sent') == [{'type': 'hello'}, {'type': 'open', 'url': 'https://papers.example.org/paper.pdf', 'mode': 'view'}], page.evaluate('window.sent')
    page.wait_for_timeout(500); assert page.evaluate('window.opened') == [], page.evaluate('window.opened')
    ctx.close()
    assert not a.problems, a.problems
print('all passed')
