"""One tap does one thing: what a tap opens isn't clicked itself by the click the browser makes of that tap. A list longer than the screen, on a
phone and a wide touch screen: tapped (real touches) just where each button and field of the details comes, the reference's details open and no
more: none thrown away, nothing focused (no keyboard), and one Back closes them. Each row's ⋮ opens its menu, and chooses nothing in it.
Build first (npm run build), then: uv run python tests/test_tap.py"""
import functools, http.server, os, pathlib, re, tempfile, threading
from playwright.sync_api import expect, sync_playwright
from app import App, Quiet, ROOT

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    srv = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=os.environ.get('NEW') or ROOT / 'apps/web/dist')); threading.Thread(target=srv.serve_forever, daemon=True).start()
    bib = pathlib.Path(tmp, 'many.bib'); bib.write_text('\n'.join(f'@article{{a{k}, title={{Paper number {k:02d}}}, author={{Kim, A}}, year={{2020}}, doi={{10.1000/a{k}}}, url={{https://example.org/{k}}}}}' for k in range(30)))
    for w, h in ((360, 780), (1180, 820)):
        ctx = p.chromium.launch_persistent_context(f'{tmp}/{w}', channel='chromium', headless=True, locale='ko-KR', viewport={'width': w, 'height': h}, is_mobile=True, has_touch=True)
        ctx.route(re.compile(r'^https?://(?!localhost)'), lambda r: r.abort())
        a = App(ctx, f'http://localhost:{srv.server_port}/'); page, items, details = a.use('page items details'); cdp = ctx.new_cdp_session(page)
        a.take(str(bib)); expect(items).to_have_count(30); page.keyboard.press('Escape'); expect(page.locator('[data-sonner-toast]')).to_have_count(0, timeout=20_000)
        def tap(x, y):
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]}); page.wait_for_timeout(60); cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        row_at = lambda x, y: page.evaluate("([x, y]) => { const e = document.elementFromPoint(x, y); return e?.closest('button, a, input') ? null : e?.closest('[data-item]')?.dataset.item ?? null }", [x, y])
        shut = lambda: (page.go_back(), expect(details).to_have_count(0), page.wait_for_timeout(250))
        # where the details' buttons and fields come
        b = items.nth(3).bounding_box(); tap(b['x'] + 100, b['y'] + 12); expect(details).to_be_visible(); page.wait_for_timeout(500)
        spots = page.evaluate("[...document.querySelectorAll('[data-details] :is(button, input, textarea, a)')].map((e) => { const r = e.getBoundingClientRect(); return [e.getAttribute('aria-label') || e.textContent.trim().slice(0, 12) || e.tagName, r.left + r.width / 2, r.top + r.height / 2, r.left + 12] })")
        shut(); done = []
        for name, x, y, left in spots:
            for at in {round(x), round(left)}:
                if not (0 < at < w and 0 < y < h) or not row_at(at, y): continue
                tap(at, y); expect(details).to_be_visible(); page.wait_for_timeout(350)
                said = page.evaluate("[document.querySelectorAll('[data-item]').length, document.activeElement?.tagName, document.querySelectorAll('[role=dialog][data-state=open], [role=menu]').length]")
                assert said[0] == 30 and said[1] not in ('INPUT', 'TEXTAREA') and not said[2], (w, name, at, y, said)
                shut(); done.append(name)
        assert any('휴지통' in n for n in done), done
        print(f'{w}x{h}: {len(done)} taps where the details have something: opened, and no more')
        if w < 600:
            menu = page.get_by_role('menu')
            for k in range(30):
                b = items.nth(k).locator('[data-row-menu]').bounding_box()
                if not b or b['y'] < 50 or b['y'] + b['height'] > h: continue
                tap(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2); expect(menu).to_be_visible(); page.wait_for_timeout(300); expect(menu).to_be_visible(); expect(page.locator('[role=dialog][data-state=open]')).to_have_count(0); expect(items).to_have_count(30)
                page.keyboard.press('Escape'); expect(menu).to_have_count(0)
            print('each ⋮: its menu, nothing chosen')
            # a tag offered, tapped: added, and what's under the list isn't pressed
            for k in (0, 1):
                b = items.nth(k).bounding_box(); tap(100, b['y'] + 12); tag = details.get_by_role('combobox', name='태그 추가'); tag.tap(); tag.press_sequentially('to-read' if not k else 'to')
                if not k: tag.press('Enter')
                else:
                    o = page.locator('#bibcat-tag-list [role=option]').first; expect(o).to_be_visible(); page.wait_for_timeout(300); b = o.bounding_box(); tap(b['x'] + 30, b['y'] + b['height'] / 2); expect(details.get_by_text('to-read', exact=True)).to_be_visible(); page.wait_for_timeout(400)
                    expect(details).to_be_visible(); expect(page.locator('[role=dialog][data-state=open], [role=menu]')).to_have_count(0)
                page.get_by_role('button', name='뒤로', exact=True).tap(); expect(details).to_have_count(0); page.wait_for_timeout(250)
            expect(items).to_have_count(30); print('a tag offered, tapped: added')
        bad = [m for m in a.problems if 'Failed to load resource' not in m]; assert not bad, bad
        ctx.close()
    srv.shutdown()
print('all passed')
