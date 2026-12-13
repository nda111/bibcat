"""References dragged in the list (corecat's drag, as tabcat's and pdfcat's): the row itself carried, see-through, with the pointer, its
place left empty (one not picked too: it's picked as it's lifted); dropped between two rows (in the library's own order), it lands there,
gliding one way only; Escape, and it glides back where it was. Build first (npm run build), then: uv run python tests/test_drag.py"""
from playwright.sync_api import expect
from app import app, ROOT

LANDING = """() => { window.ys = []; const t0 = performance.now(); const tick = () => {
  const row = [...document.querySelectorAll('[data-row]:not(.corecat-lifted)')].find((x) => x.textContent.includes('Attention'))
  const copy = document.querySelector('.corecat-lifted')
  window.ys.push([Math.round((copy ?? row).getBoundingClientRect().top), Number(getComputedStyle(copy ?? row).opacity)])
  if (performance.now() - t0 < 700) requestAnimationFrame(tick) }; requestAnimationFrame(tick) }"""

with app() as a:
    page, items = a.use('page items')
    a.take(str(ROOT / 'tests/files/refs.bib')); expect(items).to_have_count(3)
    page.keyboard.press('Escape'); items.nth(2).click(); page.wait_for_timeout(500)  # (only the last picked: the first is dragged without being picked first; not taken for a double click)
    first, last = items.first.bounding_box(), items.nth(2).bounding_box()
    lift = lambda: (page.mouse.move(first['x'] + 200, first['y'] + 10), page.mouse.down(), page.mouse.move(first['x'] + 220, first['y'] + 40, steps=6))

    # carried: its place empty, a see-through copy with the pointer
    lift(); page.wait_for_timeout(250)
    assert page.locator('[data-row]').first.evaluate('e => getComputedStyle(e).visibility') == 'hidden'
    copy = page.locator('.corecat-lifted'); expect(copy).to_have_count(1); assert float(copy.evaluate('e => getComputedStyle(e).opacity')) < 1
    # (Escape: back where it was, the order as it was)
    page.keyboard.press('Escape'); expect(copy).to_have_count(0); page.mouse.up()
    assert page.locator('[data-row]').first.evaluate('e => getComputedStyle(e).visibility') == 'visible'
    assert a.titles()[0].startswith('Attention'), a.titles()

    # dropped below the last: there, gliding into its place one way only (nothing jumps as the copy gives way to the row)
    page.wait_for_timeout(400); lift(); page.mouse.move(last['x'] + 200, last['y'] + last['height'] - 3, steps=10); page.wait_for_timeout(200)
    page.evaluate(LANDING); page.mouse.up(); page.wait_for_timeout(800)
    seen = page.evaluate('window.ys'); ys = [y for y, _ in seen]; steps = [b - a_ for a_, b in zip(ys, ys[1:])]
    assert all(d <= 0 for d in steps) or all(d >= 0 for d in steps), ys
    # (and see-through no more, little by little as it lands: no jump to opaque)
    ops = [o for _, o in seen]; assert ops[0] < 0.8 and ops[-1] == 1 and all(b >= a_ - 0.01 for a_, b in zip(ops, ops[1:])), ops
    assert any(0.65 < o < 0.95 for o in ops), ops
    assert a.titles()[-1].startswith('Attention'), a.titles()
