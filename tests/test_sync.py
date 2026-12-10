"""A bibcat server and two browsers signed in to the same account: what's done in one is in the other at once (references, collections,
PDFs), what was there before the first sign-in comes along, and a third account sees none of it. Build first (npm run build), then:
uv run python tests/test_sync.py [folder for screenshots]"""
import os, pathlib, re, socket, sys, tempfile, threading, time
os.environ.update(BIBCAT_NO_UPDATES='1', BIBCAT_NO_DIALOG='1', BIBCAT_NO_TAILSCALE='1', BIBCAT_NO_MDNS='1')
import uvicorn
from playwright.sync_api import expect, sync_playwright
from bibcat_server import config as C
from bibcat_server.app import create_app

ROOT = pathlib.Path(__file__).resolve().parent.parent
shots = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
problems = []

with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
server = uvicorn.Server(uvicorn.Config(create_app(C.load(tempfile.mkdtemp(), port=port, dashboard=str(ROOT / 'apps/web/dist'))), host='127.0.0.1', port=port, log_level='warning'))
threading.Thread(target=server.run, daemon=True).start()
while not server.started: time.sleep(0.05)
home = f'http://127.0.0.1:{port}/'

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    def browse(name=None, password='secret-pass-1', make=False):
        ctx = browser.new_context(locale='ko-KR', viewport={'width': 1300, 'height': 820})
        ctx.route('https://**', lambda r: (problems.append(f'asked elsewhere: {r.request.url}'), r.abort()))
        if name:
            r = ctx.request.post(f'{home}api/{"setup" if make else "login"}', data={'username': name, 'password': password})
            assert r.ok, (r.status, r.text())
        page = ctx.new_page()
        page.on('pageerror', lambda e: problems.append(str(e)))
        page.on('console', lambda m: problems.append(m.text) if m.type == 'error' else None)
        return page

    a = browse('ann', make=True); a.goto(home)
    items = a.locator('[data-item]'); expect(a.get_by_role('heading', name='라이브러리가 비어 있습니다')).to_be_visible()
    expect(a.locator('nav a[href="/account"]')).to_contain_text('ann')

    # what's made in one browser: in the other, without a reload
    b = browse('ann'); b.goto(home); bitems = b.locator('[data-item]')
    a.locator('input[type=file]').first.set_input_files(str(ROOT / 'tests/files/refs.bib')); a.locator('[data-import]').get_by_role('button', name='3개 가져오기').click(); expect(items).to_have_count(3)
    expect(bitems).to_have_count(3, timeout=8000)
    a.get_by_role('button', name='새 컬렉션').click(); n = a.get_by_role('textbox', name='이름 바꾸기'); n.fill('졸업 논문'); n.press('Enter')
    expect(b.locator('[data-section=collection]', has_text='졸업 논문')).to_be_visible(timeout=8000)
    # (changed there: here too)
    bitems.filter(has_text='Deep Learning').click(); t = b.locator('[data-details] [data-field=title]'); t.fill('Deep Learning, the book'); t.press('Tab')
    expect(items.filter(has_text='Deep Learning, the book')).to_have_count(1, timeout=8000)
    # (lit up a moment, there: changed in the other browser)
    expect(items.filter(has_text='Deep Learning, the book')).to_have_attribute('data-elsewhere', re.compile('.'))
    a.wait_for_timeout(1800); items.filter(has_text='Attention').click(); expect(items.filter(has_text='Deep Learning, the book')).not_to_have_attribute('data-elsewhere', re.compile('.'))

    # a PDF attached in one: kept on the server, and opened from the other, which hadn't it
    items.filter(has_text='Attention').click()
    pdf = b'%PDF-1.4\n% attention\n%%EOF'
    a.locator('[data-details] input[type=file]').set_input_files([{'name': 'attention.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}])
    expect(a.locator('[data-details]').get_by_role('button', name='attention.pdf', exact=True)).to_be_visible()
    bitems.filter(has_text='Attention').click(); expect(b.locator('[data-details]').get_by_role('button', name='attention.pdf', exact=True)).to_be_visible(timeout=8000)
    deadline = time.time() + 8
    while time.time() < deadline and b.evaluate("fetch('/api/files').then((r) => r.json()).then((j) => j.files.length)") < 1: time.sleep(0.2)
    with b.expect_response(lambda r: '/api/files/' in r.url) as got: b.locator('[data-details]').get_by_role('button', name='attention.pdf', exact=True).click()
    assert got.value.status == 200 and got.value.body() == pdf, got.value.status
    if shots: a.screenshot(path=shots / 'sync.png')

    # gone offline, changes wait; back, they go
    b.context.set_offline(True); bitems.filter(has_text='BERT').click(); b.keyboard.press('Delete'); expect(bitems).to_have_count(2)
    b.wait_for_timeout(800); expect(items).to_have_count(3)
    b.context.set_offline(False); b.evaluate("dispatchEvent(new Event('online'))"); expect(items).to_have_count(2, timeout=10_000)
    b.reload(); expect(bitems).to_have_count(2)

    # another account: none of ann's
    a.goto(f'{home}admin'); r = a.request.post(f'{home}api/admin/users', data={'username': 'ben', 'password': 'secret-pass-2'}); assert r.ok, r.text()
    c = browse('ben', 'secret-pass-2'); c.goto(home); expect(c.get_by_role('heading', name='라이브러리가 비어 있습니다')).to_be_visible(); c.wait_for_timeout(1500); expect(c.locator('[data-item]')).to_have_count(0)
    browser.close()

server.should_exit = True
# (nor pdfcat's extension's hello.json, asked for at an address of one's own (see apps/web/src/pdfcat.ts): a browser with no extensions at
# all, as this one, holds it to the page's CSP, which an extension's files are otherwise let past)
problems = [m for m in problems if 'net::ERR_INTERNET_DISCONNECTED' not in m and 'Failed to fetch' not in m and 'Failed to load resource' not in m and 'chrome-extension://' not in m]
assert not problems, problems
print('all passed')
