"""The extension, in Chromium, by its button: a paper's page read (its DOI, or with none its own citation tags), a PDF added with its file,
pdfcat's documents (those checked) with theirs; handed to bibcat in a tab behind the one in front (which stays in front), into the
collection chosen. Build first (npm run build; npm run build:test -w @bibcat/extension), then: uv run python tests/test_extension.py"""
import base64, functools, http.server, json, pathlib, re, tempfile, threading
from playwright.sync_api import expect, sync_playwright
from app import Quiet, recorded

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT = ROOT / 'apps/extension/.output/chrome-mv3-test'  # (npm run build:test -w @bibcat/extension: localhost allowed)
PDF = b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n% <prism:doi>10.1109/CVPR.2016.90</prism:doi>\ntrailer<</Root 1 0 R>>\n%%EOF'
BARE = b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF'  # (nothing in it says what it is)
PAPERS = {
    'paper.html': '<html><head><title>ResNet</title><meta name="citation_title" content="Deep Residual Learning"><meta name="citation_doi" content="10.1109/CVPR.2016.90"></head><body>paper</body></html>',
    'notes.html': '<html><head><meta name="citation_title" content="Notes on residual nets"><meta name="citation_author" content="Kim, Minji"><meta name="citation_publication_date" content="2024/03/01"><meta name="citation_journal_title" content="A Journal"></head><body>notes</body></html>',
    'pdfcat/index.html': '<html><head><title>pdfcat</title></head><body><div id="root">pdfcat</div></body></html>',
}
problems = []

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    site = pathlib.Path(tmp, 'site'); (site / 'pdfcat').mkdir(parents=True)
    for name, html in PAPERS.items(): (site / name).write_text(html)
    (site / 'resnet.pdf').write_bytes(PDF)
    (site / 'content/pdf/10.1109').mkdir(parents=True); (site / 'content/pdf/10.1109/CVPR.2016.90.pdf').write_bytes(BARE)
    serve = lambda folder: http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=folder))
    web, papers = serve(ROOT / 'apps/web/dist'), serve(site)
    for s in (web, papers): threading.Thread(target=s.serve_forever, daemon=True).start()
    bibcat, pages = f'http://localhost:{web.server_port}/', f'http://localhost:{papers.server_port}/'

    ctx = p.chromium.launch_persistent_context(f'{tmp}/profile', channel='chromium', headless=True, locale='ko-KR', args=[f'--disable-extensions-except={EXT}', f'--load-extension={EXT}'])
    ctx.route(re.compile(r'https://api\.(crossref|datacite)\.org/.*'), lambda r: r.fulfill(status=200 if recorded(r.request.url) else 404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=recorded(r.request.url) or '{}'))
    worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
    ext = worker.url.split('/')[2]
    worker.evaluate(f"chrome.storage.sync.set({{ address: {json.dumps(bibcat)} }})")
    tab_of = lambda url: worker.evaluate('async (url) => (await chrome.tabs.query({ url }))[0].id', url)

    def button(page):
        """The toolbar button's window, for that page"""
        pop = ctx.new_page(); pop.on('pageerror', lambda e: problems.append(str(e)))
        pop.goto(f'chrome-extension://{ext}/popup.html?tab={tab_of(page.url)}')
        return pop
    def added(pop, said):
        """Added by its button: it says so, then closes itself"""
        with pop.expect_event('close', timeout=15_000):
            pop.locator('#add').click(); expect(pop.locator('#status')).to_have_text(said, timeout=15_000)
    def bibcat_tab():
        found = [q for q in ctx.pages if q.url.startswith(bibcat)]
        assert len(found) == 1, [q.url for q in ctx.pages]
        return found[0]

    # a paper's page: found by its DOI; added in a bibcat tab opened behind it (not brought forward), the popup saying so
    paper = ctx.new_page(); paper.goto(pages + 'paper.html')
    pop = button(paper); expect(pop.locator('#found')).to_contain_text('DOI로 찾음 · 10.1109/CVPR.2016.90'); expect(pop.locator('#address')).to_have_count(0)  # (no place to say where bibcat is: always bibcat.ghyeok.com)
    added(pop, 'bibcat에 추가했습니다: 1개')
    b = bibcat_tab(); b.on('pageerror', lambda e: problems.append(str(e)))
    items = b.locator('[data-item]'); expect(items).to_have_count(1); expect(items.first).to_contain_text('Deep Residual Learning')
    assert worker.evaluate('async (id) => (await chrome.tabs.get(id)).active', tab_of(bibcat)) is False

    # into a collection, chosen in the popup (bibcat's, as it has them); a page with no DOI: what it says of itself
    b.keyboard.press('Shift+n'); name = b.get_by_role('textbox', name='이름 바꾸기'); name.fill('읽을 거리'); name.press('Enter')
    notes = ctx.new_page(); notes.goto(pages + 'notes.html')
    pop = button(notes); expect(pop.locator('#found')).to_contain_text('페이지 정보로 만듦'); pop.locator('#into').click(); pop.get_by_role('option', name='읽을 거리').click(); expect(pop.locator('#into')).to_contain_text('읽을 거리')
    added(pop, 'bibcat에 추가했습니다: 1개')
    expect(items.filter(has_text='Notes on residual nets')).to_contain_text('Kim')  # (into the collection shown there)
    b.locator('[data-section=all]').click(); expect(items).to_have_count(2)

    # a PDF tab: added with its file (the DOI in it looked up)
    pdf = ctx.new_page(); pdf.goto(pages + 'resnet.pdf')
    pop = button(pdf); expect(pop.locator('#found')).to_contain_text('PDF: 파일과 함께 추가')
    added(pop, 'bibcat에 추가했습니다: 1개')
    expect(items).to_have_count(3); expect(b.locator('[data-item]').filter(has=b.locator('[data-cell=files] svg'))).to_have_count(1)

    # pdfcat: its documents listed, those checked (all at first) added, each with its file
    pc = ctx.new_page(); pc.goto(pages + 'pdfcat/')
    pc.evaluate("""async (pdf) => {
        const bytes = Uint8Array.from(atob(pdf), (c) => c.charCodeAt(0))
        const db = await new Promise((r) => { const o = indexedDB.open('pdfcat', 1); o.onupgradeneeded = () => { o.result.createObjectStore('sources', { keyPath: 'id' }); o.result.createObjectStore('session') }; o.onsuccess = () => r(o.result) })
        const tx = db.transaction(['sources', 'session'], 'readwrite')
        for (const id of ['s1', 's2', 's3']) tx.objectStore('sources').put({ id, blob: new Blob([bytes], { type: 'application/pdf' }), sizes: [] })
        tx.objectStore('session').put({ docs: [['d1', 's1', '첫째.pdf'], ['d2', 's2', '둘째.pdf'], ['d3', 's3', '셋째.pdf']].map(([id, baseId, name]) => ({ id, baseId, name, pages: [{}, {}] })) }, 'state')
        await new Promise((r) => { tx.oncomplete = r })
    }""", base64.b64encode(PDF).decode())
    pop = button(pc); boxes = pop.locator('.docs input[type=checkbox]'); every = pop.locator('.row.head input')
    expect(boxes).to_have_count(3); expect(every).to_be_checked()
    boxes.nth(1).click(); expect(every).not_to_be_checked()
    # (Shift: those between too)
    boxes.nth(0).click(); boxes.nth(2).click(modifiers=['Shift']); assert [x.is_checked() for x in boxes.all()] == [False, False, False]
    every.click(); boxes.nth(1).click(); assert [x.is_checked() for x in boxes.all()] == [True, False, True]
    added(pop, 'bibcat에 추가했습니다: 2개')
    expect(items).to_have_count(5); expect(b.locator('[data-item]').filter(has=b.locator('[data-cell=files] svg'))).to_have_count(3)

    # a PDF that says nothing of itself, its DOI in its address (as Springer's): looked up by that, with its file
    spr = ctx.new_page(); spr.goto(pages + 'content/pdf/10.1109/CVPR.2016.90.pdf')
    pop = button(spr); expect(pop.locator('#found')).to_contain_text('10.1109/CVPR.2016.90')
    added(pop, 'bibcat에 추가했습니다: 1개')
    expect(items).to_have_count(6); expect(items.filter(has_text='Deep Residual Learning').filter(has=b.locator('[data-cell=files] svg'))).to_have_count(4)

    # IEEE's page of a PDF (stamp.jsp: the PDF in a frame, nothing else): its DOI from the paper's page there, the PDF from the frame
    def ieee(route):
        url = route.request.url
        if '/stamp/stamp.jsp' in url: return route.fulfill(content_type='text/html', body='<html><head><title>IEEE Xplore Full-Text PDF:</title></head><body><iframe src="https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber=10657760&ref="></iframe></body></html>')
        if '/document/10657760' in url: return route.fulfill(content_type='text/html', body='<html><script>xplGlobal.document.metadata={"title":"Deep Residual Learning for Image Recognition","doi":"10.1109/CVPR.2016.90","articleNumber":"10657760"};</script></html>')
        if 'getPDF.jsp' in url and 'tag=1' in url: return  # (its PDF never comes: left waiting)
        if 'getPDF.jsp' in url: return route.fulfill(content_type='application/pdf', body=BARE)
        route.fulfill(status=404, body='')
    ctx.route(re.compile(r'https://ieeexplore\.ieee\.org/.*'), ieee)
    stamp = ctx.new_page(); stamp.goto('https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=10657760')
    pop = button(stamp); expect(pop.locator('#found')).to_contain_text('10.1109/CVPR.2016.90'); expect(pop.locator('#found')).to_contain_text('Deep Residual Learning for Image Recognition.pdf')
    added(pop, 'bibcat에 추가했습니다: 1개')
    expect(items).to_have_count(7); expect(items.filter(has_text='Deep Residual Learning').filter(has=b.locator('[data-cell=files] svg'))).to_have_count(5)

    # (its PDF never coming: added after a while all the same, by its DOI, without it)
    stamp2 = ctx.new_page(); stamp2.route('**/stamp/stamp.jsp*', lambda r: r.fulfill(content_type='text/html', body='<html><body><iframe src="https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber=10657760&tag=1&ref="></iframe></body></html>'))
    stamp2.goto('https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber=10657760&tag=1', wait_until='commit'); stamp2.wait_for_timeout(500)
    pop = button(stamp2); expect(pop.locator('#found')).to_contain_text('10.1109/CVPR.2016.90')
    with pop.expect_event('close', timeout=60_000):
        pop.locator('#add').click(); expect(pop.locator('#status')).to_have_text('파일 없이 bibcat에 추가했습니다: 1개', timeout=60_000)
    expect(items).to_have_count(8)

    # the CSW Studio apps (family protocol 1, corecat's answerFamily): a page at *.ghyeok.com asks it straight, and is told where bibcat is; told it
    # doesn't know what it isn't made for. (The test build's ID is fixed by its key: see wxt.config.ts.)
    assert ext == 'mlphbmgdfddbjhepeemiecogbpngaohj', ext
    ASK = 'async ([id, message]) => await new Promise((r) => chrome.runtime.sendMessage(id, message, (said) => r(said ?? String(chrome.runtime.lastError?.message))))'
    ctx.route(re.compile(r'https://tabcat\.ghyeok\.com/.*'), lambda r: r.fulfill(content_type='text/html', body='<html><body>tabcat</body></html>'))
    tabcat = ctx.new_page(); tabcat.goto('https://tabcat.ghyeok.com/')
    said = tabcat.evaluate(ASK, [ext, {'type': 'hello'}])
    assert said == {'app': 'bibcat', 'version': said['version'], 'protocol': 1, 'caps': ['hello'], 'address': bibcat} and said['version'], said
    assert tabcat.evaluate(ASK, [ext, {'type': 'add', 'items': []}]) == {'ok': False, 'reason': 'unknown'}
    # any page: hello.json, to know it's there (nothing of the user's in it), bibcat's own too (its CSP lets it); one elsewhere can't ask
    ctx.route(re.compile(r'https://example\.org/.*'), lambda r: r.fulfill(content_type='text/html', body='<html><body>elsewhere</body></html>'))
    far = ctx.new_page(); far.goto('https://example.org/')
    for there in (far, b):
        hello = there.evaluate('async (id) => await (await fetch(`chrome-extension://${id}/hello.json`)).json()', ext)
        assert hello == {'app': 'bibcat', 'version': said['version'], 'protocol': 1, 'caps': ['hello']}, hello
    assert far.evaluate('typeof chrome === "undefined" || !chrome.runtime || !chrome.runtime.sendMessage'), 'a page elsewhere may talk to it'

    # what 0.1 left of linking servers of one's own (its bridge, the addresses linked and ignored): gone as it's updated
    worker.evaluate("chrome.storage.local.set({ linked: ['https://mine.example'], ignored: ['https://other.example'] })")
    worker.evaluate("chrome.scripting.registerContentScripts([{ id: 'bridge', js: ['background.js'], matches: ['https://mine.example/*'], persistAcrossSessions: true }])")
    worker.evaluate('forget1x()')
    assert worker.evaluate('(async () => (await chrome.scripting.getRegisteredContentScripts()).length)()') == 0
    assert worker.evaluate('(async () => Object.keys(await chrome.storage.local.get(["linked", "ignored"])))()') == []
    pop.close()
    worker.evaluate(f"chrome.storage.sync.set({{ address: {json.dumps(bibcat)} }})")
    ctx.close()

assert not problems, problems
print('all passed')
