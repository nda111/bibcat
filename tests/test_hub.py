"""bibcat connected to a CSW Studio server, the real way, as tabcat's and pdfcat's tests do it: a corecat server (this repo's .venv:
corecat-server's release and bibcat's plugin, apps/plugin) and the hub (corecat's own hub code, its test-hub built for
http://hub.csw.localhost:<port>; it takes http://localhost:<any port> for bibcat). The page is told the hub's address in localStorage
'bibcat:hub' (src/hub.ts: only on localhost).
- no hub: no Account button ("web only")
- connecting (the hub's /connect → the server's sign-in → yes → back): this browser's library is the account's, which had none
- a second browser of the account's: takes the account's library; what's done in one is in the other at once (references,
  collections, PDFs, kept on the server through the plugin's /api/bibcat/files)
- a third browser, with a library of its own, meeting the account's: asked (import: in a collection of its own, in the account)
- pdfcat (stood in for on the server: it answers `open`): a reference with only an address opened in it from the menu, no tab opened;
  and pdfcat asking bibcat to `add` works (as another tab of this browser would, through the hub): added at once, those already there
  left out, answered { ok, added }
- disconnecting: the account's library and its PDFs leave this browser; the others' stay; another account sees none of it
Build first (npm run build), then: uv run python tests/test_hub.py"""
import json, os, pathlib, re, socket, subprocess, tempfile, time, http.server, threading, functools
import httpx
from playwright.sync_api import expect, sync_playwright
from app import App, Quiet, ROOT, shots

def free():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

SERVER, HUB_PORT = free(), free()
SRV, HUB = f'http://127.0.0.1:{SERVER}', f'http://hub.csw.localhost:{HUB_PORT}'
PASSWORD = 'correct horse'

# the hub, corecat's own for an app's tests (@corecat/client's test-hub: it takes http://localhost:<any port> for bibcat)
hub_out = pathlib.Path(tempfile.mkdtemp(prefix='bibcat-hub-'))
subprocess.run(['node', 'node_modules/@corecat/client/test-hub/build.mjs', '--app', 'bibcat', '--out', str(hub_out)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
               env={**os.environ, 'PATH': f"{ROOT / '.venv/bin'}:{os.environ['PATH']}"})
(hub_out / '_corecat').mkdir(); (hub_out / '_corecat/site.json').write_text('{}')  # (no server's own site here: the hub asks)
hub_srv = http.server.ThreadingHTTPServer(('127.0.0.1', HUB_PORT), functools.partial(Quiet, directory=str(hub_out)))
threading.Thread(target=hub_srv.serve_forever, daemon=True).start()
# bibcat's build, as the other tests have it
web = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=ROOT / 'apps/web/dist'))
threading.Thread(target=web.serve_forever, daemon=True).start()
home = f'http://localhost:{web.server_port}/'

