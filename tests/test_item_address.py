"""One reference opened by its address (#item=<id>, the id bibcat's tools give, as pdfcat opens it): on load and later; shown wherever
it is (all, or the trash), picked, its details open, scrolled to; one that isn't there: said so. The papers are made up.
Build first (npm run build), then: uv run python tests/test_item_address.py"""
import os, tempfile
from playwright.sync_api import expect
from app import app

bib = ''.join(f'@article{{cat{k},\n  title = {{Whiskers and naps, part {k}}},\n  author = {{Tabby, Tom}},\n  year = {{20{k % 20 + 10}}},\n  journal = {{Feline Letters}}\n}}\n' for k in range(60))
path = os.path.join(tempfile.mkdtemp(), 'cats.bib'); open(path, 'w').write(bib)

with app() as a:
    page = a.page
    a.take([path]); expect(a.items).to_have_count(60)
    ids = page.evaluate("() => [...document.querySelectorAll('[data-item]')].map((e) => e.dataset.item)")
    last = ids[-1]; row = page.locator(f'[data-item="{last}"]')
    # later: the hash set; picked, its details, in sight; the address put back
    page.evaluate('(h) => { location.hash = h }', '#item=' + last)
    expect(row).to_have_attribute('aria-selected', 'true'); expect(a.details.get_by_role('textbox', name='제목')).to_have_value('Whiskers and naps, part 59'); expect(row).to_be_in_viewport()
    assert page.evaluate('location.hash') == ''
    # in the trash: shown there
    page.locator('[data-section=all]').click(); row.click(); page.keyboard.press('Delete'); expect(a.items).to_have_count(59)
    page.evaluate('(h) => { location.hash = h }', '#item=' + last)
    expect(page.locator('[data-section=trash]')).to_have_attribute('aria-current', 'true'); expect(row).to_have_attribute('aria-selected', 'true')
    # not there: said so (after waiting for it a while)
    page.evaluate('(h) => { location.hash = h }', '#item=nobody')
    expect(page.get_by_text('그 참고문헌은 라이브러리에 없습니다.')).to_be_visible(timeout=25_000)

# on load
with app() as a:
    a.take([path]); expect(a.items).to_have_count(60)
    one = a.page.evaluate("() => [...document.querySelectorAll('[data-item]')].map((e) => e.dataset.item)")[-2]
    base = a.page.url.split('#')[0]; a.page.goto('about:blank'); a.page.goto(base + '#item=' + one)
    row = a.page.locator(f'[data-item="{one}"]'); expect(row).to_have_attribute('aria-selected', 'true'); expect(row).to_be_in_viewport(); a.shot('item-address')
print('all passed')
