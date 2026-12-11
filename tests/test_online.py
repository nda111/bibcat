"""Searching online: in the add dialog, a title or some words are looked for (one's own that match, and what Crossref and Semantic
Scholar find), each added from there; in the library's search, what's online too, once the typing stops a moment.
Build first (npm run build), then: uv run python tests/test_online.py [folder for screenshots]"""
import re
from playwright.sync_api import expect
from app import app

with app() as a:
    page, items, details, dialog = a.use('page items details dialog')
    searched = lambda: [u for u in a.asked if 'query' in u]
    # the add dialog: words, looked for (Enter), not added; one's own first (none yet), then what's found, the same work once
    page.keyboard.press('n'); box = dialog.get_by_role('textbox'); box.fill('deep residual learning')
    expect(dialog.get_by_role('button', name='찾기')).to_be_visible(); box.press('Enter')
    mine, online = dialog.locator('[data-found-mine]'), dialog.locator('[data-found-online]')
    expect(mine).to_have_attribute('data-found-mine', '0'); expect(online).to_have_attribute('data-found-online', '3')
    expect(online.locator('button', has_text='추가')).to_have_count(3); a.shot('online-add')
    assert len(searched()) == 2, searched()  # (Crossref and Semantic Scholar, once each)
    # (works, not their parts: Crossref asked for those alone, and a table of a paper, if it's sent anyway, not shown)
    assert any('filter=type:journal-article' in u for u in searched()), searched(); expect(online).not_to_contain_text('Table 8')
    # added: as its DOI has it at Crossref; then it's in the library, said so there
    online.get_by_role('button', name=re.compile('^추가: Deep Residual')).click(); expect(items).to_have_count(1)
    expect(items.first).to_contain_text('He, Zhang, Ren et al.'); expect(online.get_by_role('button', name='라이브러리에 있음')).to_have_count(1)
    # one with an arXiv number DataCite hasn't (here): as it was found
    online.get_by_role('button', name=re.compile('^추가: Identity Mappings')).click(); expect(items).to_have_count(2)
    expect(items.filter(has_text='Identity Mappings in Deep Residual Networks')).to_contain_text('2016')
    page.keyboard.press('Escape'); expect(dialog).to_have_count(0)

    # the library's search: those of one's own under their heading; online too, once the typing stops a moment (not each word as it's typed)
    page.locator('[data-search]').click(); field = page.get_by_role('searchbox'); n = len(searched())
    field.press_sequentially('residual learning', delay=60); expect(items).to_have_count(1)
    head = page.locator('[data-list-area] h3').first; expect(head).to_contain_text('내 라이브러리')
    online = page.locator('[data-list-area] [data-found-online]')
    expect(online).to_have_attribute('data-found-online', '3'); a.shot('online-search')
    assert len(searched()) - n <= 2, searched()[n:]  # (the words once, at each of the two)
    expect(online.get_by_role('button', name='라이브러리에 있음')).to_have_count(2)
    # one there already: shown
    online.get_by_role('button', name='라이브러리에 있음').first.click(); expect(details).to_be_visible()
    # nothing of one's own matches: said so, and online still offered
    field.fill('zzzz'); expect(items).to_have_count(0); expect(page.get_by_text('검색 결과가 없습니다.').first).to_be_visible(); expect(online).to_have_attribute('data-found-online', '3')

    # the add dialog again: those of one's own that match, shown above what's online
    field.fill(''); page.keyboard.press('Escape'); page.mouse.click(5, 400)
    page.keyboard.press('n'); dialog.get_by_role('textbox').fill('residual'); dialog.get_by_role('button', name='찾기').click()
    expect(dialog.locator('[data-found-mine]')).to_have_attribute('data-found-mine', '2')
    # identifiers: still added at once, as before
    dialog.get_by_role('textbox').fill('10.1109/CVPR.2016.90'); expect(dialog.get_by_role('button', name='추가', exact=True)).to_be_visible()
