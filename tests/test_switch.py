"""Another account chosen in one tab while bibcat is open in another, with collections shared (a corecat server and hub as in test_hub.py).
The tab that switches is bibcat at another port (a browser storage of its own, as another app's tab has), then one at the same address.
- there and back: the first account's shared collections are here again without a reload, a change not sent yet kept once on the server, its own only
- while on the other account, the server isn't asked about the first one's shares on and on
- shared with the other account too: its own place for the collection isn't changed
- a browser whose shared collections went missing (an earlier build's): they come back as it's opened
- switched while the server doesn't answer: the shares wait for the account's own data
Build first (npm run build), then: uv run python tests/test_switch.py
OLD=<an earlier build's web folder>: that build first, to see what it does, then this one over the browser it leaves."""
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
NEW, OLD = os.environ.get('NEW') or str(ROOT / 'apps/web/dist'), os.environ.get('OLD')
served = [OLD or NEW]
class Site(Quiet):
    def __init__(self, *a, **k): super().__init__(*a, directory=served[0], **k)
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
    put(boss, ('item', item('own', 'Own of boss'))); put(cat, ('collection', coll('folder', 'Folder of cat')), ('item', item('cats', 'Own of cat')))
    made = boss.post('/api/bibcat/sync/shares', json={'root': 'joint', 'name': 'Joint', 'body': {'collections': [coll('joint', 'Joint')], 'items': [item('s1', 'Shared one', 'joint'), item('s2', 'Shared two', 'joint')]}})
    made.raise_for_status(); sid = made.json()['id']

    with sync_playwright() as p:
        ctx = p.chromium.launch(headless=True).new_context(locale='ko-KR', viewport={'width': 1400, 'height': 860})
        ctx.add_init_script(f"if (location.origin.startsWith('http://localhost')) localStorage.setItem('bibcat:hub', {json.dumps(HUB)})")
        ctx.route(re.compile(r'^https?://(?!localhost[:/]|127\.0\.0\.1[:/]|hub\.csw\.localhost[:/])'), lambda r: r.abort())  # (nothing asked elsewhere)
        sent = []  # (what's asked about shares: by any tab)
        ctx.on('request', lambda r: sent.append((r.method, r.url, r.post_data or '')) if '/api/bibcat/sync/shares' in r.url and r.method != 'OPTIONS' else None)
        tab = App(ctx, home); page = tab.page
        # (errors said by the network, as the test breaks it, aside)
        def until(what, test=bool, seconds=15):
            for _ in range(seconds * 5):
                if test(got := what()): return got
                page.wait_for_timeout(200)
            raise AssertionError(f'never: {got!r}'[:800])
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
        def switch(q, name, back):
            q.locator('#btn-account').click(); q.click('#account-switch'); allow(q, name, back); connected(q, name)
        page.locator('#btn-account').click(); page.click('#account-connect'); page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load')
        page.fill('#server', SRV); page.click('button'); allow(page, 'boss', home); connected(page, 'boss')
        titles = lambda: sorted(tab.items.locator('[data-cell=title] [data-title]').evaluate_all('(all) => all.map((e) => e.dataset.title)'))  # (at once: rows come and go)
        BOSS, CAT = ['Own of boss', 'Shared one', 'Shared two'], ['Own of cat']
        until(titles, lambda t: t == BOSS)
        far = ctx.new_page(); far.goto(other); connected(far, 'boss')

        if OLD:
            page.wait_for_timeout(2000); switch(far, 'cat', other); sent.clear(); page.wait_for_timeout(5000)
            print(f'the earlier build: {len(sent)} asked about shares in 5 s on the other account')
            switch(far, 'boss', other); page.wait_for_timeout(5000); print('  back:', titles()); page.reload(); connected(page, 'boss'); page.wait_for_timeout(3000); print('  loaded again:', titles())
            far.close(); served[0] = NEW; page.reload(); connected(page, 'boss')
            until(titles, lambda t: t == BOSS); print('  this build over it: back')
            far = ctx.new_page(); far.goto(other); connected(far, 'boss')

        blocked = [False]
        ctx.route(re.compile(r'.*/api/bibcat/sync/shares/[^/]+/ops$'), lambda r: r.abort() if blocked[0] and r.request.method == 'POST' else r.continue_())
        def there_and_back(q, back, title, cats, what):
            was = titles(); page.bring_to_front(); until(lambda: state(boss, f'sync/shares/{sid}'))
            page.wait_for_timeout(1500)
            blocked[0] = True
            tab.items.filter(has_text='Shared one').click(); f = tab.details.locator('[data-field=title]'); f.fill(title); f.press('Tab'); page.wait_for_timeout(1000)
            assert state(boss, f'sync/shares/{sid}')['s1']['csl']['title'] != title
            q.bring_to_front(); switch(q, 'cat', back); connected(page, 'cat'); until(titles, lambda t: t == cats)
            blocked[0] = False; sent.clear(); page.wait_for_timeout(5000); n = len(sent)
            assert n < 12, f'{what}: {n} asked in 5 s'
            assert titles() == cats and title not in json.dumps(state(cat)) and not any(title in x[2] for x in sent), titles()
            sent.clear(); switch(q, 'boss', back); connected(page, 'boss')
            until(titles, lambda t: t == sorted(title if x == was_title[0] else x for x in was)); was_title[0] = title
            until(lambda: state(boss, f'sync/shares/{sid}')['s1']['csl']['title'], lambda t: t == title); page.wait_for_timeout(2000)
            s = boss.get(f'/api/bibcat/sync/shares/{sid}/state').json()
            kept = [o for o in s['ops'] if title in json.dumps(o, ensure_ascii=False)]
            posts = [[o['id'] for o in json.loads(b)['ops'] if title in json.dumps(o, ensure_ascii=False)] for m, u, b in sent if m == 'POST' and title in b]
            assert len(kept) == 1 and {i for ids in posts for i in ids} == {kept[0]['id']}, (what, posts, kept)  # (asked twice, perhaps, as it's switched: the same change, kept once)
            expect(page.locator('[data-section=collection]', has_text='Joint')).to_have_count(1)
            print(f'{what}: back without a reload, the unsent change on the server once; {n} asked about shares in 5 s on the other account', flush=True)
        # (the shared item's title now, told apart by 'Shared one' at its start)
        was_title = ['Shared one']
        there_and_back(far, other, 'Shared one, changed', CAT, 'another app\'s tab')

        # shared with cat too, who has it in a folder of their own
        boss.post(f'/api/bibcat/shares/{sid}/invites', json={'username': 'cat', 'role': 'editor', 'name': 'Joint'}).raise_for_status()
        mail = cat.get('/api/bibcat/mail').json()['mail'][0]; cat.post(f"/api/bibcat/mail/{mail['id']}/answer", json={'accept': True}).raise_for_status()
        place = coll('joint', 'Joint', parent='folder', rank=5, share=sid, stub=True); put(cat, ('collection', place))
        theirs = sorted(CAT + ['Shared one, changed', 'Shared two'])
        there_and_back(far, other, 'Shared one, again', theirs, 'shared with the other too')
        now = state(cat)['joint']; assert {k: now.get(k) for k in ('parent', 'rank', 'share', 'stub')} == {'parent': 'folder', 'rank': 5, 'share': sid, 'stub': True}, now
        assert set(state(cat)) == {'folder', 'cats', 'joint'}, state(cat)

        # the same, by a tab at the same address (the same storage)
        far.close(); near = ctx.new_page(); near.goto(home); connected(near, 'boss')
        there_and_back(near, home, 'Shared one, once more', sorted(CAT + ['Shared one, again', 'Shared two']), 'a tab at the same address')
        now = state(cat)['joint']; assert (now.get('parent'), now.get('rank')) == ('folder', 5), now
        near.close(); far = ctx.new_page(); far.goto(other); connected(far, 'boss')

        # switched as the server doesn't give the other's library just then: the shares come after it, and all's there in the end
        down = [True]
        ctx.route(re.compile(r'.*/api/bibcat/sync/state$'), lambda r: r.abort() if down[0] and r.request.method == 'GET' else r.continue_())
        switch(far, 'cat', other); page.wait_for_timeout(3000); down[0] = False
        until(titles, lambda t: t == sorted(CAT + ['Shared one, once more', 'Shared two']), 30); page.wait_for_timeout(2000); assert len(titles()) == 3, titles()
        switch(far, 'boss', other); BOSS = sorted(['Own of boss', 'Shared one, once more', 'Shared two']); until(titles, lambda t: t == BOSS)
        print('the server not answering as it\'s switched: all there after')

        # a browser that lost them: its list says they're here, they aren't (one of them never changed since it was shared: at 0 in its sync)
        made = boss.post('/api/bibcat/sync/shares', json={'root': 'quiet', 'name': 'Quiet', 'body': {'collections': [coll('quiet', 'Quiet')], 'items': [item('q1', 'Quiet one', 'quiet')]}}); made.raise_for_status()
        BOSS = sorted([*BOSS, 'Quiet one']); page.reload(); connected(page, 'boss'); until(titles, lambda t: t == BOSS); page.wait_for_timeout(1500)
        keep = page.evaluate("(k) => new Promise((done) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { r.result.transaction('meta').objectStore('meta').get(k).onsuccess = (e) => done(e.target.result) } })", f"share:{made.json()['id']}:kept")
        assert keep['account'] and keep['seq'] == 0, keep
        page.evaluate("""() => new Promise((done) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const tx = r.result.transaction(['items', 'collections'], 'readwrite')
          for (const s of ['items', 'collections']) tx.objectStore(s).openCursor().onsuccess = (e) => { const c = e.target.result; if (c) { if (c.value.share && !c.value.stub) c.delete(); c.continue() } }
          tx.oncomplete = () => done() } })""")
        page.reload(); connected(page, 'boss'); until(titles, lambda t: t == BOSS)
        print('lost before: back as it\'s opened')

        # what's sent doesn't get there, what's asked does (a change to one's own, one to a shared one, a PDF): not tried over and over
        asked, cut = [], [True]
        ctx.on('request', lambda r: asked.append(f'{r.method} {r.url.split("/api/")[-1]}') if r.url.startswith(f'{SRV}/api/') and r.method != 'OPTIONS' else None)
        ctx.route(re.compile(re.escape(SRV) + '/api/bibcat/.*'), lambda r: r.abort() if cut[0] and r.request.method in ('POST', 'PUT') else r.fallback())
        def pdf(name):
            tab.details.locator('input[type=file]').set_input_files([{'name': f'{name}.pdf', 'mimeType': 'application/pdf', 'buffer': f'%PDF-1.4\n% {name}\n%%EOF'.encode()}])
            ok = page.locator('#drive-pick-ok'); expect(ok).to_be_enabled(); ok.click(); expect(page.locator('#drive-pick')).to_have_count(0); expect(tab.details.get_by_role('button', name=f'{name}.pdf', exact=True)).to_be_visible()
        on_server = lambda: len(boss.get('/api/bibcat/files').json()['files'])
        # (one before, so that the folder's there: without it the dialog stays, saying it couldn't)
        cut[0] = False; tab.items.filter(has_text='Own of boss').click(); pdf('before'); until(on_server, lambda k: k == 1); cut[0] = True
        far.close(); page.wait_for_timeout(1000); asked.clear()
        for was, now in (('Own of boss', 'Own of boss, cut off'), ('Quiet one', 'Quiet one, cut off')):
            tab.items.filter(has_text=was).click(); f = tab.details.locator('[data-field=title]'); f.fill(now); f.press('Tab')
        pdf('cut')
        page.wait_for_timeout(10_000); n = len(asked); most = {x: asked.count(x) for x in set(asked)}
        assert n < 60, f'{n} asked in 10 s: {sorted(most.items(), key=lambda x: -x[1])[:8]}'
        cut[0] = False; until(lambda: state(boss)['own']['csl']['title'], lambda t: t == 'Own of boss, cut off', 60)
        until(lambda: state(boss, f"sync/shares/{made.json()['id']}")['q1']['csl']['title'], lambda t: t == 'Quiet one, cut off', 60)
        until(on_server, lambda k: k == 2, 90)
        print(f'sending cut off, asking not: {n} asked in 10 s; all sent after')
        bad = [m for m in tab.problems if not m.startswith('Failed to load resource')]; assert not bad, bad
finally:
    server.terminate(); server.wait(10)
    for s in servers: s.shutdown()
print('all passed')
