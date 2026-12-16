"""The arrow keys in the list: they move the pick, and the list scrolls only as far as the one picked needs, never bouncing; only at the
first or the last, a key that would go past it bounces the list off that end (the user's fourth round). Build first (npm run build),
then: uv run python tests/test_keys.py"""
from playwright.sync_api import expect
from app import app, FILES

with app(viewport={'width': 1200, 'height': 520}) as a:
    page, items = a.use('page items')
    a.take(str(FILES / 'library.bibcat.json')); expect(items).to_have_count(19); page.wait_for_timeout(6000)
    # (how far the list's been pulled from where it is, sampled each frame for a while: a bounce moves it, a plain scroll doesn't)
    pulled = """(ms) => new Promise((done) => {
      let e = document.querySelector('[data-item]'); while (e && !(e.scrollHeight > e.clientHeight + 2 && getComputedStyle(e).overflowY !== 'visible')) e = e.parentElement
      const moves = e.firstElementChild, seen = new Set(), end = performance.now() + ms
      const look = () => { seen.add(e.style.translate || ''); seen.add(moves.style.translate || ''); for (const x of e.querySelectorAll('*')) if (x.style && x.style.translate) seen.add('in ' + x.style.translate); performance.now() < end ? requestAnimationFrame(look) : done([...seen].filter(Boolean)) }
      look() })"""
    top = lambda: page.evaluate("(() => { let e = document.querySelector('[data-item]'); while (e && !(e.scrollHeight > e.clientHeight + 2 && getComputedStyle(e).overflowY !== 'visible')) e = e.parentElement; return e.scrollTop })()")
    items.nth(2).click(); page.wait_for_timeout(300)
    for k in range(12):  # (down through the list: scrolled as the pick goes out of sight, nothing pulled)
        page.keyboard.press('ArrowDown'); moved = page.evaluate(pulled, 250); assert not moved, (k, moved)
    assert top() > 0 and page.locator('[data-item][aria-selected=true]').count() == 1
    for k in range(6):
        page.keyboard.press('ArrowUp'); moved = page.evaluate(pulled, 250); assert not moved, ('up', k, moved)
    page.keyboard.press('End'); page.wait_for_timeout(600); assert not page.evaluate(pulled, 200)
    expect(items.nth(18)).to_have_attribute('aria-selected', 'true')
    page.keyboard.press('ArrowDown'); assert page.evaluate(pulled, 400), 'no bounce at the end'  # (past the last: it bounces)
    expect(items.nth(18)).to_have_attribute('aria-selected', 'true')
    page.keyboard.press('Home'); page.wait_for_timeout(600); page.keyboard.press('ArrowUp'); assert page.evaluate(pulled, 400), 'no bounce at the top'
    # a row hovered, then picked: its colour comes in, rather than all at once (the list's easing of its columns doesn't take that off)
    page.mouse.move(600, 5); page.keyboard.press('Home'); page.wait_for_timeout(500)
    shades = """([n, ms]) => new Promise((done) => { const e = document.querySelectorAll('[data-item]')[n], seen = [], end = performance.now() + ms
      const look = () => { const c = getComputedStyle(e).backgroundColor; if (seen.at(-1) !== c) seen.push(c); performance.now() < end ? requestAnimationFrame(look) : done(seen) }; look() })"""
    row = items.nth(4); b = row.bounding_box(); page.mouse.move(b['x'] + 300, b['y'] + 10); came = page.evaluate(shades, [4, 350]); assert len(came) >= 3, ('hover', came)
    page.mouse.down(); page.mouse.up(); came = page.evaluate(shades, [4, 350]); assert len(came) >= 3, ('picked', came)
    page.keyboard.press('ArrowDown'); gone = page.evaluate(shades, [4, 350]); assert len(gone) >= 3, ('let go', gone)
