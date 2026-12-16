"""A library of many references (600): only those near sight have anything in them in the page, and all that's done with rows goes on with those
that don't: a box drawn past the edge, picked over a long way, moved by keys, dragged and dropped far away, gone to the trash and back.
Build first (npm run build), then: uv run python tests/test_long.py [folder for screenshots]"""
import pathlib, re, tempfile
from playwright.sync_api import expect
from app import app

N = 600
tmp = tempfile.TemporaryDirectory(); bib = pathlib.Path(tmp.name, 'many.bib')
title = lambda k: f'Reference number {k:03} on things that matter' + (' and on a good many others that take a title on to a second line' if k % 7 == 3 else '')
bib.write_text('\n'.join(f'@article{{k{k},title={{{title(k)}}},author={{Doe, Jane and Roe, Richard}},journal={{Journal of Things}},year={{{1990 + k % 35}}}}}' for k in range(N)))
ROWS = """() => { const v = document.querySelector('[data-list-area] [data-scroller]'), r = v.getBoundingClientRect(), rows = [...document.querySelectorAll('[data-row]:not(.corecat-lifted)')]
  return { top: v.scrollTop, high: v.scrollHeight, full: document.querySelectorAll('[data-long-row=near]').length, nodes: document.querySelectorAll('[data-list-area] *').length,
    on: rows.flatMap((x, k) => x.querySelector('[aria-selected=true]') || x.getAttribute('aria-selected') === 'true' ? [k] : []),
    seen: rows.flatMap((x, k) => { const b = x.getBoundingClientRect(); return b.bottom > r.top + 1 && b.top < r.bottom - 1 ? [[k, Math.round(b.top), x.dataset.longRow]] : [] }) } }"""

def start(a):
    # (one the mouse rests on is looked up: nobody has it)
    a.ctx.route(re.compile(r'https://api\.semanticscholar\.org/.*'), lambda r: r.fulfill(status=404, headers={'access-control-allow-origin': '*'}, json={}))
    a.take(str(bib)); expect(a.items).to_have_count(N, timeout=30_000); expect(a.page.locator('[data-sonner-toast]')).to_have_count(0, timeout=20_000); a.page.keyboard.press('Escape'); a.page.wait_for_timeout(400)
def scroll(page, to): page.evaluate("(y) => { document.querySelector('[data-list-area] [data-scroller]').scrollTop = y }", to); page.wait_for_timeout(250)

