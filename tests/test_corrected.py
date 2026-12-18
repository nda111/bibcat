"""Found however hyphens are written, and put right all at once: "Selfslimmed" finds one's own "Self-slimmed", and the same online, where none
has it so; the reference check finds it too, and "Correct it as found" writes the venue, the year, its volume and pages, the DOI and the
address, not only what made it differ, in one step to undo. Made-up works; the registries' answers are the test's.
Build first (npm run build), then: uv run python tests/test_corrected.py"""
import json, re, urllib.parse
from playwright.sync_api import expect
from app import app

WORK = {'DOI': '10.5555/naps.7', 'title': ['Self-slimmed Cats: Napping at Scale'], 'author': [{'family': 'Wren', 'given': 'Iris'}, {'family': 'Kol', 'given': 'Dev'}], 'issued': {'date-parts': [[2022]]}, 'container-title': ['Transactions on Naps'], 'type': 'journal-article'}
CSL = {**WORK, 'title': WORK['title'][0], 'container-title': 'Transactions on Naps', 'type': 'article-journal', 'volume': '7', 'issue': '2', 'page': '10-19', 'URL': 'https://doi.org/10.5555/naps.7'}
BIB = """@inproceedings{a, title={Selfslimmed Cats: Napping at Scale}, author={Wren, Iris and Kol, Dev}, year={2021}, booktitle={Proceedings of Somewhere Else}, pages={1--2}, url={https://www.semanticscholar.org/paper/0123}}
@article{b, title={Self-supervised Purring}, author={Vale, Oren}, year={2020}, journal={Purr Letters}}
@misc{c, title={Deep Purring for Cat Recognition}, author={Marrow, Ilse and Kol, Dev}, year={2015}, doi={10.48550/arxiv.1512.00001}, eprint={1512.00001}, archiveprefix={arXiv}}
@misc{d, title={Naps Never Published Anywhere}, author={Park, Sun}, year={2021}, doi={10.48550/arxiv.2101.00009}}
@article{e, title={Multiheaded Whisker Study}, author={Quill, Mara}, year={2021}}"""
who = [{'family': 'Marrow', 'given': 'Ilse'}, {'family': 'Kol', 'given': 'Dev'}]
OUT = [{'DOI': '10.5555/late.1', 'title': ['Deep Purring for Cat Recognition'], 'author': who, 'issued': {'date-parts': [[2018]]}, 'container-title': ['Transactions on Cats'], 'type': 'journal-article'},
       {'DOI': '10.5555/cvpr.9', 'title': ['Deep Purring for Cat Recognition'], 'author': who, 'issued': {'date-parts': [[2016]]}, 'container-title': ['2016 IEEE Conference on Cat Vision (CCV)'], 'type': 'proceedings-article'}]
ARXIV = lambda n, title, names, year: {'data': {'id': f'10.48550/arxiv.{n}', 'attributes': {'doi': f'10.48550/arxiv.{n}', 'titles': [{'title': title}], 'creators': [{'name': x, 'familyName': x.split(', ')[0], 'givenName': x.split(', ')[1]} for x in names], 'publicationYear': year, 'publisher': 'arXiv', 'types': {'resourceTypeGeneral': 'Preprint'}}}}

