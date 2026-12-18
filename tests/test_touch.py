"""A finger on a phone, as in dbcat: a tap opens, holding picks, then each tap picks one more or one less, with a bar of what's done with them; a
row's menu by its button; nothing carried by a finger. And the system's Back, the browser's own: through an extension's tabs.goBack, which (as
the real button) skips a step of history put there by no press of anyone's. Playwright's go_back skips none, and whatever it asks of the page
counts as a press: so between Backs nothing is asked of it here.
Build first (npm run build), then: uv run python tests/test_touch.py [folder for screenshots]"""
import functools, http.server, json, pathlib, re, tempfile, threading
from playwright.sync_api import expect, sync_playwright
from app import App, FILES, Quiet, ROOT

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    ext = pathlib.Path(tmp, 'ext'); ext.mkdir(); (ext / 'w.js').write_text('')
    (ext / 'manifest.json').write_text(json.dumps({'manifest_version': 3, 'name': 'back', 'version': '1', 'permissions': ['tabs'], 'host_permissions': ['http://localhost/*'], 'background': {'service_worker': 'w.js'}}))
    srv = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=ROOT / 'apps/web/dist')); threading.Thread(target=srv.serve_forever, daemon=True).start()
    home = f'http://localhost:{srv.server_port}/'; before = home + 'app.webmanifest'  # (somewhere it was before bibcat)

    def phone(w, h):
        ctx = p.chromium.launch_persistent_context(f'{tmp}/{w}', channel='chromium', headless=True, locale='ko-KR', viewport={'width': w, 'height': h}, is_mobile=True, has_touch=True, args=[f'--disable-extensions-except={ext}', f'--load-extension={ext}'])
        ctx.route(re.compile(r'^https?://(?!localhost)'), lambda r: r.abort())
        worker = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
        a = App(ctx, before, drawn=False); a.page.goto(home); a.page.locator('main header').first.wait_for(timeout=20_000); a.worker = worker; a.cdp = ctx.new_cdp_session(a.page); a.take(str(FILES / 'refs.bib')); expect(a.items).to_have_count(3)
        return a
    def back(a, times=1):
        """The browser's own Back, so many times, nothing asked of the page between"""
        for _ in range(times):
            a.worker.evaluate("async () => { const t = (await chrome.tabs.query({ url: 'http://localhost/*' }))[0]; await chrome.tabs.goBack(t.id).catch(() => {}) }"); a.page.wait_for_timeout(900)
    finger = lambda a, kind, x=0, y=0: a.cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [] if kind == 'touchEnd' else [{'x': x, 'y': y}]})
    def middle(of): b = of.bounding_box(); return b['x'] + min(120, b['width'] / 2), b['y'] + b['height'] / 2
    def hold(a, of, ms=650):
        x, y = middle(of); finger(a, 'touchStart', x, y); a.page.wait_for_timeout(ms); finger(a, 'touchEnd'); a.page.wait_for_timeout(250)
    def tap(of): of.tap(position={'x': 120, 'y': 18})

    a = phone(360, 780); page, items, details = a.use('page items details')
    bar, count, menu = page.locator('#picked-bar'), page.locator('#picked-count'), page.get_by_role('menu')
    on = page.locator('[data-item][aria-selected=true]'); of = lambda title: items.filter(has_text=title)
    section = lambda name: (page.get_by_role('button', name='메뉴', exact=True).tap(), page.locator(f'[data-drawer] {name}').first.tap(), page.wait_for_timeout(400))
    left = lambda: page.url == before

    # a tap: its details, and it isn't picked; Back closes them
    tap(of('BERT')); expect(details).to_be_in_viewport(); expect(on).to_have_count(0); expect(bar).to_have_count(0)
    page.wait_for_timeout(400); back(a); expect(details).to_have_count(0); expect(items).to_have_count(3)
    # held: picked, no menu nor details; then each tap one more, one less; none left: it's over
    hold(a, of('BERT')); expect(on).to_have_count(1); expect(count).to_have_text('1개 선택'); expect(menu).to_have_count(0); expect(details).to_have_count(0); a.shot('touch-picked')
    tap(of('Attention')); expect(count).to_have_text('2개 선택'); expect(details).to_have_count(0); tap(of('BERT')); expect(count).to_have_text('1개 선택')
    tap(of('Attention')); expect(bar).to_have_count(0); expect(details).to_have_count(0)
    # moved by more than a little, it's neither; held then moved, nothing's carried
    x, y = middle(of('BERT')); finger(a, 'touchStart', x, y)
    for k in range(1, 8): finger(a, 'touchMove', x, y - 6 * k); page.wait_for_timeout(30)
    page.wait_for_timeout(600); finger(a, 'touchEnd'); page.wait_for_timeout(300); expect(on).to_have_count(0); expect(details).to_have_count(0); expect(page.locator('.corecat-lifted')).to_have_count(0)
    finger(a, 'touchStart', x, y); page.wait_for_timeout(600)
    for k in range(1, 8): finger(a, 'touchMove', x, y + 8 * k); page.wait_for_timeout(30)
    expect(page.locator('.corecat-lifted')).to_have_count(0); finger(a, 'touchEnd'); expect(count).to_have_text('1개 선택'); assert of('BERT').count() == 1
    page.locator('#picked-close').tap(); expect(bar).to_have_count(0); expect(on).to_have_count(0)
    # its menu, by its button: for it, not picked; Back closes it
    of('BERT').locator('[data-row-menu]').tap(); expect(menu).to_be_visible(); expect(on).to_have_count(0); expect(details).to_have_count(0); a.shot('touch-menu')
    for name in ('인용', '내보내기', '컬렉션에 넣기…', '휴지통으로'): expect(menu.get_by_role('menuitem', name=re.compile(name)).first).to_be_visible()
    page.wait_for_timeout(300); back(a); expect(menu).to_have_count(0); expect(items).to_have_count(3)
    # Select: picking without holding; all of them; a swipe from the left ends it, the drawer not pulled out
    page.locator('#select').tap(); expect(count).to_have_text('0개 선택'); expect(page.locator('#picked-cite')).to_be_disabled(); tap(of('BERT')); expect(count).to_have_text('1개 선택'); expect(details).to_have_count(0)
    page.locator('#picked-all').tap(); expect(count).to_have_text('3개 선택'); page.wait_for_timeout(300)
    def swipe(far):
        finger(a, 'touchStart', 40, 600)
        for k in range(1, far // 12): finger(a, 'touchMove', 40 + 12 * k, 600); page.wait_for_timeout(16)
        finger(a, 'touchEnd'); page.wait_for_timeout(600)
    drawer = page.locator('[data-drawer]'); swipe(150); expect(bar).to_have_count(0); expect(drawer).to_have_count(0)
    # (a long one, its way on after that isn't the browser's own Back; in a section too, which it stays in; with nothing picked, the drawer)
    hold(a, of('BERT')); swipe(310); assert page.url == home; expect(bar).to_have_count(0); expect(drawer).to_have_count(0); expect(items).to_have_count(3)
    section('[data-section=unfiled]'); hold(a, of('BERT')); swipe(310); assert page.url == home; expect(bar).to_have_count(0); expect(drawer).to_have_count(0); expect(page.locator('[data-heading]:not([inert])')).to_have_text('컬렉션에 없는 항목')
    swipe(310); assert page.url == home; expect(drawer).to_have_count(1); drawer.locator('[data-section=all]').tap(); expect(drawer).to_have_count(0); page.wait_for_timeout(400)
    # (and with a menu open, where it has nothing to do: not the browser's either)
    of('BERT').locator('[data-row-menu]').tap(); expect(menu).to_be_visible(); page.wait_for_timeout(300); finger(a, 'touchStart', 40, 700)
    for k in range(1, 26): finger(a, 'touchMove', 40 + 12 * k, 700); page.wait_for_timeout(16)
    finger(a, 'touchEnd'); page.wait_for_timeout(700); assert page.url == home, page.url
    if menu.count(): page.keyboard.press('Escape')
    expect(menu).to_have_count(0); page.wait_for_timeout(300)
    if drawer.count(): drawer.locator('[data-section=all]').tap(); expect(drawer).to_have_count(0); page.wait_for_timeout(400)  # (the finger coming down closes the menu; its way on may pull the drawer)
    # the system's Back swiped in from the edge: its first moves reach the page, then it's called off. The drawer isn't pulled by it, nor the
    # picking ended; one called off elsewhere, partway, leaves the drawer as it was
    lost = lambda: a.cdp.send('Input.dispatchTouchEvent', {'type': 'touchCancel', 'touchPoints': []})
    panel = page.locator('[role=dialog][aria-label=메뉴]')
    def begun(x, way, n): finger(a, 'touchStart', x, 600); [(finger(a, 'touchMove', x + way * 14 * k, 600), page.wait_for_timeout(10)) for k in range(1, n)]
    begun(4, 1, 6); assert panel.bounding_box()['x'] < -300, panel.bounding_box(); lost(); page.wait_for_timeout(500); expect(drawer).to_have_count(0)
    begun(60, 1, 10); assert panel.bounding_box()['x'] > -300; lost(); page.wait_for_timeout(500); expect(drawer).to_have_count(0); assert panel.bounding_box()['x'] < -300
    hold(a, of('BERT')); begun(4, 1, 8); lost(); page.wait_for_timeout(400); expect(count).to_have_text('1개 선택'); page.locator('#picked-close').tap(); expect(bar).to_have_count(0)
    page.get_by_role('button', name='메뉴', exact=True).tap(); expect(drawer).to_be_visible(); page.wait_for_timeout(400)
    begun(250, -1, 8); lost(); page.wait_for_timeout(500); expect(drawer).to_have_count(1); assert abs(panel.bounding_box()['x']) < 1; drawer.locator('[data-section=all]').tap(); expect(drawer).to_have_count(0); page.wait_for_timeout(400)
    # in a collection, from the bar: a new one, then one that's there; the picking over with it
    hold(a, of('BERT')); page.locator('#picked-into').tap(); into = page.locator('[data-into]'); expect(into).to_be_visible(); into.locator('[data-into-new]').tap()
    name = page.get_by_role('textbox', name='이름 바꾸기'); name.fill('읽을 것'); name.press('Enter'); head = page.locator('[data-heading]:not([inert])'); expect(head).to_have_text('읽을 것'); expect(items).to_have_count(1); expect(bar).to_have_count(0)
    section('[data-section=all]'); hold(a, of('Attention')); page.locator('#picked-into').tap(); a.shot('touch-into'); into.locator('[data-into-collection]', has_text='읽을 것').tap(); expect(into).to_have_count(0); expect(bar).to_have_count(0)
    # in a collection, in the trash, searching: the same; the menu under More
    section('[data-section=collection]'); expect(items).to_have_count(2); hold(a, of('BERT')); expect(count).to_have_text('1개 선택')
    page.locator('#picked-more').tap(); expect(menu.get_by_role('menuitem', name=re.compile('컬렉션에서 빼기'))).to_be_visible(); page.keyboard.press('Escape'); expect(menu).to_have_count(0); page.locator('#picked-close').tap()
    section('[data-section=all]'); hold(a, of('Deep Learning')); page.locator('#picked-trash').tap(); expect(items).to_have_count(2); expect(bar).to_have_count(0)
    section('[data-section=trash]'); tap(items.first); expect(details).to_be_in_viewport(); page.get_by_role('button', name='뒤로', exact=True).tap(); expect(details).to_have_count(0)
    hold(a, items.first); a.shot('touch-trash'); page.locator('#picked-restore').tap(); expect(items).to_have_count(0); expect(bar).to_have_count(0); section('[data-section=all]'); expect(items).to_have_count(3)

    # Back, one thing over another: the latest first, one at a time; only then is bibcat left. (Each time from the start: the first k of them)
    def now():
        if left(): return 'left'
        return ' '.join(([f'{page.locator("#picked-count").inner_text()[0]} picked'] if bar.count() else []) + [n for n, q in (('menu', '[role=menu]'), ('dialog', '[role=dialog][data-state=open]'), ('drawer', '[data-drawer]'), ('details', '[data-details]'), ('search', '[data-search=open]')) if page.locator(q).count()] + [head.inner_text()])
    search = lambda: (page.locator('[data-search]').tap(), page.wait_for_timeout(300), page.get_by_role('searchbox').fill('e'))
    ALL, READ = '모든 참고문헌', '읽을 것'
    def trial(a, what, do, want):
        got = []
        for k in range(len(want)):
            a.page.goto(before); a.page.evaluate("localStorage.setItem('bibcat:section', '{\"kind\":\"all\"}')"); a.page.goto(home); a.page.wait_for_timeout(600)
            for step in do: step(); a.page.wait_for_timeout(500)
            back(a, k); got.append(now())
        assert got == want, f'{what}: {got}, not {want}'
        print(f'{what}: {" -> ".join(got)}', flush=True)
    gone_into = lambda: section('[data-section=collection]')
    dialog = lambda: page.locator('#picked-cite').tap()
    trial(a, 'a collection, picking', [gone_into, lambda: hold(a, of('BERT'))], [f'1 picked {READ}', READ, ALL, 'left'])
    trial(a, 'a collection, the details', [gone_into, lambda: tap(of('BERT'))], [f'details {READ}', READ, ALL, 'left'])
    trial(a, 'searching, picking, a dialog', [search, lambda: hold(a, of('BERT')), dialog], [f'1 picked dialog search {ALL}', f'1 picked search {ALL}', f'search {ALL}', ALL, 'left'])
    trial(a, 'a section, then another, the drawer', [lambda: section('[data-section=unfiled]'), gone_into, lambda: page.get_by_role('button', name='메뉴', exact=True).tap()], [f'drawer {READ}', READ, '컬렉션에 없는 항목', ALL, 'left'])
    # picked by holding and let go by Back, over and over, however the holding ends (a phone may take
    # the gesture over as it's held: called off then, not lifted, and that's no press to the browser): never out of bibcat, till there's nothing to let go
    # (nothing is asked of the page between, which would count as a press)
    for how, end in (('lifted', 'touchEnd'), ('called off', 'touchCancel')):
        for times in (1, 2, 3, 5):
            a.page.goto(before); a.page.goto(home); a.page.wait_for_timeout(700); tap(of('BERT')); page.wait_for_timeout(400); back(a); spot = middle(of('BERT'))
            for _ in range(times):
                finger(a, 'touchStart', *spot); page.wait_for_timeout(650); a.cdp.send('Input.dispatchTouchEvent', {'type': end, 'touchPoints': []}); page.wait_for_timeout(300); back(a)
            assert not left(), f'{how}, {times} times: left'; expect(bar).to_have_count(0)
        back(a); assert left(), how
        print(f'picked and Back, {how}: stays, however many times', flush=True)
    trial(a, 'a menu, the dialog it opens', [lambda: of('BERT').locator('[data-row-menu]').tap(), lambda: menu.get_by_role('menuitem', name='내보내기', exact=False).first.tap()], [f'dialog {ALL}', ALL, 'left'])
    problems = a.problems; a.ctx.close()

    # a wide touch screen (a tablet held sideways): Back there too
    a = phone(1180, 820); page, items, details = a.use('page items details')
    bar, menu, head = page.locator('#picked-bar'), page.get_by_role('menu'), page.locator('[data-heading]:not([inert])')
    trial(a, 'a wide one, picked', [lambda: (page.locator('[data-section=unfiled]').tap()), lambda: tap(items.nth(0))], ['details 컬렉션에 없는 항목', '컬렉션에 없는 항목', ALL, 'left'])
    problems += a.problems; a.ctx.close(); srv.shutdown()
    problems = [m for m in problems if 'Failed to load resource' not in m and 'ViewTransition' not in m]; assert not problems, problems
print('all passed')
