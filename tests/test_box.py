"""A box drawn over the list with the mouse, the pointer wandering in and out of it, over none, one and many: only the box and the rows it covers
change; what hangs on what's picked (the details, the columns' widths) once, as it's let go. Escape: as it was.
Build first (npm run build), then: uv run python tests/test_box.py [folder for screenshots]"""
from playwright.sync_api import expect
from app import app, FILES

with app() as a:
    page, items, details = a.use('page items details')
    a.take(str(FILES / 'refs.bib')); expect(items).to_have_count(3); page.keyboard.press('Escape'); expect(details).to_have_count(0); expect(page.locator('[data-sonner-toast]')).to_have_count(0, timeout=20_000); page.wait_for_timeout(500)  # (what it said, gone)
    on, box = page.locator('[data-item][aria-selected=true]'), page.locator('[data-box]')
    rows = [i.bounding_box() for i in items.all()]; right = rows[0]['x'] + rows[0]['width']; below = rows[2]['y'] + rows[2]['height'] + 150
    # (but the list's scroll bar, which comes as the pointer moves there, as ever: data-shown)
    WATCH = """() => { window.__other = []; window.__seen = new MutationObserver((all) => { for (const m of all) { const e = m.target.nodeType === 1 ? m.target : m.target.parentElement
      if (e === document.documentElement || e?.closest('[data-item], [data-box]') || m.attributeName === 'data-shown') continue; window.__other.push(`${m.type} ${m.attributeName} ${e?.tagName} ${e?.id} ${String(e?.className).slice(0, 60)}`) } })
      window.__seen.observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true }) }"""
    widths = lambda: page.evaluate("[...document.querySelectorAll('[data-col]')].map((e) => Math.round(e.getBoundingClientRect().width))")
    x0, y0 = rows[0]['x'] + 500, below
    def wander():
        """Over none, the last one, all, the last two, none, beside the list, one…"""
        for x, y in ((x0 - 60, below - 60), (x0 - 80, rows[2]['y'] + 10), (x0 + 90, rows[0]['y'] + 5), (x0 - 200, rows[1]['y'] + 8), (x0 + 30, below - 30), (60, rows[2]['y'] + 12), (x0 - 20, rows[2]['y'] + 12), (x0 + 60, below - 40), (x0 - 90, rows[2]['y'] + 10)):
            page.mouse.move(x, y, steps=6); page.wait_for_timeout(60)

    before = widths(); page.mouse.move(x0, y0); page.mouse.down(); page.mouse.move(x0 - 8, y0 - 8); page.wait_for_timeout(50); page.evaluate(WATCH)
    wander(); other = page.evaluate('window.__other'); assert not other, (len(other), other[:8])
    expect(on).to_have_count(1); expect(details).to_have_count(0); assert widths() == before; a.shot('box')
    # (the box: from the press to the pointer, no wider)
    b = box.bounding_box(); assert abs(b['x'] - (x0 - 90)) < 2 and abs(b['width'] - 90) < 3 and abs(b['y'] + b['height'] - y0) < 2, b
    page.mouse.up(); expect(box).to_be_hidden(); expect(on).to_have_count(1); expect(details).to_be_visible()  # (one: its details, now)
    page.wait_for_timeout(500); opened = widths()

    # with one picked: the details stay as it wanders over many; let go over two, they go
    page.mouse.move(x0 - 200, y0); page.mouse.down(); page.mouse.move(x0 - 208, y0 - 8); page.wait_for_timeout(50); page.evaluate('window.__seen.disconnect()'); page.evaluate(WATCH)
    for x, y in ((x0 - 260, rows[0]['y'] + 5), (x0 - 240, below - 30), (x0 - 260, rows[1]['y'] + 8)): page.mouse.move(x, y, steps=6); page.wait_for_timeout(80)
    other = page.evaluate('window.__other'); assert not other, (len(other), other[:8]); expect(details).to_be_visible(); assert widths() == opened
    expect(on).to_have_count(2); page.keyboard.press('Escape'); expect(box).to_be_hidden(); expect(on).to_have_count(1); page.mouse.up(); expect(on).to_have_count(1); expect(details).to_be_visible()
    page.mouse.move(x0 - 200, y0); page.mouse.down(); page.mouse.move(x0 - 260, rows[1]['y'] + 8, steps=6); page.mouse.up(); expect(on).to_have_count(2); expect(details).to_have_count(0)
    # Ctrl: besides those already; clicked where there are none: none
    page.wait_for_timeout(400); page.keyboard.down('Control'); page.mouse.move(x0, rows[0]['y'] + 10); page.mouse.down(); page.mouse.move(x0 + 60, rows[0]['y'] + 16, steps=4); expect(on).to_have_count(3); page.mouse.up(); page.keyboard.up('Control'); expect(on).to_have_count(3)
    page.mouse.click(x0, y0); expect(on).to_have_count(0)
