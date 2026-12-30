"""Related works, in a window of their own, as lists: what a paper builds on and what followed it, from OpenAlex (its answers made here, in its form; nothing
is asked of the real one). Nothing asked before it's opened, then the paper's DOI and no more; both lists with their counts, sorted, a page at a
time; those in the library marked, others added, one or several, where the person says (the library, collections, a new one), all one step to undo; each of the year it first came out at a conference or in a journal; gone into and back, each list as it was left; kept, so not asked again after a
reload. Another paper's references mixed in: only those Semantic Scholar has too. Too many asked, unknown, no DOI or title, offline: said, each in
its words. On a phone, the system's Back takes one step.
Build first (npm run build), then: uv run python tests/test_related.py"""
import re
from playwright.sync_api import expect
from app import app
from openalex import BIB, OpenAlex

def parts(page):
    rel = page.locator('[data-related]'); top = rel.locator('[data-paper=here]')
    return rel, top, (lambda: top.locator('[data-work]:visible')), (lambda w: top.locator(f'[data-which={w}]'))
def titles(works): return [w.locator('[data-into] span').first.inner_text() for w in works().all()]


with app() as a:
    page, net = a.page, OpenAlex(a.ctx); a.take([{'name': 'r.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(a.items).to_have_count(6)
    rel, top, works, tab = parts(page); head = rel.locator('[data-slot=dialog-title]').first; mine = lambda text: a.items.filter(has_text=text); opened = page.locator('[data-open-related]')
    def shut():
        if rel.count(): rel.get_by_role('button', name=re.compile('^(Close|닫기)$')).first.click(); expect(rel).to_have_count(0)
    def open_(text): shut(); mine(text).first.click(); expect(a.details).to_be_visible(); page.wait_for_timeout(350); opened.last.click(); expect(rel).to_be_visible()

    # nothing is asked till it's opened; then the DOI, and its number there
    mine('Deep Residual').click(); page.wait_for_timeout(600); assert not net.asked; opened.click(); expect(works()).to_have_count(3)
    expect(tab('refs').locator('[data-count]')).to_have_text('3'); expect(tab('cites').locator('[data-count]')).to_have_text('120')
    assert sorted(net.asked) == ['/works/doi:10.1109/cvpr.2016.90', '/works?cited_by:W1&cited_by_count:desc&1', '/works?cites:W1&cited_by_count:desc&1'] and not net.semantic, net.asked
    # (most cited first; titles as text; a university's archive, named twice, once)
    assert titles(works) == ['An old one, cited most', 'Attention is all you need & more', 'A third that it cites, with no DOI']; a.shot('related')
    # sorted by year: all of them here, so nothing's asked
    n = len(net.asked); top.get_by_role('button', name='순서').click(); page.get_by_role('menuitemradio', name='최신순').or_(page.get_by_role('option', name='최신순')).click()
    page.wait_for_timeout(500); assert titles(works) == ['A third that it cites, with no DOI', 'Attention is all you need & more', 'An old one, cited most'] and net.asked[n:] == ['/works?cites:W1&publication_date:desc&1'], net.asked[n:]
    top.get_by_role('button', name='순서').click(); page.get_by_role('menuitemradio', name='많이 인용된 순').or_(page.get_by_role('option', name='많이 인용된 순')).click(); page.wait_for_timeout(400); assert len(net.asked) == n + 1

    # in the library: marked; another added, where the person says: asked in a popup, the library alone to begin with, Enter enough
    to = page.locator('[data-add-to]'); ok = to.locator('[data-to-ok]'); old, third = works().filter(has_text='An old one'), works().filter(has_text='A third')
    expect(old.get_by_role('button', name=re.compile('보기$'))).to_be_visible(); works().filter(has_text='Attention is').get_by_role('button', name=re.compile('^추가')).click()
    expect(to.locator('[data-to-row=""]')).to_have_attribute('aria-checked', 'true'); expect(to.locator('[data-to-row=""]')).to_be_focused(); expect(ok).to_contain_text('라이브러리에 1편 추가'); a.shot('related-add-to')
    page.keyboard.press('Escape'); expect(to).to_have_count(0); expect(rel).to_be_visible(); expect(a.items).to_have_count(6)  # (Escape: this one only)
    works().filter(has_text='Attention is').get_by_role('button', name=re.compile('^추가')).click(); page.keyboard.press('Enter'); expect(a.items).to_have_count(7); expect(to).to_have_count(0); expect(works().filter(has_text='Attention is').get_by_role('button', name=re.compile('보기$'))).to_be_visible(); expect(rel).to_be_visible()
    # a new collection, made in place: let go of, nothing's made; named, it's ticked, and made as the work is added, one step to undo
    third.get_by_role('button', name=re.compile('^추가')).click(); to.locator('[data-to-new]').click(); expect(to.locator('[data-to-name]')).to_be_focused(); page.keyboard.type('Dropped'); page.keyboard.press('Escape'); expect(to.locator('[data-to-name]')).to_have_count(0); expect(to).to_be_visible()
    for name in ('Zeta', 'Alpha'): to.locator('[data-to-new]').click(); page.keyboard.type(name); page.keyboard.press('Enter'); expect(to.get_by_role('checkbox', name=name)).to_have_attribute('aria-checked', 'true')
    assert [x.strip() for x in to.locator('[data-to-row]').all_inner_texts()] == ['라이브러리에만', 'Alpha', 'Zeta']; expect(ok).to_contain_text('컬렉션 2곳에 1편 추가'); expect(to.get_by_role('checkbox', name='Alpha')).to_be_focused()
    page.keyboard.press('ArrowDown'); page.keyboard.press('Space'); expect(ok).to_contain_text('“Alpha”에 1편 추가'); ok.click(); expect(a.items).to_have_count(8)  # (no DOI: as it's found)
    expect(to).to_have_count(0); expect(page.get_by_text('Alpha', exact=True).first).to_be_attached(); assert page.get_by_text('Zeta', exact=True).count() == 0 and page.get_by_text('Dropped').count() == 0
    page.locator('[data-sonner-toast]').get_by_role('button', name='실행 취소').first.click(); expect(a.items).to_have_count(7); assert page.get_by_text('Alpha', exact=True).count() == 0
    # the other list: as it's scrolled, the next page, each once; several picked, added at once
    tab('cites').click(); expect(works()).to_have_count(50); page.mouse.move(700, 600)
    for _ in range(60):
        page.mouse.wheel(0, 900); page.wait_for_timeout(350 if _ % 6 == 5 else 50)  # (a hand rests now and then)
        if works().count() == 120: break
    expect(works()).to_have_count(120); assert len({w.get_attribute('data-work') for w in works().all()}) == 120 and len([x for x in net.asked if x.startswith('/works?cites:W1&cited')]) == 3
    up = lambda: (top.locator('[data-scroller]:visible').last.evaluate('(e) => { e.scrollTop = 0 }'), page.wait_for_timeout(300)); up()
    for k in (0, 1, 3): top.locator(f'[data-work=W{100 + k}]').get_by_role('checkbox').click()
    # (one there already with them: said, not made twice, only put in the collection; the last choice ticked the next time)
    a.shot('related-picked'); tab('refs').click(); old.get_by_role('checkbox').click(); tab('cites').click(); bar = top.locator('[data-add-picked]'); expect(bar).to_contain_text('4편 고름'); bar.get_by_role('button', name='추가…').click()
    expect(to.locator('[data-to-there]')).to_have_count(0); expect(ok).to_contain_text('라이브러리에 3편 추가'); to.locator('[data-to-new]').click(); page.keyboard.type('Followers'); page.keyboard.press('Enter'); expect(to.locator('[data-to-there]')).to_contain_text('1편은 이미'); expect(ok).to_contain_text('“Followers”에 4편 추가'); page.keyboard.press('Enter')
    # (the one there: asked about, merged to begin with)
    same = page.locator('[data-same]'); expect(same.locator('[data-same-row]')).to_have_count(1); same.locator('[data-same-go]').click(); expect(same).to_have_count(0)
    expect(a.items).to_have_count(10); expect(bar).to_have_count(0); assert mine('Follower number').count() == 3 and 'Registered' in mine('Follower number 3').inner_text()
    top.locator('[data-work=W102]').get_by_role('button', name=re.compile('^추가')).click(); expect(to.get_by_role('checkbox', name='Followers')).to_have_attribute('aria-checked', 'true'); page.keyboard.press('Escape'); expect(to).to_have_count(0)

    # gone into, by its title; one come through already: back to it; Escape a step back, the list as it was left; a letter isn't for the reference
    page.mouse.move(700, 600); page.mouse.wheel(0, 260); page.wait_for_timeout(400); at = lambda: top.locator('[data-scroller]:visible').last.evaluate('(e) => e.scrollTop'); was = at(); assert was > 100
    top.locator('[data-work=W105]').locator('[data-into]').click(); page.wait_for_timeout(500); expect(head).to_have_text('Follower number 5'); page.keyboard.press('Escape'); page.wait_for_timeout(500)
    expect(head).to_have_text('Deep Residual Learning for Image Recognition'); expect(tab('cites')).to_have_attribute('aria-selected', 'true'); assert abs(at() - was) < 2, (at(), was)
    assert 'Follower number 5' in page.evaluate('document.activeElement.innerText'); page.keyboard.press('d'); page.wait_for_timeout(200); expect(a.items).to_have_count(10)
    up(); top.locator('[data-work=W100]').locator('[data-into]').click(); expect(rel.locator('[data-path] li:not([aria-hidden])')).to_have_count(2); expect(works()).to_have_count(2)
    works().filter(has_text='Deep Residual').locator('[data-into]').click(); expect(rel.locator('[data-path]')).to_have_count(0); expect(head).to_have_text('Deep Residual Learning for Image Recognition')
    # one in the library, shown there
    tab('refs').click(); page.wait_for_timeout(300); works().filter(has_text='An old one').get_by_role('button', name=re.compile('보기$')).click(); expect(rel).to_have_count(0); expect(a.details.locator('[data-field=title]')).to_have_value('An old one, cited most')

    # kept: after a reload, opened again, nothing's asked; asked again by the person, it is
    page.reload(); expect(a.items).to_have_count(10); n = len(net.asked); open_('Deep Residual'); expect(works()).to_have_count(3); tab('cites').click(); expect(works()).to_have_count(120); assert len(net.asked) == n
    tab('refs').click(); top.get_by_role('button', name='새로 찾기').locator('visible=true').click(); expect(works()).to_have_count(3); page.wait_for_timeout(300); assert len(net.asked) == n + 3
    page.keyboard.press('Escape'); expect(rel).to_have_count(0)

    # two papers' records in one: what Semantic Scholar has too; found by its title, having no DOI
    n = len(net.asked); open_('two records in one'); expect(top.locator('[data-mixed]')).to_contain_text('20편 중 Semantic Scholar에도 있는 10편'); expect(works()).to_have_count(10); expect(tab('refs').locator('[data-count]')).to_have_text('10')
    assert net.asked[n].startswith('/works?title.search:A paper with two records in one&') and len(net.semantic) == 1 and 'DOI:10.5555%2Fmix' in net.semantic[0], (net.asked[n:], net.semantic); a.shot('related-mixed')
    # (and that one not answering: those of other fields, and from years later, left out)
    net.theirs = None; page.reload(); expect(a.items).to_have_count(10); open_('two records in one'); expect(works()).to_have_count(10); top.get_by_role('button', name='새로 찾기').locator('visible=true').click(); expect(top.locator('[data-mixed]')).to_contain_text('다른 분야이거나'); expect(works()).to_have_count(10)

    # the year, and where: the first at a conference or in a journal, not a later reprint's nor a preprint's (asked of many titles at once); added as that
    open_('cites an edition of each'); expect(works()).to_have_count(2); row = lambda t: works().filter(has_text=t); assert any('A thing of 2011 printed again' in x for x in net.looked), net.looked
    for text, year, venue in (('printed again', '2011', 'Neural Information Processing Systems'), ('First a preprint', '2014', 'ICLR')): expect(row(text).locator('[data-year]')).to_have_text(year); expect(row(text).locator('[data-venue]')).to_have_text(venue)
    count = a.items.count(); row('printed again').get_by_role('button', name=re.compile('^추가')).click(); to.locator('[data-to-row=""]').click(); ok.click(); expect(a.items).to_have_count(count + 1)
    row('printed again').get_by_role('button', name=re.compile('보기$')).click(); expect(a.details.locator('[data-field=issued]')).to_have_value('2011'); expect(a.details.locator('[data-field=container-title]')).to_have_value('Neural Information Processing Systems'); expect(a.details.locator('[data-field=DOI]')).to_have_value(''); expect(a.details.locator('[data-field=volume]')).to_have_value(''); expect(rel).to_have_count(0)

    # none known; nothing to ask by; asked too often, with when it may be again
    open_('Nobody has heard'); expect(top.locator('[data-sorry=unknown]')).to_have_text('OpenAlex에 이 논문이 없습니다.')
    n = len(net.asked); open_('Untitled'); expect(top.locator('[data-sorry=nothing]')).to_be_visible(); assert len(net.asked) == n
    net.no = 429; open_('An old one'); expect(top.locator('[data-sorry=limit]')).to_contain_text('이후에 다시 해 보세요'); a.shot('related-limit'); net.no = None
    top.get_by_role('button', name='다시 시도').click(); expect(tab('refs').locator('[data-count]')).to_have_text('0'); expect(top.get_by_text('이 논문이 인용한 것으로 알려진 논문이 없습니다.')).to_be_visible(); tab('cites').click(); expect(works()).to_have_count(1)
    a.ctx.set_offline(True); open_('Follower number 1'); expect(top.locator('[data-sorry=offline]')).to_be_visible(); a.ctx.set_offline(False); top.get_by_role('button', name='다시 시도').click(); expect(tab('refs').locator('[data-count]')).to_have_text('0')
    a.problems[:] = [p for p in a.problems if 'Failed to load resource' not in p]  # (429, and offline: the browser says so)

with app(viewport={'width': 390, 'height': 800}, has_touch=True, is_mobile=True) as a:
    page, net = a.page, OpenAlex(a.ctx); a.take([{'name': 'r.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(a.items).to_have_count(6); rel, top, works, tab = parts(page)
    a.items.filter(has_text='Deep Residual').tap(); page.wait_for_timeout(400); page.locator('[data-open-related]').tap(); expect(works()).to_have_count(3); a.shot('related-phone')
    page.wait_for_timeout(500)  # (the window open, not still growing)
    assert page.evaluate('document.documentElement.scrollWidth') <= 390
    small = [(x.inner_text(), x.bounding_box()['height']) for x in top.locator('button:visible:not([role=checkbox])').all() if x.bounding_box()['height'] < 27.5]; assert not small, small
    c = top.get_by_role('checkbox').first.bounding_box(); page.touchscreen.tap(c['x'] - 5, c['y'] - 6); expect(top.locator('[data-add-picked]')).to_be_visible(); page.touchscreen.tap(c['x'] + 8, c['y'] + 8); expect(top.locator('[data-add-picked]')).to_have_count(0)  # (pressed a little beside it, too)
    works().first.locator('[data-into]').tap(); expect(rel.locator('[data-path]')).to_be_visible(); page.wait_for_timeout(400)
    page.go_back(); expect(rel.locator('[data-path]')).to_have_count(0); expect(works()).to_have_count(3); page.wait_for_timeout(300)
    page.go_back(); expect(rel).to_have_count(0); expect(a.details).to_be_visible(); page.wait_for_timeout(300); page.go_back(); expect(a.details).to_have_count(0)
