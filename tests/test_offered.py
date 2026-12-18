"""References offered by an address (#add=…, as pdfcat sends them): asked about first (cancelled, nothing's added); identifiers one a
line, a reference as CSL-JSON, several as an array of them; those already there left out to begin with; into the collection chosen;
two addresses one after the other, each asked about once; no more than 500 at a time; the page that opened bibcat (pdfcat's) told how
many were added. Build first (npm run build), then: uv run python tests/test_offered.py [folder for screenshots]"""
import json, re
from urllib.parse import quote
from playwright.sync_api import expect
from app import app

with app() as a:
    page, items, dialog = a.use('page items dialog')
    offered = page.locator('[data-offered]')
    go = lambda what: page.evaluate('(h) => { location.hash = h }', '#add=' + quote(what))

    # cancelled: nothing
    go('10.1109/CVPR.2016.90'); expect(offered).to_be_visible(); expect(offered.locator('[data-offer=found]')).to_have_count(1)
    expect(offered.locator('[data-where]')).to_contain_text('이 브라우저'); offered.get_by_role('button', name='취소').click(); expect(offered).to_have_count(0); expect(items).to_have_count(0)
    assert '#add' not in page.url, page.url

    # two, one a line, into a collection chosen there
    page.keyboard.press('Shift+n'); n = page.get_by_role('textbox', name='이름 바꾸기'); n.fill('From pdfcat'); n.press('Enter'); page.locator('[data-section=all]').click()
    go('10.1109/CVPR.2016.90\narXiv:1512.03385'); expect(offered.locator('[data-offer=found]')).to_have_count(2); a.shot('offered')
    offered.get_by_role('button', name='넣을 곳').click(); to = page.locator('[data-add-to]'); to.get_by_role('checkbox', name='From pdfcat').click(); to.get_by_role('button', name='여기에 넣기').click(); expect(to).to_have_count(0); expect(offered.locator('[data-into]')).to_contain_text('From pdfcat')
    offered.get_by_role('button', name='2개 추가').click(); expect(offered).to_have_count(0); expect(items).to_have_count(2)
    page.locator('[data-section=collection]', has_text='From pdfcat').click(); expect(items).to_have_count(2); page.locator('[data-section=all]').click()

    # as CSL-JSON: one; several, one of them there already (left out to begin with)
    one = {'type': 'article-journal', 'title': 'A Paper Without a DOI', 'author': [{'family': 'Kim', 'given': 'Minji'}], 'issued': {'date-parts': [[2024]]}, 'container-title': 'Journal of Tests'}
    go(json.dumps(one)); expect(offered.locator('[data-offer=given]')).to_have_count(1); offered.get_by_role('button', name='1개 추가').click(); expect(items).to_have_count(3)
    several = [{'type': 'paper-conference', 'title': 'Deep Residual Learning for Image Recognition', 'author': [{'family': 'He', 'given': 'Kaiming'}], 'DOI': '10.1109/CVPR.2016.90'},
               {'type': 'webpage', 'title': 'Transformers documentation', 'author': [{'literal': 'Hugging Face'}], 'URL': 'https://huggingface.co/docs/transformers'}]
    go(json.dumps(several)); expect(offered.locator('[data-there]')).to_have_count(1); expect(offered.get_by_role('button', name='1개 추가')).to_be_visible()
    offered.get_by_role('button', name='1개 추가').click(); expect(items).to_have_count(4); expect(items.filter(has_text='Transformers documentation')).to_have_count(1)

    # two addresses, one right after the other: each asked about, once
    go(json.dumps({'title': 'First of two'})); go(json.dumps({'title': 'Second of two'}))
    expect(offered).to_contain_text('First of two'); offered.get_by_role('button', name='1개 추가').click()
    expect(offered).to_contain_text('Second of two'); offered.get_by_role('button', name='1개 추가').click()
    expect(offered).to_have_count(0); expect(items).to_have_count(6)

    # more than 500: the first 500, and said so
    go(json.dumps([{'title': f'Many {k}'} for k in range(503)])); expect(offered.locator('[data-offer]')).to_have_count(500); expect(offered).to_contain_text('3개는 빠졌습니다')
    offered.get_by_role('button', name='취소').click(); expect(items).to_have_count(6)

    # opened by pdfcat's page: told how many were added
    def pdfcat(route): route.fulfill(content_type='text/html', body='<html><body><script>window.heard = []; addEventListener("message", (e) => heard.push([e.origin, e.data]))</script></body></html>')
    a.ctx.route(re.compile(r'https://pdfcat\.ghyeok\.com/.*'), pdfcat)
    pc = a.ctx.new_page(); pc.goto('https://pdfcat.ghyeok.com/')
    with a.ctx.expect_page() as opened: pc.evaluate('(url) => window.open(url, "bibcat")', page.url.split('#')[0] + '#add=' + quote(json.dumps({'title': 'Sent from pdfcat'})))
    b = opened.value; o = b.locator('[data-offered]'); expect(o).to_be_visible(timeout=15_000); o.get_by_role('button', name='1개 추가').click()
    expect(b.locator('[data-item]', has_text='Sent from pdfcat')).to_have_count(1)
    pc.wait_for_function('window.heard.length > 0'); got = pc.evaluate('window.heard')
    assert got[0][1] == {'source': 'bibcat', 'type': 'added', 'n': 1}, got

    # its PDF with it (bibcat's task 53): said on its row; once it's added, asked of the page that opened this one, and attached
    pc.evaluate('''() => addEventListener('message', (e) => { if (e.data?.type === 'want-file') e.source.postMessage({ source: 'pdfcat', type: 'file', work: e.data.work, name: 'whiskers.pdf', data: new Blob(['%PDF-1.4 made up'], { type: 'application/pdf' }) }, e.origin) })''')
    b.evaluate('(h) => { location.hash = h }', '#add=' + quote(json.dumps({'title': 'Whiskers With a PDF', 'author': [{'family': 'Kol'}], 'custom': {'file': {'name': 'whiskers.pdf', 'size': 16}}})))
    expect(o.locator('[data-with-file]')).to_contain_text('PDF 포함'); o.get_by_role('button', name='1개 추가').click(); row = b.locator('[data-item]', has_text='Whiskers With a PDF'); row.click()
    expect(b.locator('[data-details]').get_by_role('button', name='whiskers.pdf', exact=True)).to_be_visible(timeout=10_000)