with app() as a:
    page, details = a.page, a.details; start(a); now = lambda: page.evaluate(ROWS); first = page.locator('[data-row]').first.get_attribute('data-row')
    count = lambda: len(now()['on'])
    was = now(); assert was['full'] < 100 and was['nodes'] < 6000, was; assert all(s[2] == 'near' for s in was['seen'])
    page.evaluate("document.querySelector('[role=listbox]').focus()")

    # keys: End, Home, pages, Shift over all of it; what's picked is in sight, with all that's in it
    def at(k): s = now(); assert s['on'] == [k], (k, s['on'][:5]); assert (k, 'near') in [(x[0], x[2]) for x in s['seen']], (k, s['seen'])
    page.keyboard.press('Home'); at(0); page.keyboard.press('End'); at(N - 1); page.keyboard.press('PageUp'); at(N - 11); page.keyboard.press('ArrowUp'); at(N - 12); page.keyboard.press('Home'); at(0)
    page.keyboard.press('PageDown'); at(10); page.keyboard.press('Shift+End'); assert now()['on'] == list(range(10, N)); page.keyboard.press('Shift+Home'); assert now()['on'] == list(range(11))
    page.keyboard.press('Control+a'); assert count() == N; page.keyboard.press('Escape'); assert count() == 0

    # picked by a click, scrolled far away and back: still picked, its details still there; Shift+click from it
    page.locator('[data-item]').nth(3).click(); expect(details).to_be_visible(); page.wait_for_timeout(400); scroll(page, 9000); assert now()['on'] == [3]; expect(details).to_be_visible()
    far = now()['seen'][5][0]; page.locator('[data-item]').nth(far).click(modifiers=['Shift']); assert now()['on'] == list(range(3, far + 1)); page.wait_for_timeout(300)
    page.locator('[data-item]').nth(far).click(); keep = now()['top']; page.keyboard.press('Escape'); page.wait_for_timeout(500); assert abs(now()['top'] - keep) < 2, (keep, now()['top'])  # (opened, closed: where it was in the list)

    # a box drawn past the foot: the list scrolls along, and those that have left sight are picked as well
    scroll(page, 0); page.keyboard.press('Escape'); area = page.locator('[data-list-area]').bounding_box(); b = page.locator('[data-number]').nth(2).bounding_box()
    page.mouse.move(b['x'] + 5, b['y'] + 8); page.mouse.down(); page.mouse.move(b['x'] + 300, area['y'] + area['height'] - 4, steps=8); page.wait_for_timeout(2500)
    s = now(); assert s['top'] > 400, s['top']; assert s['on'][0] == 2 and s['on'] == list(range(2, s['on'][-1] + 1)) and s['on'][-1] >= s['seen'][-2][0] - 1, (s['on'][:3], s['on'][-3:], s['seen'][-1]); expect(details).to_have_count(0)
    a.shot('long-box'); page.mouse.up(); page.wait_for_timeout(300); u = now()['on']; assert u[0] == 2 and len(u) >= len(s['on']), (len(u), len(s['on'])); page.keyboard.press('Escape'); page.wait_for_timeout(200)

    # two picked far apart, dragged by one of them, the other out of sight: both dropped far from where they were
    scroll(page, 0); page.locator('[data-item]').nth(1).click(); scroll(page, 6000); k = now()['seen'][6][0]; moved = [page.locator('[data-row]').nth(x).get_attribute('data-row') for x in (1, k)]
    page.locator('[data-item]').nth(k).click(modifiers=['Control']); assert now()['on'] == [1, k]; scroll(page, now()['top'])
    b = page.locator('[data-item]').nth(k).bounding_box(); page.mouse.move(b['x'] + 200, b['y'] + 10); page.mouse.down(); page.mouse.move(b['x'] + 215, b['y'] + 40, steps=6)
    page.mouse.move(b['x'] + 215, area['y'] + area['height'] - 6, steps=6); page.wait_for_timeout(1500); s = now(); assert s['top'] > 6200, s['top']
    page.mouse.move(b['x'] + 215, area['y'] + area['height'] / 2, steps=6); page.wait_for_timeout(300); a.shot('long-drag'); page.mouse.up(); page.wait_for_timeout(900)
    order = page.evaluate("[...document.querySelectorAll('[data-row]')].map((x) => x.dataset.row)"); at_ = [order.index(x) for x in moved]; assert at_[1] == at_[0] + 1 and at_[0] > k + 10 and len(order) == N, at_
    s = now(); assert at_[0] in [x[0] for x in s['seen']], (at_, s['seen']); page.keyboard.press('Control+z'); page.wait_for_timeout(600)
    assert page.evaluate("[...document.querySelectorAll('[data-row]')].map((x) => x.dataset.row)")[1] == moved[0]

    # one in sight to the trash, and back: the others close up and open again, the list staying where it is
    page.keyboard.press('Escape'); scroll(page, 5000); s = now(); k = s['seen'][8][0]; above = s['seen'][3]
    page.locator('[data-item]').nth(k).click(); page.keyboard.press('Delete'); expect(a.items).to_have_count(N - 1); page.wait_for_timeout(600); t = now(); assert abs(dict((x[0], x[1]) for x in t['seen'])[above[0]] - above[1]) < 3, (above, t['seen'][:5])
    page.keyboard.press('Control+z'); expect(a.items).to_have_count(N); page.wait_for_timeout(600); t = now(); assert abs(dict((x[0], x[1]) for x in t['seen'])[above[0]] - above[1]) < 3, (above, t['seen'][:5])
    # many to the trash, most out of sight
    page.keyboard.press('Control+a'); page.locator('[data-item]').nth(k).click(modifiers=['Control']); assert count() == N - 1; page.keyboard.press('Delete'); expect(a.items).to_have_count(1); page.keyboard.press('Control+z'); expect(a.items).to_have_count(N)
    page.keyboard.press('Escape')
    # searched for: one far down; sorted the other way: the last first
    page.keyboard.press('Control+f'); page.keyboard.type('number 555'); expect(a.items).to_have_count(1); expect(a.items.first).to_contain_text('555'); page.keyboard.press('Escape'); expect(a.items).to_have_count(N)
    scroll(page, 0); page.locator('[data-col=num] button').click(); page.wait_for_timeout(600); assert page.locator('[data-row]').last.get_attribute('data-row') == first; s = now(); assert s['full'] < 100 and all(x[2] == 'near' for x in s['seen']), s
    # each row an option, with its name, though nothing is in it
    o = page.locator('[data-long-row=far]').last; assert o.get_attribute('role') == 'option' and 'Reference number' in o.get_attribute('aria-label'); assert page.get_by_role('option').count() == N

# a phone: rows of one title line or two; turned while far down; one opened and left
with app(viewport={'width': 360, 'height': 780}, is_mobile=True, has_touch=True) as a:
    page = a.page; start(a); now = lambda: page.evaluate(ROWS)
    if page.locator('#picked-close').count(): page.locator('#picked-close').tap()
    page.wait_for_timeout(300); assert now()['full'] < 100
    for y in (12000, 11000, 10000, 9000): scroll(page, y)
    s = now(); mid = s['seen'][0][0]; assert all(x[2] == 'near' for x in s['seen'])
    page.set_viewport_size({'width': 780, 'height': 360}); page.wait_for_timeout(600); t = now(); assert all(x[2] == 'near' for x in t['seen']); print('turned: first in sight', mid, '->', t['seen'][0][0]); assert abs(t['seen'][0][0] - mid) <= 3, (mid, t['seen'])
    page.set_viewport_size({'width': 360, 'height': 780}); page.wait_for_timeout(600); u = now(); print('and back', u['seen'][0][0]); assert abs(u['seen'][0][0] - mid) <= 4, (mid, u['seen'])
    # scrolled up little by little through rows not seen yet: what's in sight goes down by as much, no more
    for _ in range(12):
        s = now(); page.evaluate("document.querySelector('[data-list-area] [data-scroller]').scrollTop -= 300"); page.wait_for_timeout(120); t = {x[0]: x[1] for x in now()['seen']}
        both = [(x[0], t[x[0]] - x[1]) for x in s['seen'] if x[0] in t]; assert both and all(abs(d - 300) < 3 for _, d in both), both
    k = now()['seen'][4][0]; top = now()['top']; page.locator('[data-item]').nth(k).tap(position={'x': 100, 'y': 15}); expect(a.details).to_be_visible(); page.wait_for_timeout(300)
    page.get_by_role('button', name='뒤로', exact=True).first.tap(); expect(a.details).to_have_count(0); assert abs(now()['top'] - top) < 2
tmp.cleanup()
