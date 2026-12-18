"""\"Correct all as found\" on fifty references: how far it is is shown; stopped, nothing's written; with the window closed it goes on and says when
it's done; one changed by hand meanwhile is left as it was changed; one Undo brings all back. Made-up papers; the registries' answers are the test's.
Build first (npm run build), then: uv run python tests/test_correct_all.py"""
import json, re, time, urllib.parse
from playwright.sync_api import expect
from app import app

N, TITLE = 50, lambda k: f'Counting Whiskers, Study Number {k:02d}'
BIB = '\n'.join(f'@article{{k{k}, title={{{TITLE(k)}}}, author={{Wren, Iris}}, year={{2021}}, journal={{Somewhere Else}}, doi={{10.5555/w.{k:02d}}}}}' for k in range(N))
with app() as a:
    page, items, details, dialog = a.use('page items details dialog'); slow, held = [], []
    def registry(route):
        url = urllib.parse.unquote(route.request.url); m = re.search(r'10\.5555/w\.(\d\d)', url)
        if 'crossref' not in url or not m: return route.fulfill(status=404, headers={'access-control-allow-origin': '*'}, body='{}')
        k = int(m[1]); w = {'DOI': m[0], 'title': [TITLE(k)], 'author': [{'given': 'Iris', 'family': 'Wren'}], 'issued': {'date-parts': [[2021]]}, 'container-title': ['Annals of Feline Measurement'], 'type': 'journal-article', 'volume': str(k)}
        answer = lambda: route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps({**w, 'title': TITLE(k), 'container-title': w['container-title'][0], 'type': 'article-journal'} if 'transform' in url else {'message': w}))
        if slow and 'transform' in url and k % 10 == 5: return held.append(answer)  # (held at every tenth, to see how far it's shown to be)
        answer()
    a.ctx.route(re.compile(r'https://api\.(crossref\.org|datacite\.org|semanticscholar\.org)/.*'), registry)
    def wait(test, seconds=30):
        end = time.time() + seconds
        while not test(): assert time.time() < end, 'never'; page.wait_for_timeout(30)
    kept = lambda: {i['csl']['DOI']: i['csl'] for i in page.evaluate('''() => new Promise((ok) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const q = r.result.transaction('items').objectStore('items').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result) } } })''')}
    a.take([{'name': 'fifty.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(page.locator('[data-section=all]')).to_contain_text('50'); page.keyboard.press('Escape')
    # (checked: a second and more between one question and the next, as Crossref asks; not waited for here)
    page.clock.install(); tools = page.locator('[data-tools]').get_by_role('button', name='참고문헌 검증'); tools.click()
    for _ in range(400):
        if dialog.get_by_role('progressbar').count() == 0 and dialog.locator('[data-put-all]').count(): break
        page.clock.run_for(1200); page.wait_for_timeout(10)
    page.clock.resume(); put, stop = dialog.locator('[data-put-all]'), dialog.locator('[data-put-stop]'); expect(put).to_contain_text('(50)'); was = kept(); assert len(was) == 50

    # how far it is; stopped: none written
    slow.append(1); put.click(); seen = []
    for _ in range(2): wait(lambda: held); expect(stop).to_contain_text(re.compile(r'50개 중 \d+개')); seen.append(int(re.search(r'중 (\d+)개', stop.inner_text())[1])); a.shot(f'correct-all-{len(seen)}'); held.pop()()
    assert 0 <= seen[0] < seen[1] < 50, seen
    wait(lambda: held); stop.click(); expect(stop).to_have_count(0); expect(put).to_contain_text('(50)'); held.pop()(); page.wait_for_timeout(500); assert kept() == was and page.get_by_text('찾은 정보로 고쳤습니다').count() == 0

    # left: on with the window closed, one changed meanwhile left so; said when it's done
    put.click(); wait(lambda: held); page.keyboard.press('Escape'); expect(dialog).to_have_count(0)
    items.filter(has_text=TITLE(0)).click(); f = details.locator('[data-field=container-title]'); f.fill('My Own Words'); f.press('Tab'); page.keyboard.press('Escape'); page.wait_for_timeout(500)
    slow.clear(); held.pop()(); expect(page.get_by_text('49개를 찾은 정보로 고쳤습니다')).to_be_visible(timeout=60_000); page.wait_for_timeout(400); now = kept()
    for d, csl in now.items(): assert (csl['container-title'], csl.get('volume')) == (('My Own Words', None) if d == '10.5555/w.00' else ('Annals of Feline Measurement', str(int(d[-2:])))), csl
    # one Undo
    page.locator('body').press('Control+z'); page.wait_for_timeout(500); assert kept() == {**was, '10.5555/w.00': now['10.5555/w.00']}
print('all passed')