with app() as a:
    page, items, details, dialog = a.use('page items details dialog'); asked, found, held, slow_on = [], [], [], []
    def registry(route):
        url = urllib.parse.unquote(route.request.url); asked.append(url); ok = lambda body, kind='application/json': route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': kind}, body=json.dumps(body))
        if 'crossref' in url and 'naps.7' in url: return ok(CSL if 'transform' in url or 'csl' in (route.request.headers.get('accept') or '') else {'message': WORK})
        if 'datacite' in url and '1512.00001' in url: return ok(ARXIV('1512.00001', 'Deep Purring for Cat Recognition', ['Marrow, Ilse', 'Kol, Dev'], 2015))
        if 'datacite' in url and '2101.00009' in url: return ok(ARXIV('2101.00009', 'Naps Never Published Anywhere', ['Park, Sun'], 2021))
        if 'crossref' in url and 'cvpr.9' in url: return ok({**OUT[1], 'title': OUT[1]['title'][0], 'container-title': OUT[1]['container-title'][0], 'type': 'paper-conference', 'page': '770-778'} if 'transform' in url else {'message': OUT[1]})
        if 'api.crossref.org/works?' in url and 'Purring Oren' in url: return ok({'message': {'items': [{'DOI': '10.5555/purr.3', 'title': ['Self-supervised Purring'], 'author': [{'family': 'Vale', 'given': 'Oren'}], 'issued': {'date-parts': [[2020]]}, 'container-title': ['Purr Letters'], 'type': 'journal-article'}] if found else []}})
        # (the last looked for in the run below, by its title parted: held back, at a registry nothing else is asked of by then)
        if slow_on and 'api.crossref.org/works?' in url: return ok({'message': {'items': []}})
        if slow_on and 'datacite.org/dois?' in url and '"headed"' in url: return held.append(route)
        if 'api.crossref.org/works?' in url and 'Deep Purring' in url: return ok({'message': {'items': OUT}})
        if 'api.crossref.org/works?' in url: return ok({'message': {'items': [WORK] if 'self-slimmed' in url.lower() else []}})
        if 'semanticscholar' in url: return ok({'data': []})
        if 'api.datacite.org/dois?' in url: return ok({'data': []})
        route.fulfill(status=404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body='{}')
    a.ctx.route(re.compile(r'https://api\.(crossref\.org|datacite\.org|semanticscholar\.org)/.*'), registry)
    a.take([{'name': 'two.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(items).to_have_count(5)

    # one's own: each way of writing it finds the other
    find = page.get_by_role('searchbox') if page.get_by_role('searchbox').count() else page.locator('header input').first
    def search(q): page.keyboard.press('Control+f'); page.keyboard.press('Control+a'); page.keyboard.type(q)
    for q, n in (('selfsupervised', 1), ('self supervised purring', 1), ('self-supervised', 1), ('self-slimmed', 1), ('self-nothing', 0)): search(q); expect(items).to_have_count(n)
    page.keyboard.press('Control+a'); page.keyboard.press('Delete'); page.keyboard.press('Escape'); expect(items).to_have_count(5)

    # checked: found by its title parted; more than one thing off; all of it put right, in one step
    items.filter(has_text='Selfslimmed').click(); items.filter(has_text='Selfslimmed').click(button='right'); page.get_by_role('menuitem', name=re.compile('검증')).first.click()
    one = dialog.locator('[data-ref]'); expect(one.locator('[data-field=venue][data-differs]')).to_contain_text('Transactions on Naps', timeout=30_000); expect(one.locator('[data-field=url][data-differs]')).to_have_count(1)
    assert any('Selfslimmed' in u for u in asked) and any('Self-slimmed' in u for u in asked), asked
    one.get_by_role('button', name='찾은 정보로 고치기').click(); expect(one).to_have_attribute('data-verdict-of', 'confirmed'); expect(one.locator('[data-differs]')).to_have_count(0); page.keyboard.press('Escape'); expect(dialog).to_have_count(0)
    has = lambda f, v: expect(details.locator(f'[data-field="{f}"]')).to_have_value(v)
    has('container-title', 'Transactions on Naps'); has('issued', re.compile('2022')); has('volume', '7'); has('page', re.compile('10.19')); has('DOI', re.compile('10.5555/naps.7')); has('URL', re.compile('doi.org/10.5555/naps.7'))
    page.keyboard.press('Escape'); page.locator('body').press('Control+z'); items.filter(has_text='Selfslimmed').click(); has('container-title', 'Proceedings of Somewhere Else'); page.keyboard.press('Escape')

    # known by its arXiv number, and out at a conference: found there (the earlier of its two), said, and corrected to; its number kept
    def check(t): items.filter(has_text=t).click(); items.filter(has_text=t).click(button='right'); page.get_by_role('menuitem', name=re.compile('검증')).first.click(); expect(one).to_have_attribute('data-verdict-of', 'confirmed', timeout=30_000)
    check('Deep Purring'); expect(one.locator('[data-remark]')).to_contain_text('(CCV)'); expect(one.locator('[data-field=venue][data-differs]')).to_contain_text('Conference on Cat Vision')
    one.get_by_role('button', name='찾은 정보로 고치기').click(); expect(one.locator('[data-differs]')).to_have_count(0); expect(one.locator('[data-remark]')).to_have_count(0); page.keyboard.press('Escape'); expect(dialog).to_have_count(0)
    has('issued', re.compile('2016')); has('DOI', '10.5555/cvpr.9'); has('container-title', re.compile('Cat Vision')); page.keyboard.press('Escape')
    items.filter(has_text='Deep Purring').click(button='right'); page.keyboard.press('Escape'); kept = page.evaluate('''() => new Promise((ok) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const q = r.result.transaction('items').objectStore('items').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result.find((i) => i.csl.title.startsWith('Deep')).csl) } } })''')
    assert '1512.00001' in json.dumps(kept) and kept['type'] == 'paper-conference', kept
    # only on arXiv: as it is
    check('Naps Never'); expect(one.locator('[data-remark]')).to_have_count(0); again = dialog.locator('[data-again]'); expect(again).to_have_count(0)
    # called something else by hand: to be checked again, and it's as it was found; one that differs isn't among them
    one.get_by_role('button', name=re.compile('판정')).click(); page.get_by_role('menuitemradio', name='확인할 수 없음').click(); expect(one).to_have_attribute('data-verdict-of', 'unsure'); expect(again).to_have_text(re.compile('1개 다시 확인'))
    again.click(); expect(one).to_have_attribute('data-verdict-of', 'confirmed', timeout=30_000); expect(again).to_have_count(0); page.keyboard.press('Escape'); expect(dialog).to_have_count(0)
    # while others are looked up still: one done and not found can be asked for again, and what the registry has since is found
    slow_on.append(1); page.locator('[data-tools]').get_by_role('button', name='참고문헌 검증').click(); gone = dialog.locator('[data-ref]', has_text='Self-supervised Purring'); slow = dialog.locator('[data-ref]', has_text='Multiheaded')
    expect(gone).to_have_attribute('data-verdict-of', 'missing', timeout=30_000); expect(dialog.locator('[data-ref]')).to_have_count(5)
    expect(slow.get_by_text('대기')).to_be_visible()
    for _ in range(200):
        if held: break
        page.wait_for_timeout(50)
    assert held; expect(again).to_have_text(re.compile('1개 다시 확인')); found.append(1); again.click(); expect(gone).to_have_attribute('data-verdict-of', 'confirmed', timeout=30_000); expect(again).to_have_count(0); expect(slow.get_by_text('대기')).to_be_visible()
    for r in held: r.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps({'data': [ARXIV('0', 'Multi-headed Whisker Study', ['Quill, Mara'], 2012)['data']]}))
    held.clear(); expect(slow).to_have_attribute('data-verdict-of', 'differs', timeout=30_000); expect(dialog.get_by_role('progressbar')).to_have_count(0); expect(again).to_have_count(0)
print('all passed')
