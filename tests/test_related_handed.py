"""A paper handed to bibcat to show the related works of, as pdfcat does (#related=<CSL>, on load or later): its window opens, nothing is
added; found, "Add this paper" adds it (and then it's "In your library"); only an arXiv number: found by it; not known: said so, with what was
looked for. The answers are the test's own (openalex.py). The bus's `related` is in test_hub.py.
Build first (npm run build), then: uv run python tests/test_related_handed.py"""
import json, urllib.parse
from playwright.sync_api import expect
from app import app
from openalex import OpenAlex

with app() as a:
    page, net, d = a.page, OpenAlex(a.ctx), a.page.locator('[data-related]')
    hand = lambda work: page.evaluate('(h) => { location.hash = h }', '#related=' + urllib.parse.quote(json.dumps(work)))
    # found by its DOI: the window, its lists; nothing added till asked
    hand({'type': 'paper-conference', 'title': 'Deep Residual Learning for Image Recognition', 'author': [{'family': 'He', 'given': 'Kaiming'}], 'DOI': '10.1109/CVPR.2016.90'})
    expect(d).to_be_visible(); expect(d.locator('[data-slot=dialog-title]').first).to_contain_text('Deep Residual Learning'); expect(d.locator('[data-work=W10]')).to_be_visible(timeout=15_000)
    assert page.evaluate('location.hash') == ''; expect(a.items).to_have_count(0); add = d.locator('[data-add-this]'); expect(add).to_have_text('이 논문 추가'); a.shot('handed-related')
    add.click(); page.keyboard.press('Enter'); expect(a.items).to_have_count(1); expect(d.get_by_role('button', name='라이브러리에 있음').first).to_be_visible(); expect(add).to_have_count(0)
    page.keyboard.press('Escape'); expect(d).to_have_count(0)
    # only an arXiv number, no title: found by it
    hand({'type': 'article', 'title': '', 'number': 'arXiv:1301.00001', 'URL': 'https://arxiv.org/abs/1301.00001'}); None
    expect(d).to_be_visible(); expect(d.locator('[data-add-this]')).to_be_visible(timeout=15_000); expect(d.locator('[data-slot=dialog-title]').first).to_contain_text('First a preprint'); expect(a.items).to_have_count(1); page.keyboard.press('Escape'); expect(d).to_have_count(0)
    # not known: said so, with what was looked for; a new one handed while the window's open takes its place
    hand({'type': 'article', 'title': 'Something else first', 'DOI': '10.5555/new.3'}); expect(d.locator('[data-add-this]')).to_be_visible(timeout=15_000)
    hand({'type': 'article', 'title': 'Nobody has heard of this paper at all', 'DOI': '10.5555/nobody'}); expect(d.locator('[data-slot=dialog-title]').first).to_contain_text('Nobody has heard')
    expect(d.locator('[data-sorry=unknown]').first).to_be_visible(timeout=15_000); expect(d).to_contain_text('10.5555/nobody'); expect(d.locator('[data-add-this]')).to_have_count(0); expect(a.items).to_have_count(1)
    page.keyboard.press('Escape'); expect(d).to_have_count(0)

# on load: the page opened at the address, as pdfcat opens it when there's no bibcat tab
with app() as a:
    page, net = a.page, OpenAlex(a.ctx)
    page.goto(page.url.split('#')[0] + '#related=' + urllib.parse.quote(json.dumps({'type': 'paper-conference', 'title': 'Deep Residual Learning for Image Recognition', 'DOI': '10.1109/CVPR.2016.90'})))
    expect(page.locator('[data-related] [data-add-this]')).to_be_visible(timeout=20_000); expect(a.items).to_have_count(0)
print('all passed')
