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
  not made twice, answered { ok, added, there } (several pages asked at once: test_added.py)
- disconnecting: the account's library and its PDFs leave this browser; the others' stay; another account sees none of it
Build first (npm run build), then: uv run python tests/test_hub.py"""
import urllib.parse
import hashlib, json, os, pathlib, re, socket, subprocess, tempfile, time, http.server, threading, functools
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
# (CVF, made up: its list of CVPR 2016, and a PDF)
import io
def cvf(url, timeout):
    said = b'%PDF-1.5 as CVPR had it' if url.endswith('_paper.pdf') else b'<dt class="ptitle"><br><a href="x.html">Deep Purring for Cat Recognition</a></dt><input name="query" value="Ilse Marrow"><a href="papers/Marrow_paper.pdf">pdf</a>' if url == 'https://openaccess.thecvf.com/CVPR2016' else b''
    return (200 if said else 404), '', io.BytesIO(said)
bibcat._paper_open = cvf
pdfcat = App(name='pdfcat', version='2.0.0', caps=['open'])
@pdfcat.answer('open')
def open_it(user, body):
    pathlib.Path({data!r}, 'opened.json').write_text(json.dumps(body))
    return {{'ok': True}}
dbcat = App(name='dbcat', version='1.0.0', drive=True)  # (the files app, stood in for: the test does in it what a person would)
# (askcat, stood in for: it answers each question "Purr." and keeps what it was asked, for the test to see)
from fastapi import HTTPException
askcat = App(name='askcat', version='1.0.0', provides=['ask'])
@askcat.provide('ask')
class Asker:
    def __init__(self, core): self.runs = {{}}
    def ready(self, user): return {{'ready': True, 'model': 'tiny'}}
    def start(self, asking):
        run = f'r{{len(self.runs) + 1}}'; self.runs[run] = asking.user['id']
        pathlib.Path({data!r}, 'asked.json').write_text(json.dumps({{'app': asking.app, 'prompt': asking.prompt, 'context': asking.context}}))
        asking.lent.close(); return {{'run': run, 'chat': 'c1'}}
    def state(self, user, app, run, after, tafter):
        if self.runs.get(run) != user['id']: raise HTTPException(404, 'no such run')
        return {{'at': 1, 'text': 'Purr.'[after:], 'done': True}}
    def stop(self, user, app, run): pass
    def approve(self, user, app, run, card, say, words): return True
    def picture(self, user, app, data, type): return {{'file': 'p'}}
import corecat.core as K
K.API_PER_MINUTE = 100_000  # (every browser of the test is one address, 127.0.0.1: the limit per address is for the world)
cfg = C.load({data!r}, port={SERVER}, hub_origins={HUB!r})
served = create_app(cfg, apps=[bibcat.app, pdfcat, dbcat, askcat])
@served.post('/test/organize')  # (askcat's call of bibcat_organize, stood in for: as boss, no card)
def _organize(body: dict):
    core = served.state.core; u = core.db.one("select * from users where username = 'boss'")
    with core.tools.call(u, 'bibcat', 'organize', {{'plan': body['plan']}}, by='test') as r: return r.public()
@served.post('/test/cite')  # (askcat's call of bibcat_cite, a page tool: answered by the page open)
def _cite(body: dict):
    core = served.state.core; u = core.db.one("select * from users where username = 'boss'")
    try:
        with core.tools.call(u, 'bibcat', 'cite', body, by='test') as r: return r.public()
    except Exception as e: return {{'error': getattr(e, 'code', ''), 'message': str(e)}}
uvicorn.run(served, host='127.0.0.1', port={SERVER}, log_level='warning')
"""
# (OpenReview, made up: the server asks it for the reference check, as it would the real one)
import http.server as _H, threading as _T
class _OpenReview(_H.BaseHTTPRequestHandler):
    def do_GET(self):
        # (one withdrawn, by its title; anything else asked for: the one taken)
        out = 'Address' in urllib.parse.unquote_plus(self.path)
        said = json.dumps({'notes': [{'forum': 'made2', 'pdate': 1700000000000, 'content': {'title': {'value': 'A Paper At An Address'}, 'authors': {'value': []}, 'venue': {'value': 'ICLR 2024 Conference Withdrawn Submission'}, 'venueid': {'value': 'ICLR.cc/2024/Conference/Withdrawn_Submission'}}}] if out else [{'forum': 'made1', 'pdate': 1700000000000, 'content': {'title': {'value': 'Sent From pdfcat'}, 'authors': {'value': ['Minji Kim']}, 'venue': {'value': 'ICLR 2024 poster'}, 'venueid': {'value': 'ICLR.cc/2024/Conference'}}}]}).encode()
        self.send_response(200); self.send_header('content-type', 'application/json'); self.end_headers(); self.wfile.write(said)
    def log_message(self, *a): pass
