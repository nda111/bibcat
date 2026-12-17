"""An account's room on the server used up (corecat's quota), a PDF added: refused, kept in this browser, never said to be saved, and sent once
there's room (a corecat server and hub as in test_switch.py).
Build first (npm run build), then: uv run python tests/test_full.py
FULL_PAGE=<a 2.0 build's web folder>: the same with that page, which sends PDFs the 2.0 way"""
import functools, http.server, json, os, pathlib, re, socket, subprocess, sqlite3, tempfile, threading, time, hashlib
import httpx
from playwright.sync_api import expect, sync_playwright
from app import App, Quiet, ROOT

def free():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

SERVER, HUB_PORT = free(), free()
SRV, HUB, PASSWORD = f'http://127.0.0.1:{SERVER}', f'http://hub.csw.localhost:{HUB_PORT}', 'correct horse'
hub_out = pathlib.Path(tempfile.mkdtemp(prefix='bibcat-hub-'))
subprocess.run(['node', 'node_modules/@corecat/client/test-hub/build.mjs', '--app', 'bibcat', '--out', str(hub_out)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
               env={**os.environ, 'PATH': f"{ROOT / '.venv/bin'}:{os.environ['PATH']}"})
(hub_out / '_corecat').mkdir(); (hub_out / '_corecat/site.json').write_text('{}')
class Site(Quiet):
    def __init__(self, *a, **k): super().__init__(*a, directory=os.environ.get('FULL_PAGE') or str(ROOT / 'apps/web/dist'), **k)
    def end_headers(self): self.send_header('Cache-Control', 'no-store'); super().end_headers()
servers = [http.server.ThreadingHTTPServer(('127.0.0.1', HUB_PORT), functools.partial(Quiet, directory=str(hub_out))),
           http.server.ThreadingHTTPServer(('localhost', 0), Site), http.server.ThreadingHTTPServer(('localhost', 0), Site)]
for s in servers: threading.Thread(target=s.serve_forever, daemon=True).start()
home, other = (f'http://localhost:{s.server_port}/' for s in servers[1:])
data = tempfile.mkdtemp(prefix='bibcat-srv-')
SERVE = f"""
from corecat import config as C
from corecat.server import create_app
import corecat.core as K, bibcat_server.plugin as bibcat, uvicorn
K.API_PER_MINUTE = 100_000
uvicorn.run(create_app(C.load({data!r}, port={SERVER}, hub_origins={HUB!r}), apps=[bibcat.app]), host='127.0.0.1', port={SERVER}, log_level='warning')
"""
server = subprocess.Popen([str(ROOT / '.venv/bin/python'), '-c', SERVE], cwd=str(ROOT), env={**os.environ, 'CORECAT_NO_UPDATES': '1', 'CORECAT_NO_MDNS': '1', 'CORECAT_NO_TAILSCALE': '1', 'CORECAT_NO_DIALOG': '1'})
try:
    for _ in range(150):
        try:
            if httpx.get(f'{SRV}/api/core/hello').status_code == 200: break
        except httpx.HTTPError: pass
        time.sleep(.2)
    boss, cat = httpx.Client(base_url=SRV), httpx.Client(base_url=SRV)
    boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
    boss.post('/api/core/admin/users', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
    for who, name in ((boss, 'boss'), (cat, 'cat')): who.post('/api/core/login', json={'username': name, 'password': PASSWORD}).raise_for_status()
    with sync_playwright() as p:
        ctx = p.chromium.launch(headless=True).new_context(locale='ko-KR', viewport={'width': 1400, 'height': 860}, permissions=['clipboard-read', 'clipboard-write'])
        ctx.add_init_script(f"if (location.origin.startsWith('http://localhost')) localStorage.setItem('bibcat:hub', {json.dumps(HUB)})")
        asked = []
        ctx.route(re.compile(r'^https?://(?!localhost[:/]|127\.0\.0\.1[:/]|hub\.csw\.localhost[:/])'), lambda r: (asked.append(r.request.url), r.abort()))
        tab = App(ctx, home); page = tab.page
        def allow(q, name, back):
            q.wait_for_url(lambda u: u.startswith(SRV), timeout=15_000)
            for _ in range(100):
                if q.url.startswith(back): return
                try:
                    if q.locator('#pick').is_visible():
                        known = q.locator('#pick button', has_text=name); (known if known.count() else q.locator('#pick button', has_text='다른 계정으로')).first.click(timeout=2000)
                    elif q.locator('#username').is_visible(): q.fill('#username', name, timeout=1000); q.fill('#password', PASSWORD, timeout=1000); q.keyboard.press('Enter'); q.wait_for_timeout(800)
                    elif q.locator('#go').is_visible(): q.click('#go', timeout=2000)
                except Exception: pass  # (gone on to the next page meanwhile)
                q.wait_for_timeout(200)
            raise AssertionError(q.url)
        def connected(q, name): expect(q.locator('#btn-account')).to_have_attribute('aria-label', name, timeout=15_000)
        page.locator('#btn-account').click(); page.click('#account-connect'); page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load')
        page.fill('#server', SRV); page.click('button'); allow(page, 'boss', home); connected(page, 'boss')
        def until(what, test=bool, seconds=20):
            for _ in range(seconds * 5):
                if test(got := what()): return got
                page.wait_for_timeout(200)
            raise AssertionError(f'never: {got!r}'[:500])
        there = lambda b: any(f['hash'] == hashlib.sha256(b).hexdigest() for f in boss.get('/api/bibcat/files').json()['files'])
        here = lambda b: page.evaluate("(h) => new Promise((d) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const q = r.result.transaction('files').objectStore('files').getKey(h); q.onsuccess = () => { r.result.close(); d(!!q.result) } } })", hashlib.sha256(b).hexdigest())
        uid = next(u['id'] for u in boss.get('/api/core/admin/users').json()['users'] if u['username'] == 'boss')
        def quota(n):
            con = sqlite3.connect(pathlib.Path(data) / 'corecat.db', timeout=10); con.execute('update users set store_quota = ? where id = ?', (n, uid)); con.commit(); con.close()
        paper = lambda what: b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n% ' + what.encode() * 20_000 + b'\n%%EOF'
        # room for one
        one, two = paper('one'), paper('two'); tab.picker.set_input_files([{'name': 'One.pdf', 'mimeType': 'application/pdf', 'buffer': one}]); expect(tab.items).to_have_count(1, timeout=15_000); until(lambda: there(one))
        quota(len(one) + 100)
        tab.picker.set_input_files([{'name': 'Two.pdf', 'mimeType': 'application/pdf', 'buffer': two}]); page.wait_for_timeout(4000)
        assert here(two) and not there(two)
        if page.locator('#account').count() == 0: page.click('#btn-account')
        expect(page.locator('#account-unsent')).to_contain_text('1', timeout=10_000)
        if not os.environ.get('FULL_PAGE'): expect(page.locator('#account-sync')).to_have_attribute('data-sync', 'sending')
        # still so as it's opened again
        page.reload(); connected(page, 'boss'); page.wait_for_timeout(3000); assert here(two) and not there(two)
        page.click('#btn-account'); expect(page.locator('#account-unsent')).to_contain_text('1', timeout=10_000)
        # room again: there
        quota(-1); page.locator('#account-unsent button').click(); until(lambda: there(two)); expect(page.locator('#account-unsent')).to_have_count(0, timeout=10_000)
        expect(page.locator('#account-sync')).to_have_attribute('data-sync', 'synced', timeout=10_000)
        bad = [m for m in tab.problems if not m.startswith('Failed to load resource')]; assert not bad, bad
    print('all passed')
finally:
    server.terminate(); server.wait()
