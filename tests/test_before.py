"""bibcat's page connected to a server not updated yet: the last release's (corecat-server 1.5.2 and bibcat-server 2.0.5, as hubcat 1.4.2 has
them), without the storage. The site changes for everyone before their servers do.
- a PDF attached in 2.0 is read; one attached goes there the 2.0 way, nothing asked, and another browser reads it; what's dbcat's isn't offered
- one the server won't take: not "synced" till it's there. bibcat turned off there for now: nothing taken for a server without the storage
- the server updated with the page open, one more PDF attached while it's away: each PDF in the storage once, and its reference has it
- disconnected before: PDFs that server has aren't kept aside here as not sent
OLD_PAGE=<a web folder>: PDFs a page before this fix kept in the browser only are sent (2.1.0-dev.14 was one).
The old server, in an environment of its own (the test is skipped without it):
  uv venv old && uv pip install --python old/bin/python <corecat v1.5.2's and bibcat v2.0.5's wheels, from their GitHub releases>
OLD_HUB=<corecat-client 1.5.2's package folder>: its hub too, as it is until hubcat is released.
Build first (npm run build), then: OLD_SERVER=old/bin/python uv run python tests/test_before.py"""
import functools, hashlib, http.server, json, os, pathlib, re, socket, subprocess, sys, tempfile, threading, time
import httpx
from playwright.sync_api import expect, sync_playwright
from app import App, Quiet, ROOT

OLD = os.environ.get('OLD_SERVER', '')
if not OLD: print('skipped: no OLD_SERVER (the last release\'s server)'); print('all passed'); sys.exit(0)