_or = _H.ThreadingHTTPServer(('127.0.0.1', 0), _OpenReview); _T.Thread(target=_or.serve_forever, daemon=True).start()
server = subprocess.Popen([str(ROOT / '.venv/bin/python'), '-c', SERVE], cwd=str(ROOT), env={**os.environ, 'CORECAT_NO_UPDATES': '1', 'BIBCAT_OPENREVIEW_URL': f'http://127.0.0.1:{_or.server_port}/notes/search', 'CORECAT_NO_MDNS': '1', 'CORECAT_NO_TAILSCALE': '1', 'CORECAT_NO_DIALOG': '1'})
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
    def in_drive(content, name='', **o):
        """A file put in boss's files in dbcat (or a new version of one there: replace=)"""
        h = hashlib.sha256(content).hexdigest(); D = '/api/dbcat/store'
        u = boss.post(f'{D}/uploads', json={'name': name, 'size': len(content), 'type': 'application/pdf', 'sha256': h, 'blocks': [[h, len(content)]], **o}); u.raise_for_status(); u = u.json()
        if u['missing']: boss.put(f"{D}/uploads/{u['upload']}/blocks/{h}", content=content).raise_for_status()
        return boss.post(f"{D}/uploads/{u['upload']}/done", json={}).json()
    has = lambda content: next((f for f in boss.get('/api/bibcat/files').json()['files'] if f['hash'] == hashlib.sha256(content).hexdigest()), None)
    def here(x, name=None):
        """The dialog that asks where, answered: where it starts"""
        expect(x.page.locator('#drive-pick')).to_be_visible(); ok = x.page.locator('#drive-pick-ok'); expect(ok).to_be_enabled()
        if name: expect(x.page.locator('#drive-pick-name')).to_have_value(name)
        ok.click(); expect(x.page.locator('#drive-pick')).to_have_count(0)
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
        def allow(page, name):
            """On the server's pages: signed in as `name` (chosen, if signed in there before), and connected"""
            # (whatever's asked, as it comes, until it's back: the page goes from one to the other by itself)
            for _ in range(100):
                if page.url.startswith(home): return
                try:
                    if page.locator('#pick').is_visible():
                        known = page.locator('#pick button', has_text=name); (known if known.count() else page.locator('#pick button', has_text='다른 계정으로')).first.click(timeout=2000)
                    elif page.locator('#username').is_visible(): page.fill('#username', name, timeout=1000); page.fill('#password', PASSWORD, timeout=1000); page.keyboard.press('Enter'); page.wait_for_timeout(800)
                    elif page.locator('#go').is_visible(): page.click('#go', timeout=2000)
                except Exception: pass  # (gone on to the next meanwhile)
                page.wait_for_timeout(200)
        def connect(a, name, then=None):
            page = a.page
            a.account.click(); page.wait_for_selector('#account-connect', state='visible'); page.click('#account-connect')
            page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load')
            page.fill('#server', SRV); page.click('button'); page.wait_for_url(lambda u: u.startswith(SRV), timeout=15_000)
            allow(page, name)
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

        # askcat (corecat 1.13's command window): the cat at the bottom right, wearing the mortarboard; about one reference, from its details;
        # about several, from their menu; Ctrl+K about what's open; what it's about, its details and id
        asked = lambda: json.loads((pathlib.Path(data) / 'asked.json').read_text())
        cat, box, field = a.page.locator('[data-command-cat]'), a.page.locator('[data-command-box]'), a.page.locator('[data-command-field]')
        expect(cat).to_be_visible(); assert a.page.locator('[data-command-cat] [data-cat-item=head]').count() == 1
        a.items.filter(has_text='Deep Learning').click(); about = a.details.locator('[data-ask-about]'); expect(about).to_contain_text('askcat에게 묻기'); about.click()
        expect(box).to_be_visible(); expect(a.page.locator('[data-command-scope="picked"]')).to_have_attribute('aria-checked', 'true'); expect(field).to_be_focused()
        expect(a.page.locator('[data-command-suggestion]').first).to_be_visible()
        a.page.keyboard.type('What is it about?'); a.page.keyboard.press('Enter')
        expect(a.page.locator('[data-command-answer]')).to_contain_text('Purr.', timeout=15_000); said = asked(); assert said['app'] == 'bibcat' and said['prompt'] == 'What is it about?' and said['context'][0]['kind'] == 'text', said
        assert said['context'][0]['text'].startswith('Deep Learning') and 'bibcat id: ' in said['context'][0]['text'], said; a.shot('hub-ask-one')
        expect(box).to_be_visible(); a.page.wait_for_timeout(600); a.page.keyboard.press('Escape'); expect(box).to_have_count(0); expect(about).to_be_visible()
        a.items.filter(has_text='Deep Learning').click(); a.items.filter(has_text='Attention').click(modifiers=['ControlOrMeta']); a.items.filter(has_text='Attention').click(button='right')
        a.page.mouse.move(5, 5); m = a.page.get_by_role('menuitem', name='askcat에게 묻기'); m.focus(); m.press('Enter'); expect(box).to_be_visible(); expect(a.page.locator('[data-command-scope="picked"]')).to_contain_text('2개 선택'); expect(field).to_be_focused()  # (the pointer off the rows: a row's tip checks its reference)
        a.page.keyboard.type('Compare them'); a.page.keyboard.press('Enter')
        for _ in range(150):
            if asked()['prompt'] == 'Compare them': break
            a.page.wait_for_timeout(100)
        expect(a.page.locator('[data-command-answer]')).to_contain_text('Purr.', timeout=15_000); assert asked()['context'][0]['text'].count('bibcat id: ') == 2, asked(); a.shot('hub-ask-these')
        a.page.keyboard.press('Escape'); expect(box).to_have_count(0); a.page.keyboard.press('Escape')
        # (Ctrl+K, nothing picked: the library)
        a.page.keyboard.press('Control+k'); expect(box).to_be_visible(); expect(a.page.locator('[data-command-scope="library"]')).to_have_attribute('aria-checked', 'true')
        a.page.keyboard.press('Escape'); expect(box).to_have_count(0)
        # (citing in a style: a page tool, answered by this page, citation-js's. Asked from another thread: the page's requests pass this test's
        # routes, which run only while Playwright is waited on here)
        deep = next(i['id'] for i in items.values() if 'Deep Learning' in i['csl']['title'])
        import concurrent.futures as _cf
        with _cf.ThreadPoolExecutor(1) as pool:
            asking = pool.submit(lambda: httpx.post(f'{SRV}/test/cite', json={'ids': [deep], 'style': 'apa', 'in_text': True}, timeout=40).json())
            while not asking.done(): a.page.wait_for_timeout(100)
            got = asking.result()
        assert 'Goodfellow' in got['data']['bibliography'] and got['data']['in_text'].startswith('(Goodfellow'), got

        # askcat organizing the library (a step of the server's, corecat 1.12): one entry on bibcat's Undo, undone and redone there at once
        done = httpx.post(f'{SRV}/test/organize', json={'plan': ['new: Tidy/Deep', 'file: ' + next(i['id'] for i in items.values() if 'Deep Learning' in i['csl']['title']) + ' => Tidy/Deep']}).json()
        assert done['undo']['id'].startswith('s'), done
        tidy = a.page.locator('[data-section=collection]', has_text='Tidy'); expect(tidy).to_be_visible(timeout=15_000)
        top = lambda what: a.page.get_by_role('button', name=what, exact=True)
        top('실행 취소').click(); expect(tidy).to_have_count(0, timeout=15_000)
        top('다시 실행').click(); expect(tidy).to_be_visible(timeout=15_000)
        top('실행 취소').click(); expect(tidy).to_have_count(0, timeout=15_000)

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
        a.shot('hub-attach'); here(a, 'attention.pdf')  # (where to keep it, asked: AppData/bibcat/PDFs to begin with)
        expect(a.details.get_by_role('button', name='attention.pdf', exact=True)).to_be_visible()
        # (2.1: a file of boss's own, in their files, as dbcat shows it; the reference has its node, for the others; where it's used, told)
        node = until(lambda: (has(pdf) or {}).get('node'), bool); D = f'/api/dbcat/store/{node}'
        there = boss.get(D).json(); assert there['name'] == 'attention.pdf' and [x['name'] for x in there['path']][-3:] == ['AppData', 'bibcat', 'PDFs'], there
        until(state, lambda s: any(f.get('node') == node for i in s[0].values() for f in i.get('files', [])))
        until(lambda: boss.get(f'{D}/uses').json()['uses'], lambda u: len(u) == 1 and u[0]['app'] == 'bibcat' and u[0]['label'].startswith('Attention'))
        row = a.details.locator('[data-attachment] button[title]').first; expect(row).to_have_attribute('title', re.compile('^내 파일 / AppData / bibcat / PDFs / .+')); expect(a.details.get_by_text('AppData')).to_have_count(0)  # (where it is: in its tooltip only)
        b.items.filter(has_text='Attention').click(); expect(b.details.get_by_role('button', name='attention.pdf', exact=True)).to_be_visible(timeout=15_000)
        old_way = []
        def by_hash(route):  # (2.1 opens it by its node in the storage, not the old way)
            if route.request.method == 'GET': old_way.append(route.request.url)
            route.continue_()
        b.page.context.route(re.compile(r'.*/api/bibcat/files/[0-9a-f]{64}$'), by_hash)
        b.details.get_by_role('button', name='attention.pdf', exact=True).click()
        until(lambda: b.page.evaluate("new Promise((done) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const g = r.result.transaction('files').objectStore('files').count(); g.onsuccess = () => done(g.result) } })"), lambda n: n == 1)
        assert not old_way, old_way; b.page.context.unroute(re.compile(r'.*/api/bibcat/files/[0-9a-f]{64}$'))

        # what becomes of it in dbcat, followed in both: renamed; a new version (saved in pdfcat, say: opened, it's that one); in the trash
        # (said, not opened), and brought back from here
        boss.patch(D, json={'name': 'Attention, renamed.pdf'}).raise_for_status()
        for x in (a, b): expect(x.details.get_by_role('button', name='Attention, renamed.pdf', exact=True)).to_be_visible(timeout=15_000)
        newer = pdf + b'\n% annotated'; in_drive(newer, replace=node)
        until(state, lambda s: any(f.get('hash') == hashlib.sha256(newer).hexdigest() and f.get('node') == node for i in s[0].values() for f in i.get('files', [])))
        boss.delete(D).raise_for_status(); row = a.details.locator('[data-attachment]')
        expect(row).to_have_attribute('data-trashed', 'true', timeout=15_000); expect(row.locator('[data-said]')).to_have_text('휴지통에 있음 · 30일 남음')
        expect(row.get_by_role('button', name='Attention, renamed.pdf', exact=True)).to_be_disabled(); a.shot('hub-trashed')
        # (how long it's kept still, as the server says: many days, few, the last; one that doesn't say)
        goes = [None]
        def said(r):
            got = r.fetch(); now = got.json()
            for f in now['files'].values():
                if f['state'] == 'trash':
                    assert abs(f.pop('goes') - time.time() - 30 * 86400) < 120
                    if goes[0]: f['goes'] = goes[0]
            r.fulfill(response=got, json=now)
        a.page.route('**/api/bibcat/files/settle', said)
        noon = time.mktime((*time.localtime()[:3], 12, 0, 0, 0, 0, -1))
        for at, words, few in ((noon + 12 * 86400, '휴지통에 있음 · 12일 남음', False), (noon + 4 * 86400, '휴지통에 있음 · 4일 남음', False), (noon + 3 * 86400, '휴지통에 있음 · 3일 남음', True), (time.time(), '휴지통에 있음 · 오늘 삭제', True), (time.time() - 86400, '휴지통에 있음 · 오늘 삭제', True), (None, '파일이 휴지통에 있음', False)):
            goes[0] = at; a.page.reload(); a.items.filter(has_text='Attention').first.click(); expect(row.locator('[data-said]')).to_have_text(words, timeout=15_000); expect(row.locator('[data-restore]')).to_be_visible()
            if at: assert ('amber' in row.locator('[data-goes]').get_attribute('class')) == few and str(time.localtime(at).tm_year) in row.locator('[data-said]').get_attribute('title'), words
            a.shot(f'hub-goes-{words[-5:].strip()}')
        a.page.unroute('**/api/bibcat/files/settle')
        row.locator('[data-restore]').click(); expect(row.locator('[data-said]')).to_have_count(0, timeout=15_000); assert not boss.get(D).json()['in_trash']
        # one from dbcat: picked there, not copied; taken off, it stays there, and goes to the trash there only as that's said
        mine = b'%PDF-1.4\n% my own\n%%EOF'; own = in_drive(mine, 'My own.pdf')
        a.items.filter(has_text='BERT').click(); a.details.locator('[data-from-drive]').click(); pick = a.page.locator('#drive-pick')
        pick.get_by_role('option').filter(has_text='My own').click(); a.shot('hub-from-dbcat'); a.page.locator('#drive-pick-ok').click()
        expect(a.details.get_by_role('button', name='My own.pdf', exact=True)).to_be_visible(); expect(a.details.get_by_role('button', name='My own.pdf', exact=True)).to_have_attribute('title', '내 파일 / My own.pdf')
        until(lambda: boss.get(f"/api/dbcat/store/{own['id']}/uses").json()['total'], lambda n: n == 1)
        until(state, lambda s: any(f.get('node') == own['id'] for i in s[0].values() for f in i.get('files', [])))
        a.details.get_by_role('button', name='My own.pdf 빼기').click(); expect(a.details.locator('[data-attachment]')).to_have_count(0)
        until(lambda: boss.get(f"/api/dbcat/store/{own['id']}/uses").json()['total'], lambda n: n == 0); assert not boss.get(f"/api/dbcat/store/{own['id']}").json()['in_trash']
        # (another page putting in order where the files are used, right between this one's two questions: it's in the trash all the same)
        between = []
        def meanwhile(route):
            if route.request.method == 'DELETE' and not between: between.append(boss.post('/api/bibcat/files/settle').status_code)
            route.continue_()
        a.page.context.route(re.compile(r'.*/uses\?.*trash=1'), meanwhile)
        a.page.get_by_role('button', name='dbcat에서도 휴지통으로').click(); until(lambda: boss.get(f"/api/dbcat/store/{own['id']}").json()['in_trash'], bool); assert between == [200], between
        a.page.context.unroute(re.compile(r'.*/uses\?.*trash=1'))
        # deleted for good: taken off by itself
        third = in_drive(mine + b' 3', 'Third.pdf'); a.details.locator('[data-from-drive]').click()
        pick.get_by_role('option').filter(has_text='Third').dblclick(); expect(pick).to_have_count(0); expect(a.details.get_by_role('button', name='Third.pdf', exact=True)).to_be_visible()
        until(lambda: boss.get(f"/api/dbcat/store/{third['id']}/uses").json()['total'], lambda n: n == 1); until(state, lambda s: any(f.get('node') == third['id'] for i in s[0].values() for f in i.get('files', [])))
        # in bibcat's own window on them: renamed there, the reference has the new name; put in the trash (asked first: it's used), it says so; brought back
        a.details.locator('[data-from-drive]').click(); pick.get_by_role('option').filter(has_text='Third').click(); a.page.keyboard.press('F2'); expect(pick.locator('[data-drive-naming]')).to_be_focused()
        a.page.keyboard.type('Third, renamed here'); a.page.keyboard.press('Enter'); expect(pick.locator('[data-drive-naming]')).to_have_count(0); until(lambda: boss.get(f"/api/dbcat/store/{third['id']}").json()['name'], lambda n: n == 'Third, renamed here.pdf')
        expect(a.details.locator('[data-attachment]')).to_contain_text('Third, renamed here.pdf', timeout=15_000); a.page.wait_for_timeout(700); a.page.keyboard.press('Delete'); expect(a.page.locator('#drive-used-ok')).to_be_visible(); a.shot('hub-window-trash'); print('asked:', a.page.get_by_role('dialog').last.inner_text().replace('\n', ' | '))
        a.page.locator('#drive-used-ok').click(); until(lambda: boss.get(f"/api/dbcat/store/{third['id']}").json()['in_trash'], bool); expect(a.page.locator('#drive-used-ok')).to_have_count(0); a.page.keyboard.press('Escape'); expect(pick).to_have_count(0)
        row = a.details.locator('[data-attachment]'); expect(row).to_have_attribute('data-trashed', 'true', timeout=15_000); expect(a.items.filter(has_text='BERT')).to_have_count(1)
        row.locator('[data-restore]').click(); expect(row.locator('[data-said]')).to_have_count(0, timeout=15_000); assert not boss.get(f"/api/dbcat/store/{third['id']}").json()['in_trash']
        boss.delete(f"/api/dbcat/store/{third['id']}").raise_for_status(); boss.delete(f"/api/dbcat/store/{third['id']}/forever").raise_for_status(); expect(a.details.locator('[data-attachment]')).to_have_count(0, timeout=15_000)
        # the references picked, written to a file there: in each format the plain export has, the same to the byte
        # (the window opens where bibcat last saved: here, where the PDFs are)
        def there(*path):
            nodes = boss.get('/api/dbcat/store').json()['nodes']
            for name in path: nodes = boss.get('/api/dbcat/store', params={'folder': next(n['id'] for n in nodes if n['name'] == name), 'limit': 2000}).json()['nodes']
            return {n['name']: n['id'] for n in nodes}
        out = a.page.locator('[data-export]'); count = a.items.count(); assert count > 1
        def export(to, kind):
            a.page.keyboard.press('Control+a'); a.items.first.click(button='right'); a.page.get_by_role('menuitem', name=re.compile('^내보내기')).click(); a.page.get_by_role('menuitem', name=re.compile(f'^{to}')).click()
            expect(out.get_by_role('radio')).to_have_text(['bibcat', 'BibTeX', 'RIS', 'EndNote', 'CSL-JSON']); out.get_by_role('radio', name=kind, exact=True).click()
        a.items.first.click()
        # Export ▸, by keys: → opens it beside its row, ← back to the menu, Esc closes it all (bibcat task 50)
        a.items.first.click(button='right'); row = a.page.get_by_role('menuitem', name=re.compile('^내보내기')); row.focus(); a.page.keyboard.press('ArrowRight')
        expect(a.page.get_by_role('menuitem', name=re.compile('^dbcat으로'))).to_be_visible(); a.page.keyboard.press('ArrowLeft'); expect(a.page.get_by_role('menuitem', name=re.compile('^dbcat으로'))).to_have_count(0)
        expect(row).to_be_visible(); a.page.keyboard.press('Escape'); expect(a.page.get_by_role('menu')).to_have_count(0)
        for kind, ending in (('bibcat', '.bibcat.json'), ('BibTeX', '.bib'), ('RIS', '.ris'), ('EndNote', '.enw'), ('CSL-JSON', '.json')):
            export('파일로…', kind)
            with a.page.expect_download() as d: out.locator('[data-save]').click()
            plain, name = pathlib.Path(d.value.path()).read_bytes(), d.value.suggested_filename; assert name.endswith(ending) and plain, name
            expect(out).to_have_count(0); export('dbcat으로…', kind); out.locator('[data-save]').click(); here(a, name)  # (nothing asked of a name that's there: each has its own)
            node = until(lambda: there('AppData', 'bibcat', 'PDFs'), lambda n: name in n)[name]
            got = boss.get(f'/api/dbcat/store/{node}/content').content; assert got == plain, (kind, got[:200], plain[:200])
            if kind == 'bibcat':  # (read back: all of them in it)
                a.picker.set_input_files([{'name': name, 'mimeType': 'application/json', 'buffer': got}]); back = a.page.locator('[data-import]'); expect(back).to_be_visible(); expect(back).to_contain_text('BERT')
                assert len(json.loads(got)['items']) == count; a.page.keyboard.press('Escape'); expect(back).to_have_count(0)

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
        until(lambda: has(b'%PDF-1.4\n% attached before connecting\n%%EOF'), bool)  # (before.pdf: there now)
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
        assert said == {'ok': True, 'added': 1, 'there': 1}, said
        expect(b.page.get_by_text('pdfcat에서 1개 추가함')).to_be_visible(); expect(b.items.filter(has_text='Sent From pdfcat')).to_have_count(1)
        expect(a.items.filter(has_text='Sent From pdfcat')).to_have_count(1, timeout=15_000)
        # and to show a paper's related works (`related`): its window opens; nothing's added
        RELATED = ASK.replace("type: 'add', id, body: { works }", "type: 'related', id, body: { work: works }")
        from openalex import OpenAlex; OpenAlex(b.page.context)  # (its lookups: the test's own answers)
        n = b.items.count(); said = hub_frame.evaluate(RELATED, {'type': 'article-journal', 'title': 'A Paper Shown, Not Added', 'author': [{'family': 'Kim'}]}); assert said == {'ok': True}, said
        expect(b.page.locator('[data-related] [data-slot=dialog-title]').first).to_contain_text('A Paper Shown, Not Added'); assert b.items.count() == n
        assert hub_frame.evaluate(RELATED, {'type': 'article-journal'}) == {'ok': False}; b.page.keyboard.press('Escape'); expect(b.page.locator('[data-related]')).to_have_count(0)
        # the reference check, connected: what Crossref, DataCite and Semantic Scholar don't have is looked for at OpenReview, through the server
        for site in (r'https://api\.crossref\.org/.*', r'https://api\.datacite\.org/.*', r'https://api\.semanticscholar\.org/.*'):
            b.page.context.route(re.compile(site), lambda r: r.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps({'message': {'items': []}, 'data': []})))
        one = b.items.filter(has_text='Sent From pdfcat'); expect(one).to_have_count(1)  # (pdfcat's, above: one no one else has)
        one.click(); one.click(button='right'); b.page.get_by_role('menuitem', name=re.compile('검증')).first.click(); check = b.page.locator('[data-verdict-of]')
        expect(check).to_have_attribute('data-verdict-of', 'differs', timeout=30_000); expect(check.locator('[data-field=venue][data-differs]')).to_have_text(re.compile('ICLR 2024$')); expect(b.page.get_by_text('OpenReview에는 내 서버를 거쳐 제목만 보냅니다.')).to_be_visible(); b.page.keyboard.press('Escape')
        # (one withdrawn there: said, with the venue it was sent to; and written so as it's corrected, its address too)
        one = b.items.filter(has_text='A Paper At An Address'); one.click(); one.click(button='right'); b.page.get_by_role('menuitem', name=re.compile('검증')).first.click()
        expect(check.locator('[data-remark]').first).to_contain_text('ICLR 2024에서 철회된', timeout=30_000); expect(check.locator('[data-field=venue][data-differs]')).to_contain_text('ICLR 2024 (Withdrawn)')
        was = state()[0]; one_id = next(k for k, i in was.items() if i['csl']['title'] == 'A Paper At An Address')
        check.get_by_role('button', name='찾은 정보로 고치기').click(); until(state, lambda s: s[0][one_id]['csl'].get('container-title') == 'ICLR 2024 (Withdrawn)' and s[0][one_id]['csl']['URL'] == 'https://openreview.net/forum?id=made2')
        b.page.keyboard.press('Escape'); b.page.keyboard.press('Escape'); b.page.locator('body').press('Control+z'); until(state, lambda s: s[0][one_id]['csl']['URL'] == was[one_id]['csl']['URL'])  # (one step to undo)
        # Find PDF, connected: one with an arXiv number gets the PDF CVPR has of it, through the server; arXiv isn't asked
        # (the year said is its preprint's: the next year's list has it)
        PURR, ok = {'DOI': '10.5555/cvpr.9', 'title': ['Deep Purring for Cat Recognition'], 'author': [{'family': 'Marrow', 'given': 'Ilse'}], 'issued': {'date-parts': [[2015]]}, 'container-title': ['Computer Vision and Pattern Recognition'], 'type': 'proceedings-article'}, {'access-control-allow-origin': '*', 'content-type': 'application/json'}
        b.page.context.route(re.compile(r'https://api\.crossref\.org/works\?.*Purring.*'), lambda r: r.fulfill(status=200, headers=ok, body=json.dumps({'message': {'items': [PURR]}})))
        b.page.context.route(re.compile(r'https://api\.datacite\.org/dois/.*'), lambda r: r.fulfill(status=200, headers=ok, body=json.dumps({'data': {'id': 'x', 'attributes': {'doi': '10.48550/arxiv.1512.00001', 'titles': [{'title': PURR['title'][0]}], 'creators': [{'name': 'Marrow, Ilse', 'familyName': 'Marrow', 'givenName': 'Ilse'}], 'publicationYear': 2015, 'publisher': 'arXiv', 'types': {'resourceTypeGeneral': 'Preprint'}}}})))
        assert hub_frame.evaluate(ASK, [{'type': 'article', 'title': PURR['title'][0], 'author': [{'family': 'Marrow', 'given': 'Ilse'}], 'issued': {'date-parts': [[2015]]}, 'DOI': '10.48550/arxiv.1512.00001'}])['added'] == 1
        # (the same file in boss's files already, in no folder of bibcat's: linked, said, and none made; it stays there as it's undone, and as
        # it's taken off, its trash not offered; once it's in the trash, a new one's made)
        cvpr = b'%PDF-1.5 as CVPR had it'; copy = in_drive(cvpr, 'My copy.pdf'); at = lambda n: boss.get(f'/api/dbcat/store/{n}').json()
        purr = lambda s: [f for i in s[0].values() if i['csl']['title'] == PURR['title'][0] for f in i.get('files', [])]
        offered_trash, held = b.page.get_by_role('button', name='dbcat에서도 휴지통으로'), b.page.locator('[data-attachment]')
        def find():
            b.page.locator('[data-find-pdf]').click(); expect(b.page.get_by_text('게재본 PDF를 첨부했습니다(CVPR 2016)').first).to_be_visible(timeout=30_000); expect(held).to_have_count(1)
            return until(state, lambda s: [f['hash'] for f in purr(s)] == [hashlib.sha256(cvpr).hexdigest()] and purr(s)[0].get('node')) and purr(state())[0]
        b.items.filter(has_text='Deep Purring').click(); expect(offered_trash).to_have_count(0, timeout=15_000)
        for off in (lambda: b.page.locator('[data-sonner-toast]', has_text='CVPR 2016').get_by_role('button', name='실행 취소').click(), lambda: b.details.get_by_role('button', name='My copy.pdf 빼기').click()):
            got = find(); assert got['node'] == copy['id'] and got['linked'] is True and got['name'] == 'My copy.pdf', got
            expect(b.page.get_by_text('이미 있는 파일에 연결했습니다.').first).to_be_visible(); b.shot('hub-linked')
            until(lambda: boss.get(f"/api/dbcat/store/{copy['id']}/uses").json()['total'], lambda n: n == 1)
            off(); expect(held).to_have_count(0); until(lambda: boss.get(f"/api/dbcat/store/{copy['id']}/uses").json()['total'], lambda n: n == 0)
            expect(offered_trash).to_have_count(0); assert not at(copy['id'])['in_trash']
        boss.delete(f"/api/dbcat/store/{copy['id']}").raise_for_status(); got = find()
        assert got['node'] != copy['id'] and not got.get('linked') and [x['name'] for x in at(got['node'])['path']][-3:] == ['AppData', 'bibcat', 'PDFs'] and at(copy['id'])['in_trash'], got
        n = b.items.count(); b.items.filter(has_text='Deep Purring').click(); b.page.keyboard.press('Delete')  # (in the trash again: what follows counts on those before)
        yes = b.page.get_by_role('alertdialog').get_by_role('button').last
        if yes.is_visible(): yes.click()
        expect(b.items).to_have_count(n - 1); expect(a.items).to_have_count(n - 1, timeout=15_000)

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
            if route.request.method in ('PUT', 'POST') and blocked[0]: return route.abort()
            route.continue_()
        # (2.1: to the storage; the old way too, should it fall back)
        b.page.context.route(re.compile(r'.*/api/bibcat/(files/[0-9a-f]{64}|store/uploads.*)$'), block)
        b.items.filter(has_text='Deep Learning, the book').first.click()
        b.details.locator('input[type=file]').set_input_files([{'name': 'retried.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4\n% sent again\n%%EOF'}]); here(b)
        b.account.click(); expect(b.page.locator('#account-unsent')).to_contain_text('1개', timeout=15_000)
        blocked[0] = False; b.page.locator('#account-unsent').get_by_role('button', name='지금 보내기').dispatch_event('click')
        until(lambda: has(b'%PDF-1.4\n% sent again\n%%EOF'), bool)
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
        d.items.filter(has_text='Deep Learning, the book').click(); d.details.get_by_role('button', name='Deep Learning, the book.pdf', exact=True).click()
        until(lambda: idb_files(d), lambda n: n >= 1)
        # (boss trashes it in dbcat: cat's told so, and can't bring it back, nor see where it was; it's boss's)
        theirs_node = has(b'%PDF-1.4\n% sent again\n%%EOF')['node']; expect(d.details.locator('[data-attachment] button[title*=" / "]')).to_have_count(0)
        # (done in bibcat's own window on boss's files, by its menu; the same as dbcat does it: cat sees the new name, then that it's gone)
        at = boss.get(f'/api/dbcat/store/{theirs_node}').json()['name']; b.items.filter(has_text='Deep Learning, the book').first.click(); b.details.locator('[data-from-drive]').click(); window = b.page.locator('#drive-pick')
        for folder in ('AppData', 'bibcat', 'PDFs'): window.get_by_role('option').filter(has_text=folder).dblclick()
        def by_menu(name, do): window.get_by_role('option').filter(has_text=name).click(button='right'); b.page.get_by_role('menuitem', name=re.compile(do)).click()
        by_menu(at, '이름 바꾸기'); expect(window.locator('[data-drive-naming]')).to_be_focused(); b.page.keyboard.type('Shared, renamed'); b.page.keyboard.press('Enter')
        expect(d.details.locator('[data-attachment]')).to_contain_text('Shared, renamed.pdf', timeout=15_000); expect(window.locator('[data-drive-naming]')).to_have_count(0); b.page.wait_for_timeout(700)
        by_menu('Shared, renamed', '휴지통으로 이동'); expect(b.page.locator('#drive-used-ok')).to_be_visible(); b.page.click('#drive-used-ok'); until(lambda: boss.get(f'/api/dbcat/store/{theirs_node}').json()['in_trash'], bool)
        b.page.locator('[data-sonner-toast]').get_by_role('button', name='실행 취소').click(); until(lambda: boss.get(f'/api/dbcat/store/{theirs_node}').json()['in_trash'], lambda x: not x); expect(window.get_by_role('option').filter(has_text='Shared, renamed')).to_be_visible()  # (undone, while that's still said)
        by_menu('Shared, renamed', '휴지통으로 이동'); b.page.click('#drive-used-ok'); until(lambda: boss.get(f'/api/dbcat/store/{theirs_node}').json()['in_trash'], bool)
        d.page.mouse.move(5, 5); d.details.locator('[data-attachment]').hover()  # (asked as it's about to be opened)
        expect(d.details.locator('[data-said]')).to_have_text('주인이 휴지통에 넣음', timeout=15_000); expect(d.details.locator('[data-restore]')).to_have_count(0)
        boss.post(f'/api/dbcat/store/{theirs_node}/restore').raise_for_status(); b.page.keyboard.press('Escape'); expect(window).to_have_count(0)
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
        # (with one attached that the server hasn't yet: it leaves with the rest, kept for boss alone, and is sent once boss is back here)
        late, off = b'%PDF-1.4\n% not sent yet\n%%EOF', [True]
        a.page.context.route(re.compile(r'.*/api/bibcat/store/uploads.*$'), lambda route: route.abort() if off[0] else route.continue_())
        a.items.filter(has_text='Sent From pdfcat').click(); a.details.locator('input[type=file]').set_input_files([{'name': 'late.pdf', 'mimeType': 'application/pdf', 'buffer': late}]); here(a)
        expect(a.details.get_by_role('button', name='late.pdf', exact=True)).to_be_visible(); until(state, lambda s: any(f['name'] == 'late.pdf' for i in s[0].values() for f in i.get('files', [])))
        # (what papers were looked into, kept in this browser: gone with the rest)
        FOUND = "(put) => new Promise((ok) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const s = r.result.transaction('meta', 'readwrite').objectStore('meta'), q = put ? s.put({ at: Date.now() }, 'related W1') : s.get('related W1'); q.onsuccess = () => { ok(!!q.result); r.result.close() } } })"
        assert a.page.evaluate(FOUND, True) and a.page.evaluate(FOUND, False)
        a.account.click(); a.page.wait_for_selector('#account-disconnect', state='visible'); a.page.click('#account-disconnect')
        expect(a.page.locator('#confirm')).to_contain_text('연결을 끊을까요'); a.page.click('#confirm-ok')
        expect(a.page.locator('#account-connect')).to_be_visible(timeout=15_000); expect(a.page.locator('#confirm')).to_have_count(0); a.page.keyboard.press('Escape'); expect(a.account).to_have_text('계정')
        until(lambda: a.page.evaluate(FOUND, False), lambda there: not there)
        expect(a.items).to_have_count(0, timeout=15_000); expect(a.page.get_by_role('heading', name='라이브러리가 비어 있습니다')).to_be_visible()
        a.page.reload(); expect(a.page.get_by_role('heading', name='라이브러리가 비어 있습니다')).to_be_visible(); expect(a.items).to_have_count(0)
        assert idb_files(a) == 0 and not has(late); off[0] = False
        connect(a, 'boss'); until(lambda: has(late), bool, 30)
        # (and switched straight to another account: none of boss's here meanwhile; back as boss, it's sent)
        later = late + b' 2'; off[0] = True
        a.items.filter(has_text='Sent From pdfcat').click(); a.details.locator('input[type=file]').set_input_files([{'name': 'later.pdf', 'mimeType': 'application/pdf', 'buffer': later}]); here(a)
        until(state, lambda s: any(f['name'] == 'later.pdf' for i in s[0].values() for f in i.get('files', [])))
        def switch(name):
            a.account.click(); a.page.wait_for_selector('#account-switch', state='visible'); a.page.click('#account-switch'); a.page.wait_for_url(lambda u: u.startswith(SRV), timeout=15_000)
            allow(a.page, name); a.page.wait_for_url(lambda u: u.startswith(home), timeout=15_000); expect(a.account).to_have_attribute('aria-label', name, timeout=15_000)
        switch('cat'); expect(a.items).to_have_count(1, timeout=15_000); assert idb_files(a) == 0 and not has(later); off[0] = False; a.page.wait_for_timeout(1500); assert not has(later)
        switch('boss'); until(lambda: has(later), bool, 30)
        them = httpx.Client(base_url=SRV); them.post('/api/core/login', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
        assert not {hashlib.sha256(x).hexdigest() for x in (late, later)} & {f['hash'] for f in them.get('/api/bibcat/files').json()['files']}  # (to boss only)
        a.account.click(); a.page.wait_for_selector('#account-disconnect', state='visible'); a.page.click('#account-disconnect'); a.page.click('#confirm-ok')
        expect(a.page.locator('#account-connect')).to_be_visible(timeout=15_000); expect(a.items).to_have_count(0, timeout=15_000)
        assert a.page.evaluate("new Promise((done) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const g = r.result.transaction('files').objectStore('files').count(); g.onsuccess = () => done(g.result) } })") == 0
        b.page.locator('[data-section=all]').click(); expect(b.items).to_have_count(8); assert len(state()[0]) == 7  # (two in the shared collection: its share's, not the account's own; one in the trash)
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