# the server: bibcat's plugin, and pdfcat's stood in for (it answers `open`, and keeps what it was asked, for the test to see)
data = tempfile.mkdtemp(prefix='bibcat-srv-')
SERVE = f"""
import json, pathlib
from corecat import App, config as C
from corecat.server import create_app
import bibcat_server.plugin as bibcat
import uvicorn
pdfcat = App(name='pdfcat', version='2.0.0', caps=['open'])
@pdfcat.answer('open')
def open_it(user, body):
    pathlib.Path({data!r}, 'opened.json').write_text(json.dumps(body))
    return {{'ok': True}}
import corecat.core as K
K.API_PER_MINUTE = 100_000  # (every browser of the test is one address, 127.0.0.1: the limit per address is for the world)
cfg = C.load({data!r}, port={SERVER}, hub_origins={HUB!r})
uvicorn.run(create_app(cfg, apps=[bibcat.app, pdfcat]), host='127.0.0.1', port={SERVER}, log_level='warning')
"""
server = subprocess.Popen([str(ROOT / '.venv/bin/python'), '-c', SERVE], cwd=str(ROOT), env={**os.environ, 'CORECAT_NO_UPDATES': '1', 'CORECAT_NO_MDNS': '1', 'CORECAT_NO_TAILSCALE': '1', 'CORECAT_NO_DIALOG': '1'})
problems = []
try:
    for _ in range(150):
        try:
            if httpx.get(f'{SRV}/api/core/hello').status_code == 200: break
        except httpx.HTTPError: pass
        time.sleep(0.2)
    admin = httpx.Client(base_url=SRV); admin.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
    admin.post('/api/core/admin/users', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
    boss = httpx.Client(base_url=SRV); boss.post('/api/core/login', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
    def state():
        """boss's library on the server, as the plugin's sync has it: its items, after the changes"""
        s = boss.get('/api/bibcat/sync/state').json(); assert 'ops' in s, s; items = {i['id']: i for i in ((s.get('snapshot') or {}).get('body') or {}).get('items', [])}
        colls = {c['id']: c for c in ((s.get('snapshot') or {}).get('body') or {}).get('collections', [])}
        for o in s['ops']:
            b = o['body']; into = items if b['kind'] == 'item' else colls
            if b['value']: into[b['id']] = b['value']
            else: into.pop(b['id'], None)
        return items, colls
    waiter = []  # (a page to wait on: time.sleep would hold up the browser's requests, which this test's routes answer)
    def until(what, test, seconds=15):
        for _ in range(seconds * 5):
            got = what()
            if test(got): return got
            waiter[0].wait_for_timeout(200) if waiter else time.sleep(0.2)
        raise AssertionError(f'never: {got!r}'[:600])

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        def browse(hub=True):
            ctx = browser.new_context(locale='ko-KR', viewport={'width': 1400, 'height': 860})
            ok = re.compile(r'^https?://(localhost|127\.0\.0\.1|hub\.csw\.localhost)[:/]')
            ctx.route(re.compile(r'^https?://.*'), lambda r: r.continue_() if ok.match(r.request.url) else (problems.append(f'asked elsewhere: {r.request.url}'), r.abort()))
            if hub: ctx.add_init_script(f"if (location.href.startsWith({json.dumps(home)})) localStorage.setItem('bibcat:hub', {json.dumps(HUB)})")
            a = App(ctx, home); a.account = a.page.locator('#btn-account')
            if os.environ.get('SAY'): a.page.on('console', lambda m: print('>>', m.type, m.text[:300], flush=True))
            return a
        def connect(a, name, then=None):
            page = a.page
            a.account.click(); page.wait_for_selector('#account-connect', state='visible'); page.click('#account-connect')
            page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load')
            page.fill('#server', SRV); page.click('button'); page.wait_for_url(lambda u: u.startswith(SRV), timeout=15_000)
            page.wait_for_selector('#username', state='visible'); page.fill('#username', name); page.fill('#password', PASSWORD); page.keyboard.press('Enter')
            page.wait_for_url(lambda u: u.startswith(f'{SRV}/connect?')); page.wait_for_selector('#go', state='visible'); page.click('#go')
            page.wait_for_url(lambda u: u.startswith(home), timeout=15_000)
            if then: then()
            expect(a.account).to_have_attribute('aria-label', name, timeout=15_000)

        # no hub here (localhost itself, nothing given): web only, no Account button
        w = browse(hub=False); expect(w.page.get_by_role('button', name='정보')).to_be_visible(); w.page.wait_for_timeout(500); expect(w.account).to_have_count(0); w.page.context.close()

        # a library of this browser's own, then connected: the account, which had none, gets it
        a = browse(); waiter.append(a.page); expect(a.account).to_have_text('계정', timeout=15_000)
        a.take(str(ROOT / 'tests/files/refs.bib')); expect(a.items).to_have_count(3)
        a.account.click(); expect(a.page.locator('#account')).to_contain_text('CSW Studio 서버에 연결하면'); a.page.keyboard.press('Escape'); expect(a.page.locator('#account')).to_have_count(0)
        connect(a, 'boss')
        items, _ = until(state, lambda s: len(s[0]) == 3)
        a.account.click(); expect(a.page.locator('#account-name')).to_have_text('boss'); expect(a.page.locator('#account-server')).to_have_text(f'127.0.0.1:{SERVER}')
        expect(a.page.locator('#account-sync')).to_have_attribute('data-sync', 'synced', timeout=15_000); a.shot('hub-account'); a.page.keyboard.press('Escape')
        # (where an offered reference would go: the account's library, on its server)
        a.shot('hub-a')

        # a second browser of boss's, with nothing: takes the account's; what's done in one is in the other at once
        b = browse(); connect(b, 'boss'); expect(b.items).to_have_count(3, timeout=15_000)
        a.page.get_by_role('button', name='새 컬렉션').click(); n = a.page.get_by_role('textbox', name='이름 바꾸기'); n.fill('졸업 논문'); n.press('Enter')
        expect(b.page.locator('[data-section=collection]', has_text='졸업 논문')).to_be_visible(timeout=15_000)
        b.items.filter(has_text='Deep Learning').click(); t = b.details.locator('[data-field=title]'); t.fill('Deep Learning, the book'); t.press('Tab')
        expect(a.items.filter(has_text='Deep Learning, the book')).to_have_count(1, timeout=15_000)
        expect(a.items.filter(has_text='Deep Learning, the book')).to_have_attribute('data-elsewhere', re.compile('.'))
        # (loaded again: the library as it was, caught up from the server; nothing lit up as if it had just been changed)
        a.page.wait_for_timeout(2000); a.page.reload(); expect(a.items).to_have_count(3)
        for _ in range(6): a.page.wait_for_timeout(500); assert a.page.locator('[data-elsewhere]').count() == 0
        # a PDF attached in one: on the server (the plugin), and opened from the other, which hadn't it
        a.items.filter(has_text='Attention').click()
        pdf = b'%PDF-1.4\n% attention\n%%EOF'
        a.details.locator('input[type=file]').set_input_files([{'name': 'attention.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}])
        expect(a.details.get_by_role('button', name='attention.pdf', exact=True)).to_be_visible()
        until(lambda: boss.get('/api/bibcat/files').json()['files'], lambda f: len(f) == 1)
        b.items.filter(has_text='Attention').click(); expect(b.details.get_by_role('button', name='attention.pdf', exact=True)).to_be_visible(timeout=15_000)
        b.details.get_by_role('button', name='attention.pdf', exact=True).click()
        until(lambda: b.page.evaluate("new Promise((done) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const g = r.result.transaction('files').objectStore('files').count(); g.onsuccess = () => done(g.result) } })"), lambda n: n == 1)

        # a third browser, with a library of its own, meeting boss's: asked; imported, in a collection of its own
        c = browse(); c.take(str(ROOT / 'tests/files/refs.bib')); expect(c.items).to_have_count(3)
        # (a PDF attached here before it's ever connected: sent once it is)
        c.items.filter(has_text='Deep Learning').click(); c.details.locator('input[type=file]').set_input_files([{'name': 'before.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4\n% attached before connecting\n%%EOF'}])
        expect(c.details.get_by_role('button', name='before.pdf', exact=True)).to_be_visible()
        connect(c, 'boss', then=lambda: expect(c.page.locator('#first-connect')).to_contain_text('참고문헌 3개, 컬렉션 0개', timeout=15_000))
        first = c.page.locator('#first-connect'); expect(first).to_contain_text('참고문헌 3개, 컬렉션 1개')
        c.shot('hub-first')
        expect(first.locator('input[value="import"]')).to_be_checked(); c.page.click('#choice-ok'); expect(first).to_have_count(0)
        expect(c.page.get_by_text('이 브라우저의 참고문헌을 계정의 새 컬렉션에 넣었습니다')).to_be_visible()
        _, colls = until(state, lambda s: any(x['name'] == '이 브라우저에서 가져옴' for x in s[1].values()))
        until(state, lambda s: len(s[0]) == 6)
        until(lambda: boss.get('/api/bibcat/files').json()['files'], lambda f: len(f) == 2)  # (before.pdf: there now)
        expect(a.page.locator('[data-section=collection]', has_text='이 브라우저에서 가져옴')).to_be_visible(timeout=15_000); expect(a.items).to_have_count(6, timeout=15_000)

        # pdfcat, through the server: a paper at an address opened in it from the menu (its "Open in pdfcat"), no tab opened
        b.page.evaluate('(h) => { location.hash = h }', '#add=' + __import__('urllib.parse').parse.quote(json.dumps({'type': 'article-journal', 'title': 'A Paper At An Address', 'URL': 'https://papers.example.org/paper.pdf'})))
        b.page.locator('[data-offered]').get_by_role('button', name='1개 추가').click(); expect(b.items.filter(has_text='A Paper At An Address')).to_have_count(1)
        pages = len(b.page.context.pages); b.items.filter(has_text='A Paper At An Address').click(button='right')
        b.page.get_by_role('menu').get_by_role('menuitem', name='pdfcat으로 열기').click()
        def opened():
            try: return json.loads((pathlib.Path(data) / 'opened.json').read_text())
            except (OSError, ValueError): return None  # (not there yet, or being written)
        said = until(opened, bool)
        assert said == {'url': 'https://papers.example.org/paper.pdf', 'mode': 'view'}, said
        b.page.wait_for_timeout(500); assert len(b.page.context.pages) == pages
        # pdfcat asking bibcat to `add`, as another tab of this browser would (corecat's family, through the hub's channel): added at once,
        # the one already there left out
        hub_frame = next(f for f in b.page.frames if f.url.startswith(HUB))
        ASK = """(works) => new Promise((done) => { const c = new BroadcastChannel('corecat-family'), id = crypto.randomUUID()
          c.onmessage = (e) => { if (e.data.kind === 'reply' && e.data.to === 'test' && e.data.id === id) done(e.data.body ?? e.data.error) }
          c.postMessage({ kind: 'ask', to: 'bibcat', ask: { via: 'browser', from: 'pdfcat', type: 'add', id, body: { works } }, from: 'test' }) })"""
        said = hub_frame.evaluate(ASK, [{'type': 'article-journal', 'title': 'Sent From pdfcat', 'author': [{'family': 'Kim'}]}, {'type': 'article-journal', 'title': 'Attention Is All You Need', 'author': [{'family': 'Vaswani', 'given': 'Ashish'}]}])
        assert said == {'ok': True, 'added': 1}, said
        expect(b.page.get_by_text('pdfcat에서 1개 추가함')).to_be_visible(); expect(b.items.filter(has_text='Sent From pdfcat')).to_have_count(1)
        expect(a.items.filter(has_text='Sent From pdfcat')).to_have_count(1, timeout=15_000)

        # references sent to another account: in cat's mailbox, with the note; added there as cat chooses (the offered dialog)
        d = browse(); connect(d, 'cat'); expect(d.page.locator('#btn-mail')).to_be_visible(timeout=15_000)
        b.items.filter(has_text='Attention').first.click(button='right'); b.page.get_by_role('menu').get_by_role('menuitem', name='계정에 보내기…').click()
        send = b.page.locator('#send'); expect(send).to_contain_text('참고문헌 1개 보내기')
        b.page.locator('#send-user').press_sequentially('ca'); expect(b.page.locator('#send-found li')).to_have_count(1); b.page.locator('#send-user').press('Enter')
        expect(b.page.locator('#send-user')).to_have_value('cat'); b.page.fill('#send-note', '이 논문 읽어 보세요'); b.page.click('#send-go')
        expect(b.page.get_by_text('cat님에게 참고문헌 1개를 보냈어요')).to_be_visible(); expect(send).to_have_count(0)
        expect(d.page.locator('#btn-mail .mail-badge')).to_have_attribute('data-n', '1', timeout=15_000)
        d.shot('hub-badge')
        d.page.click('#btn-mail'); row = d.page.locator('#mail .mail-row:has(.mail-act), #mail .mail-row:has(.mail-answer.done)'); expect(row).to_contain_text('boss님이 참고문헌 1개를 보냈어요'); expect(row).to_contain_text('이 논문 읽어 보세요')
        d.shot('hub-mail')
        row.locator('.mail-act').click(); offered = d.page.locator('[data-offered]'); expect(offered.locator('[data-from]')).to_contain_text('boss님이 보냄')
        offered.get_by_role('button', name='1개 추가').click(); expect(d.items.filter(has_text='Attention')).to_have_count(1)
        d.page.click('#btn-mail'); expect(row.locator('.mail-answer')).to_have_text('추가함'); d.page.click('#mail-close')

        # a PDF whose sending fails (the server not reached just then): said in Account; once it can be, Send now sends it
        files = idb_files = lambda x: x.page.evaluate("new Promise((done) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const g = r.result.transaction('files').objectStore('files').count(); g.onsuccess = () => done(g.result) } })")
        blocked = [True]
        def block(route):
            if route.request.method == 'PUT' and blocked[0]: return route.abort()
            route.continue_()
        b.page.context.route(re.compile(r'.*/api/bibcat/files/[0-9a-f]{64}$'), block)
        b.items.filter(has_text='Deep Learning, the book').first.click()
        b.details.locator('input[type=file]').set_input_files([{'name': 'retried.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4\n% sent again\n%%EOF'}])
        b.account.click(); expect(b.page.locator('#account-unsent')).to_contain_text('1개', timeout=15_000)
        blocked[0] = False; b.page.locator('#account-unsent').get_by_role('button', name='지금 보내기').dispatch_event('click')
        until(lambda: boss.get('/api/bibcat/files').json()['files'], lambda f: len(f) == 3)
        expect(b.page.locator('#account-unsent')).to_have_count(0, timeout=15_000); b.page.keyboard.press('Escape')

        # a collection shared: boss's "공동 연구", with a reference filed only there (it goes with it) and one filed elsewhere too (copied)
        b.page.get_by_role('button', name='새 컬렉션').click(); n = b.page.get_by_role('textbox', name='이름 바꾸기'); n.fill('공동 연구'); n.press('Enter')
        joint = b.page.locator('[data-section=collection]', has_text='공동 연구'); expect(joint).to_be_visible()
        for title in ('Deep Learning, the book', 'BERT'):
            b.items.filter(has_text=title).first.click(); b.page.wait_for_timeout(200)
            box = b.items.filter(has_text=title).first.bounding_box(); jb = joint.bounding_box()
            b.page.mouse.move(box['x'] + 60, box['y'] + box['height'] / 2); b.page.mouse.down(); b.page.mouse.move(box['x'] + 80, box['y'] + 10, steps=4)
            b.page.mouse.move(jb['x'] + 40, jb['y'] + jb['height'] / 2, steps=12); b.page.mouse.up(); b.page.wait_for_timeout(300)
        joint.click(); expect(b.items).to_have_count(2)
        joint.click(button='right'); b.page.get_by_role('menu').get_by_role('menuitem', name='공유…').click()
        share = b.page.locator('#share'); expect(share.locator('#share-title')).to_have_text('공유 컬렉션')
        b.page.locator('#share-user').fill('cat'); b.page.click('#share-go'); b.shot('hub-share')
        expect(share.locator('.share-item')).to_have_count(2, timeout=15_000)
        b.page.click('#share-close') if b.page.locator('#share-close').count() else b.page.keyboard.press('Escape'); expect(share).to_have_count(0)
        expect(b.page.locator('h1 .ws-share')).to_be_visible(timeout=15_000); expect(joint.locator('svg.lucide-folder-symlink')).to_have_count(1)
        expect(b.items.locator('[data-shared]')).to_have_count(2)  # (its references marked as shared, while someone else is asked or in it)
        b.page.locator('h1 .ws-share').hover(); b.page.wait_for_timeout(600); b.shot('hub-head')
        # tidying up: each bundle on its own: the shared BERT and boss's own copy of it are two on purpose, not made one
        b.page.locator('[data-tools]').get_by_role('button', name='서지 정리').click(); tidy = b.page.locator('[data-tidy]'); expect(tidy).to_be_visible()
        b.page.wait_for_timeout(300); groups = tidy.locator('[data-group]').all_inner_texts()
        assert groups and not any('BERT' in g for g in groups), groups  # (boss's own two "Attention" still are)
        b.page.keyboard.press('Escape'); expect(tidy).to_have_count(0)
        # cat: the invite in the mailbox; accepted, the collection apart ("공유받은 컬렉션"), its references with it
        expect(d.page.locator('#btn-mail .mail-badge')).to_have_attribute('data-n', '1', timeout=15_000)
        d.page.click('#btn-mail'); invite = d.page.locator('#mail .mail-row', has_text='공유했어요'); expect(invite).to_contain_text('boss님이 공동 연구 컬렉션을 공유했어요')
        invite.locator('.mail-accept').click(); expect(invite.locator('.mail-answer')).to_have_text('수락함'); d.page.click('#mail-close')
        theirs = d.page.locator('[data-received] [data-section=collection]', has_text='공동 연구'); expect(theirs).to_be_visible(timeout=15_000)
        theirs.click(); expect(d.items).to_have_count(2, timeout=15_000); expect(d.page.locator('h1 .ws-readonly')).to_contain_text('편집 가능')
        # (its PDF, attached by boss: cat has it too, from boss's files on the server, as the share's data names it)
        d.items.filter(has_text='Deep Learning, the book').click(); d.details.get_by_role('button', name='retried.pdf', exact=True).click()
        until(lambda: idb_files(d), lambda n: n >= 1)
        # what one changes, the other has
        d.items.filter(has_text='BERT').click(); f = d.details.locator('[data-field=title]'); f.fill('BERT, shared'); f.press('Tab')
        joint.click(); expect(b.items.filter(has_text='BERT, shared')).to_have_count(1, timeout=15_000)
        # (the copy left in boss's own library: unchanged; the one only in the shared collection went with it, not copied)
        b.page.locator('[data-section=all]').click(); expect(b.items.filter(has_text='BERT: Pre-training')).to_have_count(1); expect(b.items.filter(has_text='Deep Learning, the book')).to_have_count(1)
        # cat leaves: the collection and its references gone from cat's; boss's stay
        theirs.click(button='right'); d.page.get_by_role('menu').get_by_role('menuitem', name='나가기').click(); d.page.click('#confirm-ok')
        expect(theirs).to_have_count(0, timeout=15_000); expect(d.items.filter(has_text='BERT, shared')).to_have_count(0)
        joint.click(); expect(b.items).to_have_count(2)
        # (no one else in it now: its icon a plain folder again in boss's sidebar, as its heading has no people button)
        expect(joint.locator('svg.lucide-folder-symlink')).to_have_count(0, timeout=15_000); expect(joint.locator('svg.lucide-folder')).to_have_count(1)
        expect(b.items.locator('[data-shared]')).to_have_count(0)  # (nor its references marked as shared)
        expect(b.page.locator('h1 .ws-share')).to_have_count(0)

        # disconnected (asked once more, as tabcat asks it): the account's library leaves this browser, with its PDFs; the others keep theirs
        a.account.click(); a.page.wait_for_selector('#account-disconnect', state='visible'); a.page.click('#account-disconnect')
        expect(a.page.locator('#confirm')).to_contain_text('연결을 끊을까요'); a.page.click('#confirm-ok')
        expect(a.page.locator('#account-connect')).to_be_visible(timeout=15_000); a.page.keyboard.press('Escape'); expect(a.account).to_have_text('계정')
        expect(a.items).to_have_count(0, timeout=15_000); expect(a.page.get_by_role('heading', name='라이브러리가 비어 있습니다')).to_be_visible()
        a.page.reload(); expect(a.page.get_by_role('heading', name='라이브러리가 비어 있습니다')).to_be_visible(); expect(a.items).to_have_count(0)
        assert a.page.evaluate("new Promise((done) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const g = r.result.transaction('files').objectStore('files').count(); g.onsuccess = () => done(g.result) } })") == 0
        b.page.locator('[data-section=all]').click(); expect(b.items).to_have_count(8); assert len(state()[0]) == 6  # (two in the shared collection: its share's, not the account's own)
        if shots: c.page.screenshot(path=shots / 'hub-c.png')

        # another account: none of boss's but what it chose to add
        cat = httpx.Client(base_url=SRV); cat.post('/api/core/login', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
        s = cat.get('/api/bibcat/sync/state').json(); mine = {o['body']['id']: o['body']['value'] for o in s['ops']}; assert [v['csl']['title'] for v in mine.values() if v] == ['Attention Is All You Need'], mine  # (only what cat added from boss's mail)
        assert cat.get('/api/bibcat/files').json()['files'] == []
        for x in (a, b, c, d): problems.extend(x.problems)
        browser.close()
finally:
    server.terminate(); server.wait(10); hub_srv.shutdown(); web.shutdown()
# (the hub's iframe and the server's pages ask for what a test hub and server haven't: their 404s, in the console, aren't bibcat's)
problems = [m for m in problems if not m.startswith('Failed to load resource: the server responded with a status of 404')]
# (the PDF's sending made to fail, as the test does, while it's blocked)
problems = [m for m in problems if m != 'Failed to load resource: net::ERR_FAILED']
assert not problems, problems
print('all passed')