def free():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]
SERVER, HUB_PORT = free(), free()
SRV, HUB, PASSWORD = f'http://127.0.0.1:{SERVER}', f'http://hub.csw.localhost:{HUB_PORT}', 'correct horse'
hub_out = pathlib.Path(tempfile.mkdtemp(prefix='bibcat-hub-'))
subprocess.run(['node', f"{os.environ.get('OLD_HUB') or 'node_modules/@corecat/client'}/test-hub/build.mjs", '--app', 'bibcat', '--out', str(hub_out)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
               env={**os.environ, 'PATH': f"{ROOT / '.venv/bin'}:{os.environ['PATH']}"})
(hub_out / '_corecat').mkdir(exist_ok=True); (hub_out / '_corecat/site.json').write_text('{}')
NEW, OLD_PAGE = str(ROOT / 'apps/web/dist'), os.environ.get('OLD_PAGE')
served = [OLD_PAGE or NEW]
class Site(Quiet):
    def __init__(self, *a, **k): super().__init__(*a, directory=served[0], **k)
    def end_headers(self): self.send_header('Cache-Control', 'no-store'); super().end_headers()
servers = [http.server.ThreadingHTTPServer(('127.0.0.1', HUB_PORT), functools.partial(Quiet, directory=str(hub_out))), http.server.ThreadingHTTPServer(('localhost', 0), Site)]
for s in servers: threading.Thread(target=s.serve_forever, daemon=True).start()
home = f'http://localhost:{servers[1].server_port}/'
data = tempfile.mkdtemp(prefix='bibcat-srv-')
def start(python, extra=''):
    code = f"""
from corecat import App, config as C
from corecat.server import create_app
import corecat.core as K, bibcat_server.plugin as bibcat, uvicorn
K.API_PER_MINUTE = 100_000
uvicorn.run(create_app(C.load({data!r}, port={SERVER}, hub_origins={HUB!r}), apps=[bibcat.app{extra}]), host='127.0.0.1', port={SERVER}, log_level='warning')
"""
    p = subprocess.Popen([python, '-c', code], cwd=data, env={**os.environ, 'CORECAT_NO_UPDATES': '1', 'CORECAT_NO_MDNS': '1', 'CORECAT_NO_TAILSCALE': '1', 'CORECAT_NO_DIALOG': '1'})
    for _ in range(150):
        try:
            if httpx.get(f'{SRV}/api/core/hello').status_code == 200: return p
        except httpx.HTTPError: pass
        time.sleep(.2)
    raise AssertionError('the server never came')

pdf = lambda what: f'%PDF-1.4\n% {what}\n%%EOF'.encode()
# (one that says nothing of what it is, dropped on the page: a reference of its own)
paper = lambda what: b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n% ' + what.encode() + b'\n%%EOF'
sha = lambda b: hashlib.sha256(b).hexdigest()
as_file = lambda name, b: [{'name': name, 'mimeType': 'application/pdf', 'buffer': b}]
server = start(str(pathlib.Path(OLD).absolute()))
try:
    boss = httpx.Client(base_url=SRV); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
    boss.post('/api/core/login', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
    assert boss.get('/api/bibcat/store/spaces').status_code == 404  # (it has no storage)
    first = pdf('attached in 2.0'); boss.put(f'/api/bibcat/files/{sha(first)}', content=first).raise_for_status()
    item = {'id': 'i1', 'csl': {'type': 'book', 'title': 'Old one'}, 'tags': [], 'collections': [], 'files': [{'hash': sha(first), 'name': 'old.pdf', 'size': len(first)}], 'note': '', 'added': 1, 'modified': 1}
    boss.post('/api/bibcat/sync/ops', json={'device': 'x', 'ops': [{'id': 'o1', 'body': {'kind': 'item', 'id': 'i1', 'value': item}}]}).raise_for_status()
    there = lambda b: any(f['hash'] == sha(b) for f in boss.get('/api/bibcat/files').json()['files'])
    def library():
        s = boss.get('/api/bibcat/sync/state').json(); items = {i['id']: i for i in ((s.get('snapshot') or {}).get('body') or {}).get('items', [])}
        for o in s['ops']:
            b = o['body']
            if b['kind'] == 'item': items[b['id']] = b['value']
        return [i for i in items.values() if i]

    with sync_playwright() as p:
        browser, waiter, sent = p.chromium.launch(headless=True), [], []
        def until(what, test=bool, seconds=20):
            for _ in range(seconds * 5):
                got = what()
                if test(got): return got
                waiter[0].wait_for_timeout(200)
            raise AssertionError(f'never: {got!r}'[:500])
        def browse():
            ctx = browser.new_context(locale='ko-KR', viewport={'width': 1400, 'height': 860})
            ctx.route(re.compile(r'^https?://(?!localhost|127\.0\.0\.1|hub\.csw\.localhost).*'), lambda r: r.abort())
            ctx.add_init_script(f"if (location.href.startsWith({json.dumps(home)})) localStorage.setItem('bibcat:hub', {json.dumps(HUB)})")
            ctx.on('request', lambda r: sent.append((r.method, r.url.removeprefix(SRV))) if r.method in ('PUT', 'POST') and '/api/bibcat/' in r.url else None)
            a = App(ctx, home); page = a.page; waiter[:] = [page]
            page.click('#btn-account'); page.click('#account-connect'); page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load')
            page.fill('#server', SRV); page.click('button'); page.wait_for_url(lambda u: u.startswith(SRV), timeout=15_000)
            for _ in range(100):
                if page.url.startswith(home): break
                try:
                    if page.locator('#username').is_visible(): page.fill('#username', 'boss', timeout=1000); page.fill('#password', PASSWORD, timeout=1000); page.keyboard.press('Enter'); page.wait_for_timeout(800)
                    elif page.locator('#go').is_visible(): page.click('#go', timeout=2000)
                except Exception: pass  # (gone on meanwhile)
                page.wait_for_timeout(200)
            return a
        synced = lambda a, n=20: expect(a.page.locator('#btn-account')).to_have_attribute('data-sync', 'synced', timeout=n * 1000)
        def open_one(a, title): a.items.filter(has_text=title).click(); expect(a.details.locator('[data-field=title]')).to_have_value(title)
        def attach(a, name, b): a.details.locator('input[type=file]').set_input_files(as_file(f'{name}.pdf', b)); expect(a.details.get_by_role('button', name=f'{name}.pdf', exact=True)).to_be_visible(); assert not a.page.locator('#drive-pick').count()
        def keys(a, store): return a.page.evaluate("(s) => new Promise((d) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const q = r.result.transaction(s).objectStore(s).getAllKeys(); q.onsuccess = () => { r.result.close(); d(q.result.map(String)) } } })", store)

        a = browse(); page = a.page; expect(a.items).to_have_count(1, timeout=15_000)
        left = paper('left here by an earlier page')
        if OLD_PAGE:
            a.picker.set_input_files(as_file('Left here.pdf', left)); expect(a.items).to_have_count(2); page.wait_for_timeout(2500); assert not there(left), 'OLD_PAGE does send it'
            served[0] = NEW; page.reload()
            until(lambda: there(left))
        synced(a)
        # 2.0's is read; one attached: not asked where, there at once; nor is anything of dbcat's offered
        open_one(a, 'Old one'); a.details.get_by_role('button', name='old.pdf', exact=True).click(); until(lambda: sha(first) in keys(a, 'files'))
        expect(a.details.locator('[data-from-drive]')).to_have_count(0)
        a.items.filter(has_text='Old one').click(button='right'); expect(page.get_by_role('menuitem', name=re.compile('^내보내기'))).to_be_visible(); expect(page.get_by_role('menuitem', name=re.compile('dbcat'))).to_have_count(0); page.keyboard.press('Escape'); expect(page.get_by_role('menu')).to_have_count(0)
        second = pdf('attached by this page'); attach(a, 'second', second); until(lambda: there(second)); synced(a)
        dropped = paper('dropped'); n = a.items.count(); a.picker.set_input_files(as_file('Dropped.pdf', dropped)); expect(a.items).to_have_count(n + 1); until(lambda: there(dropped))
        # another browser has it all
        b = browse(); expect(b.items).to_have_count(n + 1, timeout=15_000); open_one(b, 'Old one'); b.details.get_by_role('button', name='second.pdf', exact=True).click(); until(lambda: sha(second) in keys(b, 'files'))
        # disconnected there, all sent: nothing's left here, nor kept aside as not sent
        synced(b); b.page.click('#btn-account'); b.page.locator('#account').get_by_role('button', name='연결 끊기').or_(b.page.locator('#account').get_by_role('link', name='연결 끊기')).click()
        for _ in range(60):
            for x in (b.page.locator('#disconnect'), b.page.get_by_role('button', name='연결 끊기'), b.page.get_by_role('button', name='끊기', exact=True)):
                try:
                    if x.count() and x.last.is_visible(): x.last.click(timeout=800)
                except Exception: pass
            b.page.wait_for_timeout(300)
            if b.page.url.startswith(home) and not b.items.count(): break
        expect(b.items).to_have_count(0); until(lambda: keys(b, 'files'), lambda k: not k); assert not any('unsent' in k for k in keys(b, 'meta')), keys(b, 'meta')
        b.page.context.close(); waiter[:] = [page]
        # not taken by the server: said, never "synced"; sent as it's asked again
        ctx, refuse = page.context, lambda r: r.fulfill(status=503, body='{}', headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}) if r.request.method == 'PUT' else r.continue_()
        synced(a); put = re.compile(re.escape(SRV) + '/api/bibcat/files/'); ctx.route(put, refuse)
        open_one(a, 'Old one'); third = pdf('refused at first'); attach(a, 'third', third)
        page.click('#btn-account'); expect(page.locator('#account-unsent')).to_contain_text('1', timeout=10_000); expect(page.locator('#account-sync')).to_have_attribute('data-sync', 'sending'); assert not there(third)
        ctx.unroute(put, refuse); page.locator('#account-unsent button').click(); until(lambda: there(third)); expect(page.locator('#account-sync')).to_have_attribute('data-sync', 'synced', timeout=10_000); expect(page.locator('#account-unsent')).to_have_count(0); page.keyboard.press('Escape')
        # updated with the page open, one attached while it's away
        server.terminate(); server.wait(); expect(page.locator('#account')).to_have_count(0)
        fourth = pdf('attached while it was away'); attach(a, 'fourth', fourth); page.wait_for_timeout(1500); sent.clear()
        server = start(str(ROOT / '.venv/bin/python'), ", App(name='dbcat', version='1.0.0', drive=True)")
        all_of = [first, second, third, fourth, dropped] + ([left] if OLD_PAGE else [])
        def nodes(): return {f['hash']: f.get('node') for i in library() for f in i['files']}
        got = until(nodes, lambda g: set(g) == {sha(x) for x in all_of} and all(g.values()), 90); synced(a)
        # (each in the person's files once, and only the one that wasn't there sent)
        def files_in(node):
            for x in boss.get('/api/dbcat/store', params={'folder': node, 'limit': 2000}).json()['nodes']:
                if x['kind'] == 'folder': yield from files_in(x['id'])
                else: yield x
        root = next(s for s in boss.get('/api/dbcat/store/spaces').json()['spaces'] if s['space'] == 'files')['root']['id']
        have = sorted(x['sha256'] for x in files_in(root)); assert have == sorted(sha(x) for x in all_of), have
        up = [u for m, u in sent if m == 'POST' and u.endswith('/uploads')]; assert len(up) == 1 and not [u for m, u in sent if m == 'PUT' and u.startswith('/api/bibcat/files/')], sent
        for x in all_of: assert boss.get(f'/api/bibcat/files/{sha(x)}').content == x
        # (and it's a server with the storage from now on)
        expect(a.details.locator('[data-from-drive]')).to_be_visible(); a.details.locator('input[type=file]').set_input_files(as_file('fifth.pdf', pdf('fifth'))); expect(page.locator('#drive-pick')).to_be_visible(); page.keyboard.press('Escape'); expect(page.locator('#drive-pick')).to_have_count(0)
        # bibcat turned off there for now (503): still that, and one attached is kept till it's back
        off = re.compile(re.escape(SRV) + '/api/bibcat/(store|files)'); no = lambda r: r.fulfill(status=503, body='{}', headers={'access-control-allow-origin': '*', 'content-type': 'application/json'})
        ctx.route(off, no); page.reload(); expect(a.items).to_have_count(n + 1); open_one(a, 'Old one'); expect(a.details.locator('[data-from-drive]')).to_have_count(0); sent.clear()
        sixth = pdf('attached while bibcat was off'); attach(a, 'sixth', sixth); page.wait_for_timeout(1500)
        expect(page.locator('#btn-account')).not_to_have_attribute('data-sync', 'synced'); assert not [u for m, u in sent if m == 'PUT'], sent
        ctx.unroute(off, no); until(lambda: nodes().get(sha(sixth)), seconds=45); synced(a)
        assert not (trouble := [x for x in a.problems if 'Failed to load resource' not in x and 'WebSocket' not in x and 'ERR_' not in x]), trouble
    print('all passed')
finally:
    server.terminate(); server.wait()
