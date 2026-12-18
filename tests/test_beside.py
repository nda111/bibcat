"""The details' panel and the list's columns (fitted to what's in them) move as one, opening and shutting: at each frame the columns are as far on
their way as the panel is, and nothing moves once it's there; with a few references and with 600.
Build first (npm run build), then: uv run python tests/test_beside.py"""
from playwright.sync_api import expect
from app import app

WATCH = '''(press) => new Promise((done) => {
  const panel = document.querySelector('aside[aria-label="세부 정보"], aside[aria-label="상세 정보"]') ?? [...document.querySelectorAll('aside')].at(-1), last = [...document.querySelectorAll('[data-columns] [data-col]')].filter((x) => x.closest('[data-columns]').classList.contains('h-8')).at(-1), seen = []
  const cell = document.querySelector('[data-item] [data-cell]:last-child'), t0 = performance.now(), look = () => { seen.push([performance.now() - t0, panel.getBoundingClientRect().width, last.getBoundingClientRect().right, cell.getBoundingClientRect().right]); if (performance.now() - t0 < 900) requestAnimationFrame(look); else done(seen) }
  requestAnimationFrame(look); if (press) document.querySelector('[data-item] [data-cell=title]').dispatchEvent(new PointerEvent('click', { bubbles: true })); })'''
def bib(n): return '\n'.join(f'@article{{k{k}, title={{Counting Whiskers in Room {k} by Lamplight and by Day}}, author={{Wren, Iris and Kol, Dev and Vale, Oren}}, year={{2021}}, journal={{Annals of Feline Measurement and Practice}}}}' for k in range(n))
for n in (8, 600):
    with app() as a:
        page, items, details = a.use('page items details')
        a.take([{'name': 'x.bib', 'mimeType': 'text/plain', 'buffer': bib(n).encode()}]); expect(items.first).to_be_visible(timeout=30_000); page.keyboard.press('Escape'); expect(details).to_have_count(0)
        page.get_by_role('button', name='열 너비 자동 맞춤').click(); page.wait_for_timeout(900)
        for way in ('open', 'shut', 'open again'):
            page.evaluate('() => { window.seen = null }'); page.evaluate(f'() => {{ window.going = ({WATCH})(false).then((s) => {{ window.seen = s }}) }}')
            items.first.click() if way != 'shut' else page.keyboard.press('Escape')
            page.wait_for_function('() => window.seen'); seen = page.evaluate('() => window.seen')
            (_, p0, c0, r0), (_, p1, c1, r1) = seen[0], seen[-1]; assert max(abs((r - r0) - (c - c0)) for _, _, c, r in seen) < 2, 'a row is elsewhere than its heading'; assert abs(p1 - p0) > 200 and abs(c1 - c0) > 200, (seen[0], seen[-1])
            moving = [(t, (p - p0) / (p1 - p0), (c - c0) / (c1 - c0)) for t, p, c, _ in seen]
            begin = lambda k: next(m[0] for m in moving if m[k] > 0.01); end = lambda k: next(m[0] for m in moving if m[k] > 0.99)
            apart, gaps = max(abs(p - c) for _, p, c in moving), [b[0] - a_[0] for a_, b in zip(moving, moving[1:]) if 0 < b[1] < 1]
            print(f'{n} {way}: starts {begin(1):.0f}/{begin(2):.0f} ms, ends {end(1):.0f}/{end(2):.0f} ms, at most {apart:.0%} apart, longest frame {max(gaps, default=0):.0f} ms, {len(gaps)} frames', flush=True)
            assert abs(begin(1) - begin(2)) < 40 and abs(end(1) - end(2)) < 50 and apart < 0.25, moving
        # their own widths, more than there's room for beside the panel: the head ends where the list does, and what runs on is under its buttons
        page.get_by_role('button', name='열 너비 자동 맞춤').click(); page.wait_for_timeout(900)
        over = page.evaluate('''() => { const head = document.querySelector('[data-columns].h-8'), b = head.getBoundingClientRect(), end = head.querySelector('[data-columns-end]').getBoundingClientRect(), y = b.top + b.height / 2
          return [...head.querySelectorAll('[data-resize], [data-col] button')].map((x) => { const r = x.getBoundingClientRect(), at = r.left + r.width / 2; return { at, past: at > end.left, shown: x.contains(document.elementFromPoint(at, y)) } }) }''')
        assert any(x['past'] for x in over) and not any(x['shown'] for x in over if x['past']), over
        for name in ('열 너비 자동 맞춤', '열'): expect(page.get_by_role('button', name=name, exact=True).first).to_be_visible()
        a.shot(f'beside-head-{n}')
print('all passed')
