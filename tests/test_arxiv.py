"""References known by an arXiv number only: handed over (#add=, as pdfcat sends them) with arXiv's stamp for a title, they come in as registered,
and are known as there already by the number; a title only guessed, nothing found for it, says so in its note. One already in the library with the
stamp for a title is said to be, in its details and in the tidying, and put right by a press, in one step to undo; the reference check offers it too.
And BibTeX among the styles of the Cite window: as Export writes it, kept as the last picked. One reference exported is named by its title.
Build first (npm run build), then: uv run python tests/test_arxiv.py"""
import json, re, urllib.parse
from playwright.sync_api import expect
from app import app

STAMP, TITLE = 'arXiv:1512.03385v1 [cs.CV] 10 Dec 2015', 'Deep Residual Learning for Image Recognition'
with app() as a:
    # (whether it came out is asked of Semantic Scholar too: not known there)
    a.ctx.route(re.compile(r'https://api\.semanticscholar\.org/.*'), lambda r: r.fulfill(status=404, headers={'access-control-allow-origin': '*'}, body='{}'))
    page, box = a.page, a.page.locator('[data-offered]'); title = a.details.locator('[data-field=title]')
    def hand(*works): page.evaluate('(h) => { location.hash = h }', '#add=' + urllib.parse.quote(json.dumps(works if len(works) > 1 else works[0]))); expect(box).to_be_visible()
    # as pdfcat sent it: the stamp isn't shown for a moment; looked up by its number; then known as there
    hand({'type': 'article', 'title': STAMP, 'number': 'arXiv:1512.03385', 'URL': 'https://arxiv.org/abs/1512.03385'}); assert STAMP not in box.inner_text()
    expect(box.locator('[data-offer=found]')).to_contain_text(TITLE); box.locator('[data-yes]').click(); expect(a.items).to_have_count(1); expect(a.items).to_contain_text(TITLE); expect(box).to_have_count(0)
    hand({'type': 'article', 'number': 'arXiv:1512.03385'}, {'type': 'article', 'title': 'A title read off the page', 'number': 'arXiv:9901.00001', 'custom': {'guessed': ['title']}})
    expect(box.locator('[data-there]')).to_have_count(1); expect(box.locator('[data-offer=given]')).to_contain_text('A title read off the page'); box.locator('[data-yes]').click(); expect(a.items).to_have_count(2)
    a.items.filter(has_text='read off the page').click(); expect(a.details.locator('[data-field=note]')).to_have_value('(제목은 PDF를 보고 짐작한 것입니다.)'); expect(a.details.locator('[data-stamped]')).to_have_count(0)
    # in the library already, from before: said, and put right, in one step
    a.take([{'name': 'old.json', 'mimeType': 'application/json', 'buffer': json.dumps([{'id': 'x', 'type': 'article', 'title': STAMP, 'author': [{'literal': '{Kaiming He}'}]}, {'id': 'y', 'type': 'book', 'title': 'arXiv: a history of the preprint server'}]).encode()}]); a.apart(); expect(a.items).to_have_count(4)
    old = a.items.filter(has_text='[cs.CV]'); old.click(); said = a.details.locator('[data-stamped]'); expect(said).to_contain_text('arXiv 표시'); a.shot('stamped'); said.locator('[data-put-right]').click()
    expect(title).to_have_value(TITLE); expect(said).to_have_count(0); expect(a.details.locator('[data-field=author]')).to_have_value(re.compile('^He, Kaiming')); page.locator('body').press('Control+z'); expect(old).to_have_count(1)
    # (the reference check knows it by the number too, and offers what's registered)
    a.ctx.route(re.compile(r'https://api\.datacite\.org/dois/10\.48550.*'), lambda r: r.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps({'data': {'attributes': {'doi': '10.48550/arxiv.1512.03385', 'titles': [{'title': TITLE}], 'creators': [{'name': 'He, Kaiming', 'familyName': 'He', 'givenName': 'Kaiming'}], 'publicationYear': 2015, 'publisher': 'arXiv', 'types': {'resourceTypeGeneral': 'Preprint'}}}})))
    old.click(button='right'); page.get_by_role('menuitem', name=re.compile('검증')).first.click(); check = page.locator('[data-verdict-of]'); expect(check).to_have_attribute('data-verdict-of', 'differs', timeout=30_000); expect(check.locator('[data-field=title]')).to_contain_text(TITLE)
    check.get_by_role('button', name=re.compile('찾은')).last.click(); expect(a.items.filter(has_text=TITLE)).to_have_count(2); page.keyboard.press('Escape'); page.locator('body').press('Control+z'); expect(old).to_have_count(1)
    page.get_by_role('button', name='서지 정리').click(); tidy = page.locator('[data-tidy-stamped]'); expect(tidy).to_contain_text('참고문헌 1개'); a.shot('stamped-tidy'); tidy.locator('[data-put-right]').click(); expect(tidy).to_have_count(0); expect(page.locator('[data-tidy-item]')).to_have_count(2); page.keyboard.press('Escape'); expect(old).to_have_count(0)
    # BibTeX, beside the styles: the same as it's exported; copied, and by Ctrl+C too, once it's the last picked
    expect(page.locator('[data-tidy]')).to_have_count(0); a.items.filter(has_text='a history of').click(); page.keyboard.press('c'); cite = page.locator('[data-cite]'); cite.get_by_text('BibTeX', exact=True).click()
    shown = cite.locator('[data-bibliography]'); expect(shown).to_contain_text('@book{'); key = re.search(r'@book\{([^,]+),', shown.inner_text())[1]; expect(cite.locator('[data-in-text]')).to_have_text('\\cite{' + key + '}'); a.shot('cite-bibtex')
    cite.get_by_role('button', name='참고문헌 목록 복사').click(); page.wait_for_timeout(200); one = page.evaluate('navigator.clipboard.readText()'); assert one.strip() == shown.inner_text().strip()
    page.keyboard.press('Escape'); expect(cite).to_have_count(0); page.evaluate("navigator.clipboard.writeText('')"); page.locator('body').press('Control+c'); page.wait_for_timeout(300); assert page.evaluate('navigator.clipboard.readText()').strip() == one.strip()
    page.keyboard.press('Control+a'); page.keyboard.press('c'); expect(shown).to_contain_text('@'); assert shown.inner_text().count('\n@') == 3 and cite.locator('[data-in-text]').inner_text().count(',') == 3
    cite.get_by_text('APA', exact=True).click(); expect(shown.locator('.csl-entry')).to_have_count(4)
    # one alone exported: named by its title, not by where it was picked; several by that
    page.keyboard.press('Escape'); expect(cite).to_have_count(0); a.items.filter(has_text='a history of').click(); a.items.filter(has_text='a history of').click(button='right'); page.get_by_role('menuitem', name=re.compile('^내보내기')).first.click()
    with page.expect_download() as d: page.locator('[data-export] [data-save]').click()
    assert d.value.suggested_filename.startswith('arXiv_ a history of the preprint server.'), d.value.suggested_filename
    page.keyboard.press('Control+a'); a.items.first.click(button='right'); page.get_by_role('menuitem', name=re.compile('^내보내기')).first.click()
    with page.expect_download() as d: page.locator('[data-export] [data-save]').click()
    assert d.value.suggested_filename.startswith('모든 참고문헌.'), d.value.suggested_filename
