"""What another person in a shared collection could write by hand into its data, in the other's browser (a corecat server and hub as in
test_switch.py): ids that aren't ids, titles and links with HTML or scripts in them. Nothing of it is put in the page or the clipboard as HTML,
and the rest of the collection shows and is cited as ever. One's own references are all there, however odd their ids; of a collection someone
else shares, those with an id that isn't one are left out, and said to be, and stay in it for everyone else. An attached page (HTML, SVG) is
downloaded, not opened at bibcat's own address.
Build first (npm run build), then: uv run python tests/test_crafted.py"""
import functools, http.server, json, os, pathlib, re, socket, subprocess, tempfile, threading, time, uuid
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
    def __init__(self, *a, **k): super().__init__(*a, directory=str(ROOT / 'apps/web/dist'), **k)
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
    item = lambda id, title, *cols: {'id': id, 'csl': {'type': 'book', 'title': title}, 'tags': [], 'collections': list(cols), 'files': [], 'note': '', 'added': 1, 'modified': 1}
    coll = lambda id, name, **o: {'id': id, 'name': name, 'parent': None, 'added': 1, **o}
    def put(who, *things):
        who.post('/api/bibcat/sync/ops', json={'device': 'test', 'ops': [{'id': str(uuid.uuid4()), 'body': {'kind': k, 'id': v['id'], 'value': v}} for k, v in things]}).raise_for_status()
    def state(who, stream='sync'):
        s = who.get(f'/api/bibcat/{stream}/state').json(); body = (s.get('snapshot') or {}).get('body') or {}
        out = {x['id']: x for k in ('items', 'collections') for x in body.get(k, [])}
        for o in s['ops']:
            b = o['body']
            if b['value']: out[b['id']] = b['value']
            else: out.pop(b['id'], None)
        return out
    # an old library of boss's own, its ids as other tools might have written them
    OLD = ['12', 'kim 2020', 'https://doi.org/10.1/x?y=1&z=2', '논문-1', 'a"b<i>c</i>', "o'neil"]
    put(boss, *[('item', item(id, f'Old {k}')) for k, id in enumerate(OLD)])
    made = boss.post('/api/bibcat/sync/shares', json={'root': 'joint', 'name': 'Joint', 'body': {'collections': [coll('joint', 'Joint')], 'items': [item('s1', 'Shared one', 'joint')]}})
    made.raise_for_status(); sid = made.json()['id']
    boss.post(f'/api/bibcat/shares/{sid}/invites', json={'username': 'cat', 'role': 'editor', 'name': 'Joint'}).raise_for_status()
    mail = cat.get('/api/bibcat/mail').json()['mail'][0]; cat.post(f"/api/bibcat/mail/{mail['id']}/answer", json={'accept': True}).raise_for_status()
    # what cat, an editor, writes by hand
    IMG, BAD = '<img src=x onerror="window.hit=1">', 'a"><img src=x onerror="window.hit=1"><iframe src="https://example.org/"></iframe>'
    def write(id, value):
        r = cat.post(f'/api/bibcat/sync/shares/{sid}/ops', json={'device': 'test', 'ops': [{'id': str(uuid.uuid4()), 'body': {'kind': 'item', 'id': id, 'value': value}}]}); r.raise_for_status()
    write(BAD, item(BAD, 'Bad id', 'joint'))
    write('other', item(BAD, 'Bad id inside', 'joint'))
    odd = item('s2', f'Odd {IMG} <i onmouseover="window.hit=1">slanted</i> <a href="javascript:window.hit=1">link</a> H<sub>2</sub>O', 'joint')
    odd['csl'].update({'author': [{'family': IMG, 'given': 'A'}], 'publisher': IMG, 'URL': 'javascript:window.hit=1', 'DOI': ''})
    write('s2', odd)
    good = item('s3', 'With a link', 'joint'); good['csl']['URL'] = 'https://example.org/paper'; write('s3', good)

    with sync_playwright() as p:
        ctx = p.chromium.launch(headless=True).new_context(locale='ko-KR', viewport={'width': 1400, 'height': 860}, permissions=['clipboard-read', 'clipboard-write'], bypass_csp=True)  # (the page's policy off: what's tested is that it isn't needed)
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
        titles = lambda: tab.items.locator('[data-cell=title] [data-title]').evaluate_all('(all) => all.map((e) => e.dataset.title)')
        expect(tab.items.filter(has_text='With a link')).to_have_count(1, timeout=15_000); page.wait_for_timeout(1500)
        # (boss's own share: what's in it is all there, as is the old library; after a reload too)
        def all_there():
            for _ in range(50):
                if len(titles()) == 5 + len(OLD): break
                page.wait_for_timeout(200)
            got = titles(); assert len(got) == 5 + len(OLD) and {f'Old {k}' for k in range(len(OLD))} <= set(got) and {'Bad id', 'Bad id inside'} <= set(got), got
        all_there(); page.reload(); connected(page, 'boss'); all_there(); page.wait_for_timeout(1500); all_there()
        assert {i for i in state(boss)} >= set(OLD)
        assert page.locator('[data-url]').evaluate_all('(all) => all.map((a) => a.href)') == ['https://example.org/paper']
        tab.items.filter(has_text='Odd').click(); expect(tab.details).to_be_visible()
        assert page.locator('a[href^="javascript" i]').count() == 0
        OK = {'DIV', 'SPAN', 'I', 'B', 'SUP', 'SUB', 'A'}
        LOOK = """(el) => [...el.querySelectorAll('*')].map((e) => [e.tagName, [...e.attributes].map((a) => [a.name, a.value])])"""
        def clean(all_):
            for tag, attrs in all_:
                assert tag in OK and all(n in ('class', 'style') or (n == 'href' and v.startswith('http')) or n in ('target', 'rel') for n, v in attrs), (tag, attrs)
        page.keyboard.press('Control+a'); page.keyboard.press('c'); box = page.locator('[data-bibliography]'); expect(box).to_contain_text(re.compile('shared one', re.I))
        for style in ('APA', 'IEEE', 'MLA', 'Harvard', 'Vancouver'):
            page.locator('[data-cite]').get_by_text(style, exact=True).click(); page.wait_for_timeout(300)
            expect(box).to_contain_text(re.compile('with a link', re.I)); clean(box.evaluate(LOOK)); assert box.locator('.csl-entry').count() == 5 + len(OLD) and box.locator('sub').count() == 1, style
            page.locator('[data-cite]').get_by_role('button', name='참고문헌 목록 복사').click(); page.wait_for_timeout(300)
            copied = page.evaluate("async () => (await (await navigator.clipboard.read())[0].getType('text/html')).text()")
            assert 'with a link' in copied.lower(), copied
            clean(page.evaluate("(h) => (%s)(new DOMParser().parseFromString(h, 'text/html').body)" % LOOK, copied))
        assert not page.evaluate('window.hit') and not any('example.org' in u for u in asked), asked
        # (and the rest still goes both ways)
        page.keyboard.press('Escape'); expect(page.locator('[data-cite]')).to_have_count(0); tab.items.filter(has_text='Shared one').click()
        f = tab.details.locator('[data-field=title]'); f.fill('Shared one, changed'); f.press('Tab')
        for _ in range(50):
            if 's1' in (now := state(cat, f'sync/shares/{sid}')) and now['s1']['csl']['title'] == 'Shared one, changed': break
            page.wait_for_timeout(200)
        else: raise AssertionError(now['s1'])
        assert not page.evaluate('window.hit')

        # attached files: a PDF opens, a page is downloaded
        page.evaluate("() => { window.open = (u) => { void fetch(u).then((r) => r.blob()).then((b) => { window.opened = b.type }); return null } }")
        for name, mime, want in (('a.pdf', 'application/pdf', 'application/pdf'), ('b.html', 'text/html', 'application/octet-stream'), ('c.svg', 'image/svg+xml', 'application/octet-stream'), ('d.png', 'image/png', 'image/png'), ('e.txt', 'text/plain', 'text/plain')):
            tab.details.locator('input[type=file]').set_input_files([{'name': name, 'mimeType': mime, 'buffer': f'{name} of the test'.encode()}])
            row = tab.details.locator('[data-attachment]', has=page.get_by_role('button', name=name, exact=True))
            pick = page.locator('#drive-pick'); expect(pick).to_be_visible(); expect(pick.locator('#drive-pick-ok')).to_be_enabled(); pick.locator('#drive-pick-ok').click(); expect(pick).to_have_count(0)
            expect(row).to_be_visible(timeout=15_000)
            page.evaluate('window.opened = null'); row.get_by_role('button', name=name, exact=True).click(); page.wait_for_function('window.opened', timeout=10_000)
            assert page.evaluate('window.opened') == want, (name, page.evaluate('window.opened'))
        ctx.close()

        # cat, whose it isn't: the one with a bad id is left out, and said to be; not lost to the others as this browser sends a whole copy
        ctx = p.chromium.launch(headless=True).new_context(locale='ko-KR', viewport={'width': 1400, 'height': 860})
        ctx.add_init_script(f"if (location.origin.startsWith('http://localhost')) localStorage.setItem('bibcat:hub', {json.dumps(HUB)})")
        ctx.route(re.compile(r'^https?://(?!localhost[:/]|127\.0\.0\.1[:/]|hub\.csw\.localhost[:/])'), lambda r: r.abort())
        tab = App(ctx, home); page = tab.page
        page.locator('#btn-account').click(); page.click('#account-connect'); page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load')
        page.fill('#server', SRV); page.click('button'); allow(page, 'cat', home); connected(page, 'cat')
        expect(page.get_by_text('참고문헌 1개를 가져오지 않았어요')).to_be_visible(timeout=15_000)
        expect(tab.items).to_have_count(4); assert 'Bad id' not in titles(), titles()
        page.reload(); connected(page, 'cat'); page.wait_for_timeout(2000); expect(tab.items).to_have_count(4)
        before = state(boss, f'sync/shares/{sid}'); assert BAD in before
        path, copied = f'/api/bibcat/sync/shares/{sid}', lambda: (boss.get(f'{path}/state').json().get('snapshot') or {}).get('seq') or 0
        was = copied()
        for n in range(6):
            boss.post(f'{path}/ops', json={'device': 'test', 'ops': [{'id': str(uuid.uuid4()), 'body': {'kind': 'item', 'id': 's3', 'value': {**good, 'note': f'{n}-{k}'}}} for k in range(100)]}).raise_for_status()
        for _ in range(100):
            if copied() > was: break
            page.wait_for_timeout(200)
        else: raise AssertionError('no whole copy sent')
        after = state(boss, f'sync/shares/{sid}'); assert set(after) == set(before) and after[BAD]['csl']['title'] == 'Bad id' and 'refused' not in after[BAD], (set(before), set(after))
    print('all passed')
finally:
    server.terminate(); server.wait()
