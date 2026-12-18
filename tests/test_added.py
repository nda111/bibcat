"""Works another app asks bibcat to `add`, through the account's server, which passes it to every bibcat page open (bibcat's task 52): three
pages in two browsers, and each work is there once; where it was asked to go (collections, a new one, a shared one); those there already
put there too, not made twice; asked again, nothing comes back that was thrown away since; with no key (an older pdfcat), still once.
The server posts the ask itself, as pdfcat's hub would have it do; made-up works, none looked up anywhere.
With OLD_DIST, the pages of a release before 2.3 (its apps/web/dist): one of them open beside these adds nothing by `add-once`.
Build first (npm run build), then: [OLD_DIST=...] uv run python tests/test_added.py"""
import functools, hashlib, http.server, json, os, pathlib, re, socket, subprocess, tempfile, threading, time, uuid
import httpx
from playwright.sync_api import expect, sync_playwright
from app import App, Quiet, ROOT

def free():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]
SERVER, HUB_PORT = free(), free(); SRV, HUB, PASSWORD = f'http://127.0.0.1:{SERVER}', f'http://hub.csw.localhost:{HUB_PORT}', 'correct horse'
hub_out = pathlib.Path(tempfile.mkdtemp(prefix='bibcat-hub-'))
subprocess.run(['node', 'node_modules/@corecat/client/test-hub/build.mjs', '--app', 'bibcat', '--out', str(hub_out)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL, env={**os.environ, 'PATH': f"{ROOT / '.venv/bin'}:{os.environ['PATH']}"})
(hub_out / '_corecat').mkdir(); (hub_out / '_corecat/site.json').write_text('{}')
hub_srv = http.server.ThreadingHTTPServer(('127.0.0.1', HUB_PORT), functools.partial(Quiet, directory=str(hub_out))); threading.Thread(target=hub_srv.serve_forever, daemon=True).start()
web = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=ROOT / 'apps/web/dist')); threading.Thread(target=web.serve_forever, daemon=True).start()
old = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=os.environ.get('OLD_DIST') or '.')) if os.environ.get('OLD_DIST') else None
if old: threading.Thread(target=old.serve_forever, daemon=True).start()
home, data = f'http://localhost:{web.server_port}/', tempfile.mkdtemp(prefix='bibcat-srv-')
SERVE = f"""
from corecat import App, config as C
from corecat.server import create_app
import bibcat_server.plugin as bibcat, corecat.core as K, uvicorn
pdfcat = App(name='pdfcat', version='2.0.0', caps=['open'])
@pdfcat.route.post('/ask')
def ask(user, body, core):
    core.bus_post(user['id'], {{'from': 'pdfcat', 'to': 'bibcat', 'type': body['type'], 'id': body['id'], 'body': body['body']}})
    return {{'ok': True}}
@pdfcat.route.get('/said')
def said(user, core, id: str):
    return {{'said': [m['body'] for _, _, m in core.bus['kept'].get(user['id'], []) if m['type'] == 'reply' and m.get('re') == id]}}
@pdfcat.route.get('/pages')
def pages(user, core):
    return {{'n': len(core.bus['conns'].get(user['id'], []))}}
dbcat = App(name='dbcat', version='1.0.0', drive=True)
K.API_PER_MINUTE = 100_000
uvicorn.run(create_app(C.load({data!r}, port={SERVER}, hub_origins={HUB!r}), apps=[bibcat.app, pdfcat, dbcat]), host='127.0.0.1', port={SERVER}, log_level='warning')
"""
server = subprocess.Popen([str(ROOT / '.venv/bin/python'), '-c', SERVE], cwd=str(ROOT), env={**os.environ, **{f'CORECAT_NO_{x}': '1' for x in ('UPDATES', 'MDNS', 'TAILSCALE', 'DIALOG')}})
problems = []
try:
    for _ in range(150):
        try:
            if httpx.get(f'{SRV}/api/core/hello').status_code == 200: break
        except httpx.HTTPError: pass
        time.sleep(0.1)
    boss = httpx.Client(base_url=SRV); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status(); boss.post('/api/core/login', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
    boss.post('/api/core/admin/users', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        def page_of(ctx, home=home): x = App(ctx, home); x.account = x.page.locator('#btn-account'); return x
        def browse(home=home):
            ctx = browser.new_context(locale='ko-KR', viewport={'width': 1400, 'height': 860}); ok = re.compile(r'^https?://(localhost|127\.0\.0\.1|hub\.csw\.localhost)[:/]')
            ctx.route(re.compile(r'^https?://.*'), lambda r: r.continue_() if ok.match(r.request.url) else (problems.append(f'asked elsewhere: {r.request.url}'), r.abort()))
            # (a reference the pointer rests on is checked: nothing known of any)
            ctx.route(re.compile(r'^https://api\.(crossref|datacite|semanticscholar)\.org/.*'), lambda r: r.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps({'message': {'items': []}, 'data': []})))
            ctx.add_init_script(f"if (location.href.startsWith({json.dumps(home)})) localStorage.setItem('bibcat:hub', {json.dumps(HUB)})")
            x = page_of(ctx, home); pg = x.page; x.account.click(); pg.click('#account-connect'); pg.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); pg.fill('#server', SRV); pg.click('button'); pg.wait_for_url(lambda u: u.startswith(SRV))
            for _ in range(60):
                if pg.url.startswith(home): break
                try:
                    if pg.locator('#username').is_visible(): pg.fill('#username', 'boss', timeout=1000); pg.fill('#password', PASSWORD, timeout=1000); pg.keyboard.press('Enter')
                    elif pg.locator('#go').is_visible(): pg.click('#go', timeout=1000)
                except Exception: pass
                pg.wait_for_timeout(150)
            expect(x.account).to_have_attribute('aria-label', 'boss', timeout=15_000); return x
        a = browse(); b = page_of(a.page.context); expect(b.account).to_have_attribute('aria-label', 'boss', timeout=15_000); c = browse(); pages = [a, b, c]
        def until(what, test, seconds=15):
            end = time.time() + seconds
            while True:
                got = what()
                if test(got): return got
                assert time.time() < end, f'never: {got!r}'[:500]
                a.page.wait_for_timeout(100)
        def ask(type_, body, each=False):
            """Asked of every page at once, as the server does; what they all said, the same (`each`: what each said)"""
            mid = uuid.uuid4().hex; boss.post('/api/pdfcat/ask', json={'type': type_, 'id': mid, 'body': body}).raise_for_status()
            said = until(lambda: boss.get('/api/pdfcat/said', params={'id': mid}).json()['said'], lambda s: len(s) >= 3)
            if each: return said
            assert all(s == said[0] for s in said), said
            return said[0]
        def settled():
            """What each of the three has, once they're the same and the server has no more coming: (title, trashed, collections, share)"""
            READ = """() => new Promise((ok) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const q = r.result.transaction('items').objectStore('items').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result.map((i) => [i.id, i.csl.title, !!i.trashed, i.collections.slice().sort(), i.share ?? '']).sort()) } } })"""
            last = [None, 0]
            def same():
                got = [x.page.evaluate(READ) for x in (a, c)]
                if got[0] != got[1] or got[0] != last[0]: last[:] = [got[0], time.time()]; return None
                return got[0] if time.time() - last[1] > 0.8 else None
            return until(same, lambda g: g is not None)
        title = lambda items, t: [i for i in items if i[1] == t]
        work = lambda t, who='Kim': {'type': 'article-journal', 'title': t, 'author': [{'family': who, 'given': 'Minji'}]}

        until(lambda: boss.get('/api/pdfcat/pages').json()['n'], lambda n: n == 3); ready = lambda: boss.post('/api/pdfcat/ask', json={'type': 'collections', 'id': (m := uuid.uuid4().hex), 'body': {}}) and (a.page.wait_for_timeout(700), boss.get('/api/pdfcat/said', params={'id': m}).json()['said'])[1]
        until(ready, lambda s: len(s) == 3)  # (each of them on the bus, and answering)

        # fifty, to three pages of two browsers: fifty; said once, by the page that did it, in each browser at most
        fifty, key = [work(f'Nap number {k}') for k in range(50)], str(uuid.uuid4())
        assert ask('add-once', {'works': fifty, 'key': key, 'into': [], 'made': []}) == {'ok': True, 'added': 50, 'there': 0}
        items = settled(); assert len(items) == 50 and len({i[1] for i in items}) == 50, len(items)
        for x in pages: expect(x.page.locator('[data-section=all]')).to_contain_text('50')
        toasts = [x.page.get_by_text('pdfcat에서 50개 추가함').count() for x in (a, b)]; assert sum(toasts) <= 1, toasts

        # one thrown away, one deleted for good; the same ask again, as a hub back after a drop is sent it: neither comes back
        a.page.evaluate("localStorage.removeItem('bibcat:added')"); c.page.evaluate("localStorage.removeItem('bibcat:added')")  # (not even this browser's own note of it)
        a.items.filter(has_text='Nap number 7').click(); a.page.keyboard.press('Delete'); a.page.locator('[data-section=trash]').click(button='right'); a.page.get_by_role('menuitem', name='휴지통 비우기').click(); a.page.get_by_role('dialog').get_by_role('button', name='삭제').click()
        until(settled, lambda g: len(g) == 49)
        a.items.filter(has_text='Nap number 8').click(); a.page.keyboard.press('Delete'); until(settled, lambda g: sum(i[2] for i in g) == 1)
        assert ask('add-once', {'works': fifty, 'key': key, 'into': [], 'made': []}) == {'ok': True, 'added': 50, 'there': 0}
        items = settled(); assert len(items) == 49 and not title(items, 'Nap number 7') and title(items, 'Nap number 8')[0][2], len(items)
        # (the same list, pressed again in pdfcat: another key. Those there already stay one; the two thrown away are wanted again)
        assert ask('add-once', {'works': fifty[5:12], 'key': str(uuid.uuid4()), 'into': [], 'made': []}) == {'ok': True, 'added': 2, 'there': 5}
        items = settled(); assert len(items) == 51 and len([i for i in items if not i[2]]) == 50, len(items)

        # where: what there is to choose from, as the sidebar has it; a collection, and a new one; one there already goes in them too
        assert ask('collections', {}) == {'collections': []}
        a.page.keyboard.press('Shift+n'); n = a.page.get_by_role('textbox', name='이름 바꾸기'); n.fill('Whiskers'); n.press('Enter')
        for x in (b, c): expect(x.page.locator('[data-collection-row]')).to_contain_text('Whiskers', timeout=15_000)  # (named, not only there: it's shown before its name comes)
        there = ask('collections', {})['collections']; assert [(x['name'], x['parent'], 'shared' in x) for x in there] == [('Whiskers', None, False)], there
        w, new = there[0]['id'], str(uuid.uuid4())
        assert ask('add-once', {'works': [work('A Study of Whiskers'), fifty[1]], 'key': str(uuid.uuid4()), 'into': [w, new, 'gone-meanwhile'], 'made': [{'id': new, 'name': 'Naps', 'parent': None}]}) == {'ok': True, 'added': 1, 'there': 1}
        items = settled(); assert [title(items, t)[0][3] for t in ('A Study of Whiskers', 'Nap number 1')] == [sorted([w, new])] * 2 and len(title(items, 'Nap number 1')) == 1, items[:3]
        assert [x['name'] for x in ask('collections', {})['collections']] == ['Naps', 'Whiskers']

        # a shared collection: a reference in it is the share's, one more in the library's own is a copy; each once, new or there already
        c.page.locator('[data-collection-row]').filter(has_text='Naps').click(button='right'); c.page.get_by_role('menuitem', name='공유…').click(); c.page.fill('#share-user', 'cat'); c.page.click('#share-go')
        until(lambda: ask('collections', {}, each=True), lambda said: all([x.get('shared') for x in s['collections'] if x['name'] == 'Naps'] == [2] for s in said)); c.page.keyboard.press('Escape')  # (each page hears of the sharing in its own time)
        settled(); assert ask('add-once', {'works': [work('Shared and Kept'), fifty[2]], 'key': str(uuid.uuid4()), 'into': [w, new], 'made': []}) == {'ok': True, 'added': 1, 'there': 1}
        items = settled()
        for t in ('Shared and Kept', 'Nap number 2'): got = title(items, t); assert sorted(i[3] for i in got) == sorted([[w], [new]]) and sorted(bool(i[4]) for i in got) == [False, True], (t, got)

        # an older pdfcat, with no key: once, and once again within the minute
        for _ in range(2): assert ask('add', {'works': [work('From an Older pdfcat')]}) == {'ok': True, 'added': 1, 'there': 0}
        assert len(title(settled(), 'From an Older pdfcat')) == 1
        # the paper's PDF, put in the account's files by pdfcat: attached to the one reference, new or there already, once
        pdf = b'%PDF-1.4 made up'; h = hashlib.sha256(pdf).hexdigest(); D = '/api/dbcat/store'
        u = boss.post(f'{D}/uploads', json={'name': 'naps.pdf', 'size': len(pdf), 'type': 'application/pdf', 'sha256': h, 'blocks': [[h, len(pdf)]]}).json()
        if u['missing']: boss.put(f"{D}/uploads/{u['upload']}/blocks/{h}", content=pdf).raise_for_status()
        node = boss.post(f"{D}/uploads/{u['upload']}/done", json={}).json(); node = node.get('node', node); file = {'node': node['id'], 'hash': h, 'name': 'naps.pdf', 'size': len(pdf)}
        for t, said in (('Comes With Its PDF', {'ok': True, 'added': 1, 'there': 0}), ('Nap number 3', {'ok': True, 'added': 0, 'there': 1}), ('Nap number 3', {'ok': True, 'added': 0, 'there': 1})):
            assert ask('add-once', {'works': [work(t)], 'key': str(uuid.uuid4()), 'into': [], 'made': [], 'files': [{'work': 0, **file}]}) == said; assert len(title(settled(), t)) == 1
        for x in (a, c):
            x.page.locator('[data-section=all]').click()
            for t in ('Comes With Its PDF', 'Nap number 3'):
                # (found by its words, as a long list shows only those near)
                x.page.keyboard.press('Escape'); x.page.keyboard.press('Control+f'); x.page.keyboard.type(t); x.items.filter(has_text=t).first.click(); expect(x.details.get_by_role('button', name='naps.pdf', exact=True)).to_have_count(1)
        # a page of an older release, open since before this one: it leaves `add-once` alone, so there's one; and with only such a page open, none
        if old:
            o = browse(f'http://localhost:{old.server_port}/'); until(lambda: boss.get('/api/pdfcat/pages').json()['n'], lambda n: n == 4)
            asked = lambda type_, t: boss.post('/api/pdfcat/ask', json={'type': type_, 'id': (m := uuid.uuid4().hex), 'body': {'works': [work(t)], 'key': str(uuid.uuid4()), 'into': [], 'made': []}}) and m
            replies = lambda m: boss.get('/api/pdfcat/said', params={'id': m}).json()['said']
            # (asked the old way till it answers too: on the bus, its page may not be drawn yet)
            def four():
                m, end = asked('add', 'Asked the Old Way First'), time.time() + 2
                while len(got := replies(m)) < 4 and time.time() < end: a.page.wait_for_timeout(50)
                return got
            until(four, lambda s: len(s) == 4, 30)
            # (and by `add` after: once the old page has answered that, it has had the other)
            assert ask('add-once', {'works': [work('Beside an Old Page')], 'key': str(uuid.uuid4()), 'into': [], 'made': []}) == {'ok': True, 'added': 1, 'there': 0}
            until(lambda m=asked('add', 'Asked the Old Way'): replies(m), lambda s: len(s) == 4)
            items = settled(); assert len(title(items, 'Beside an Old Page')) == 1 and len(title(items, 'Asked the Old Way')) == 2, [i[:2] for i in items if 'Old' in i[1]]  # (by `add`: the old page's own besides)
            for x in pages: problems.extend(x.problems); x.page.close()
            def alone(what, test):
                end = time.time() + 15
                while not test(got := what()): assert time.time() < end, got; o.page.wait_for_timeout(50)
            alone(lambda: boss.get('/api/pdfcat/pages').json()['n'], lambda n: n == 1)
            once = asked('add-once', 'Only an Old Page'); then = asked('add', 'Then the Old Way'); alone(lambda: replies(then), lambda s: len(s) == 1); assert replies(once) == [], replies(once)
            print('with an old page: one by add-once, two by add')
        else:
            for x in pages: problems.extend(x.problems)
        browser.close()
finally:
    server.terminate(); server.wait(10); hub_srv.shutdown(); web.shutdown()
problems = [m for m in problems if '404' not in m]
assert not problems, problems
print('all passed')
