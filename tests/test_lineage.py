"""Related works drawn: around a paper, the few that matter most as cards, "By time" (what it builds on to its left, what followed to its right, a
line for each step of the way) and "By topic" (the same cards in named groups), each gliding from one to the other. A card picked: its citations,
what it is, and put in the middle, added, or shown; a step back. A collection: how its papers cite each other, asked for together. On a phone, time
goes down the page. The answers are the test's own (openalex.py).
Build first (npm run build), then: uv run python tests/test_lineage.py"""
import re
from playwright.sync_api import expect
from app import app
from openalex import BIB, OpenAlex

boxes = lambda d: {c['id']: c for c in d.locator('[data-card]:not([data-out])').evaluate_all("(all) => all.map((e) => { const r = e.getBoundingClientRect(); return { id: e.dataset.card, x: r.x, y: r.y, r: r.right, b: r.bottom, mid: 'middle' in e.dataset } })")}
def apart(all_):
    all_ = list(all_.values())
    for i, a in enumerate(all_):
        for b in all_[i + 1:]: assert a['r'] <= b['x'] + 1 or b['r'] <= a['x'] + 1 or a['b'] <= b['y'] + 1 or b['b'] <= a['y'] + 1, (a, b)

with app() as a:
    page, net, d = a.page, OpenAlex(a.ctx), a.page.locator('[data-related]'); a.take([{'name': 'r.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(a.items).to_have_count(6)
    card, ready = lambda n: d.locator(f'[data-card=W{n}]'), lambda: (expect(d.locator('[data-ready]')).to_be_visible(timeout=15_000), page.mouse.move(5, 5), page.wait_for_timeout(900))
    a.items.filter(has_text='Deep Residual').click(); page.locator('[data-open-related]').click(); expect(page.locator('[data-related] [data-work]').first).to_be_visible(); n = len(net.asked)
    d.locator('[data-to=time]').click(); ready(); a.shot('lineage-time'); assert len(net.asked) == n, net.asked[n:]  # (what the lists have)
    # (opened as a drawing, the last way looked: asked once for both the drawing and the list behind it)
    page.keyboard.press('Escape'); expect(d).to_have_count(0); a.items.filter(has_text='An old one').click(); page.wait_for_timeout(300); n = len(net.asked); page.locator('[data-open-related]').last.click(); expect(d.locator('[data-ready]')).to_be_visible(timeout=15_000); page.wait_for_timeout(600); assert len(net.asked) == n + 3 and len(set(net.asked[n:])) == 3, net.asked[n:]
    page.keyboard.press('Escape'); expect(d).to_have_count(0); a.items.filter(has_text='Deep Residual').click(); page.wait_for_timeout(300); page.locator('[data-open-related]').last.click(); ready()
    # in the window, five columns: the three it cites in two to its left, itself, two columns of what followed to its right; none over another, years above
    at = boxes(d); opening = len(at); assert 9 <= opening <= 13 and [k for k, c in at.items() if c['mid']] == ['W1']; apart(at)
    assert all(at[k]['r'] < at['W1']['x'] for k in ('W10', 'W11', 'W12')) and all(c['x'] > at['W1']['r'] for k, c in at.items() if k not in ('W1', 'W10', 'W11', 'W12')), at
    assert at['W100']['x'] < at['W101']['x'], at; heads = [h.get_attribute('data-text') for h in d.locator('[data-head]').all()]; assert '2016' in heads and heads == sorted(heads), heads
    # (only the steps: 2 cites 1, 0 and the paper: the line to 1 is all that's drawn of it)
    drawn = d.locator('[data-step]').count(); assert drawn < d.locator('[data-card]').count() + 4, drawn
    # the window over the years: one column of what it cites (no more past), then itself, then three of what followed; > a state on, < back
    expect(d.locator('[data-end=past]')).to_have_count(0); expect(d.locator('[data-head]')).to_have_count(5); n = len(net.asked); first = [h.get_attribute('data-text') for h in d.locator('[data-head]').all()]
    d.locator('[data-end=future]').click(); page.wait_for_timeout(1200); at = boxes(d); apart(at); assert 'W1' in at and not any(k in at for k in ('W10', 'W11', 'W12')), at; assert len(net.asked) == n
    assert d.locator('[data-head]').first.locator('.tabular-nums').count() >= 4; a.shot('lineage-later'); d.locator('[data-end=future]').click(); page.wait_for_timeout(1200); assert 'W1' not in boxes(d)
    d.locator('[data-end=past]').click(); page.wait_for_timeout(900); d.locator('[data-end=past]').click(); page.wait_for_timeout(1200); assert [h.get_attribute('data-text') for h in d.locator('[data-head]').all()] == first
    at = boxes(d); assert all(at[k]['r'] < at['W1']['x'] for k in ('W10', 'W11', 'W12')), at
    # picked: all its citations among these, and what it is
    card(101).click(); page.mouse.move(5, 5); expect(d.locator('[data-why]')).to_contain_text('3편을 인용'); assert d.locator('[data-cites]').count() >= 3; expect(card(12)).to_have_css('opacity', '0.4')
    # by topic: the same cards, gliding (seen on their way), named or "others", said to be automatic; what's picked stays so
    before = boxes(d); d.locator('[data-to=topic]').evaluate('(e) => e.click()'); page.wait_for_timeout(160); way = boxes(d); page.wait_for_timeout(900); after = boxes(d); a.shot('lineage-topic')
    both = set(after) & set(before) & set(way); assert len(both) >= 6 and len(after) == 11, (before, after); moved = [k for k in both if abs(after[k]['x'] - before[k]['x']) > 60]; apart(after)
    assert moved and any(min(before[k]['x'], after[k]['x']) + 5 < way[k]['x'] < max(before[k]['x'], after[k]['x']) - 5 for k in moved), (before, way, after)
    expect(card(101)).to_have_attribute('aria-pressed', 'true'); assert sum(int(re.search(r'(\d+)$', h)[1]) for h in d.locator('[data-head]').all_inner_texts()) == 11
    page.keyboard.press('Escape'); expect(d.locator('[data-picked]')).to_have_count(0); expect(d).to_be_visible(); expect(d.locator('[data-how]')).to_contain_text('자동으로')
    # more of them, and fewer
    d.get_by_role('button', name='더 많이 보기').click(); expect(d.locator('[data-card]')).to_have_count(21); page.wait_for_timeout(900); apart(boxes(d)); d.locator('[data-to=time]').click(); page.wait_for_timeout(900); apart(boxes(d)); d.get_by_role('button', name='적게 보기').click(); expect(d.locator('[data-card]:not([data-out])')).to_have_count(opening)
    # another in the middle: those in both glide, and back
    page.wait_for_timeout(700); card(10).click(); d.get_by_role('button', name='가운데에 놓기').click(); expect(d.locator('[data-middle]')).to_have_attribute('data-card', 'W10', timeout=15_000); expect(d.locator('[data-slot=dialog-title]').first).to_contain_text('An old one, cited most')
    d.get_by_role('button', name='뒤로').click(); expect(d.locator('[data-middle]')).to_have_attribute('data-card', 'W1'); expect(d.get_by_role('button', name='뒤로')).to_have_count(0)
    # added from here; one in the library shown there
    ready(); card(100).click(); d.locator('[data-picked]').get_by_role('button', name='추가…').click(); page.keyboard.press('Enter'); expect(d.locator('[data-picked]').get_by_role('button', name='라이브러리에 있음')).to_be_visible(); expect(a.items).to_have_count(7)
    card(10).click(); d.locator('[data-picked]').get_by_role('button', name='라이브러리에 있음').click(); expect(d).to_have_count(0); expect(a.details.locator('[data-field=title]')).to_have_value('An old one, cited most')
    # the field round it: three questions more, the strands as lanes, named, with their colours; only the trunk drawn; none over another; the same papers glide in
    a.items.filter(has_text='Deep Residual').click(); page.wait_for_timeout(300); page.locator('[data-open-related]').last.click(); ready(); n = len(net.asked); d.locator('[data-to=field]').click(); expect(d.locator('[data-view=field][data-ready]')).to_be_visible(timeout=20_000); page.wait_for_timeout(1200); a.shot('lineage-field')
    asked = net.asked[n:]; assert len(asked) <= 3 and all(x.startswith('/works?openalex:') or x.startswith('/works?cites:') for x in asked), asked
    at = boxes(d); apart(at); assert 'W1' in at and d.locator('[data-lane]').count() >= 1 and d.locator('[data-lane-name]').count() == d.locator('[data-lane]').count(), at
    assert d.locator('[data-step]').count() < len(at) + d.locator('[data-lane]').count(); expect(d.locator('[data-how]')).to_contain_text('자동으로')
    card(102).click(); expect(d.locator('[data-picked]')).to_be_visible(); page.keyboard.press('Escape'); expect(d.locator('[data-picked]')).to_have_count(0)
    page.keyboard.press('Escape'); expect(d).to_have_count(0)
    # a narrower window: fewer columns, still none over another
    page.set_viewport_size({'width': 860, 'height': 700}); a.items.filter(has_text='Deep Residual').click(); page.locator('[data-open-related]').last.click(); d.locator('[data-to=time]').click(); ready(); apart(boxes(d)); page.keyboard.press('Escape'); expect(d).to_have_count(0); page.set_viewport_size({'width': 1400, 'height': 860})
    # cited before it came out, as a preprint: each stays in the column of its year, the line goes back, dashed, and that's said
    a.items.filter(has_text='cites an edition of each').click(); page.locator('[data-open-related]').last.click(); ready(); at = boxes(d); assert at['W20']['x'] <= at['W61']['x'] < at['W21']['x'] <= at['W60']['x'] and at['W20']['x'] < at['W60']['x'], at
    assert d.locator('[data-step][stroke-dasharray]').count() >= 1 and '점선' in d.locator('[data-how]').inner_text(); page.keyboard.press('Escape'); expect(d).to_have_count(0)
    # a collection: no Field
    # the library's own: asked for together, by their DOIs; those not tied to others, or with no DOI, said to be left out
    n = len(net.asked); page.locator('main header').get_by_role('button', name='더 보기').last.click(); page.get_by_role('menuitem', name='인용 관계 보기').click(); ready(); a.shot('lineage-library'); expect(d.locator('[data-to=field]')).to_have_count(0)
    assert set(boxes(d)) == {'W1', 'W10', 'W100'} and not d.locator('[data-middle]').count(), boxes(d); assert len(net.asked) == n + 1 and net.asked[n].startswith('/works?doi:'), net.asked[n:]
    expect(d.locator('[data-how]')).to_contain_text('4편은 뺐습니다'); page.keyboard.press('Escape'); expect(d).to_have_count(0)

with app(viewport={'width': 390, 'height': 800}, has_touch=True, is_mobile=True) as a:
    page, net, d = a.page, OpenAlex(a.ctx), a.page.locator('[data-related]'); a.take([{'name': 'r.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(a.items).to_have_count(6)
    a.items.filter(has_text='Deep Residual').tap(); page.wait_for_timeout(400); page.locator('[data-open-related]').tap(); d.locator('[data-to=time]').tap(); expect(d.locator('[data-ready]')).to_be_visible(timeout=15_000); page.wait_for_timeout(900); a.shot('lineage-phone')
    at = boxes(d); apart(at); assert len({round(c['x']) for c in at.values()}) == 1 and at['W10']['y'] < at['W11']['y'] < at['W1']['y'] < at['W100']['y'] < at['W102']['y'] and max(c['r'] for c in at.values()) <= 390
    d.locator('[data-card=W10]').tap(); expect(d.locator('[data-why]')).to_be_visible(); d.get_by_role('button', name='가운데에 놓기').tap(); expect(d.locator('[data-middle]')).to_have_attribute('data-card', 'W10', timeout=15_000)
    page.wait_for_timeout(400); page.go_back(); expect(d.locator('[data-middle]')).to_have_attribute('data-card', 'W1'); page.wait_for_timeout(400); page.go_back(); expect(d).to_have_count(0); expect(a.details).to_be_visible()
