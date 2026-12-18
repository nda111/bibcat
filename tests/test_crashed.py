"""The page breaking as it draws: said so, and loaded again by a press; "Undo the last change" offered only for a change made after the
page last drew whole (not one before it, which didn't break it). A reference stored with its people as a number, which nothing makes
but a broken file, breaks the list: that's how it's made here. And people written as plain text, in CSL-JSON, read as one name.
Build first (npm run build), then: uv run python tests/test_crashed.py"""
import json
from playwright.sync_api import expect
from app import app

with app() as a:
    page = a.page; page.on('pageerror', lambda e: None)
    a.take([{'name': 'ok.bib', 'mimeType': 'text/plain', 'buffer': b'@article{a, title={Whiskers}, author={Kol, Dev}, year={2020}}\n@article{b, title={Naps}, author={Wren, Iris}, year={2019}}'}]); expect(a.items).to_have_count(2)
    # (people as plain text: one name)
    a.take([{'name': 'odd.json', 'mimeType': 'application/json', 'buffer': json.dumps([{'type': 'article', 'title': 'Written oddly', 'author': 'Someone Plain'}, {'type': 'article', 'title': 'Another'}]).encode()}])
    expect(a.items).to_have_count(4); expect(a.items.filter(has_text='Written oddly')).to_contain_text('Someone Plain')
    # broken in storage, read again: said so; nothing done since it last drew, so nothing to undo; loaded again
    page.evaluate("""() => new Promise((ok) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const tx = r.result.transaction('items', 'readwrite'), s = tx.objectStore('items'), c = s.openCursor(); c.onsuccess = () => { const at = c.result; if (!at) return; const i = at.value; if (i.csl.title === 'Naps') { i.csl.author = 5; at.update(i) } at.continue() }; tx.oncomplete = ok } })""")
    page.reload(); shown = page.locator('[data-crashed]'); expect(shown).to_be_visible(timeout=10_000); expect(shown).to_contain_text('문제가 생겼습니다')
    expect(shown.get_by_role('button', name='직전 작업 되돌리기')).to_have_count(0); expect(shown.get_by_role('button', name='다시 불러오기')).to_be_visible()
    a.problems.clear()  # (the break was made here: what the page said of it isn't a problem of the test)
print('all passed')
