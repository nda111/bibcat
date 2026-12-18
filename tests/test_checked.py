"""What the reference check must not let through as confirmed, and "Correct all as found": another venue (a workshop's paper cited as the conference's),
a series for where it came out (kept so by an older check, too), how it was taken ("ICLR 2022 Oral"), a hyphen lost in the title, a surname cut short, no
venue at all, a kind that's Crossref's word and not CSL's. Not said: a venue only written otherwise, a preprint's record of a paper that's out, a
journal's of one cited at a conference. All put right at once, each field looked at, and back with one Undo. Made-up papers; the registries' answers
are the test's. Build first (npm run build), then: uv run python tests/test_checked.py"""
import json, re, urllib.parse
from playwright.sync_api import expect
from app import app

CVPR = '2024 IEEE/CVF Conference on Computer Vision and Pattern Recognition'
def work(doi, title, who, year, venue, type='proceedings-article'): return {'DOI': doi, 'title': [title], 'author': [{'given': g, 'family': f} for g, f in who], 'issued': {'date-parts': [[year]]}, 'container-title': venue if isinstance(venue, list) else [venue], 'type': type}
LNCS = 'Lecture Notes in Computer Science'
WORKS = {w['DOI']: w for w in (
    work('10.5555/cvprw.1', 'Whiskers Seen from Above', [('Iris', 'Wren')], 2024, CVPR + ' Workshops (CVPRW)'),
    work('10.5555/eccv.2', 'Purring Slimmed Down', [('Dev', 'Kol')], 2022, [LNCS, 'Computer Vision – ECCV 2022'], 'book-chapter'),
    work('10.5555/iclr.3', 'Naps at Every Scale', [('Mara', 'Quill')], 2022, 'International Conference on Learning Representations'),
    work('10.5555/cvpr.4', 'Light, Mobile-friendly Tails', [('Oren', 'Vale')], 2024, CVPR),
    work('10.5555/cvpr.5', 'A Field Guide to Paws', [('Ilse', 'Van Marrow'), ('Sun', 'Park')], 2024, CVPR),
    work('10.5555/nips.6', 'Yarn Is Enough', [('Ana', 'Reed')], 2017, 'Advances in Neural Information Processing Systems'),
    work('10.5555/cvpr.7', 'Residual Cats', [('Tom', 'Birch')], 2024, CVPR),
    work('10.5555/pami.8', 'Cats Compared Twice', [('Lena', 'Stone')], 2024, 'IEEE Transactions on Pattern Analysis and Machine Intelligence', 'journal-article'))}
def item(id, doi, title, who, year, venue, **more):
    return {'csl': {'type': 'paper-conference', 'title': title, 'author': [{'given': g, 'family': f} for g, f in who], 'issued': {'date-parts': [[year]]}, 'DOI': doi, 'URL': f'https://doi.org/{doi}', **({'container-title': venue} if venue else {}), **more}}
KEPT = [item('a', '10.5555/cvprw.1', 'Whiskers Seen from Above', [('Iris', 'Wren')], 2024, 'CVPR'),
        item('b', '10.5555/eccv.2', 'Purring Slimmed Down', [('Dev', 'Kol')], 2022, LNCS, type='book-chapter'),
        item('c', '10.5555/iclr.3', 'Naps at Every Scale', [('Mara', 'Quill')], 2022, 'ICLR 2022 Oral'),
        item('d', '10.5555/cvpr.4', 'Light, mobilefriendly tails', [('Oren', 'Vale')], 2024, 'CVPR'),
        item('e', '10.5555/cvpr.5', 'A Field Guide to Paws', [('Ilse', 'Marrow'), ('Sun', 'Park')], 2024, 'CVPR'),
        item('f', '10.5555/nips.6', 'Yarn Is Enough', [('Ana', 'Reed')], 2017, '', type='document', publisher='NeurIPS'),
        item('g', '10.5555/cvpr.7', 'Residual Cats', [('Tom', 'Birch')], 2024, 'CVPR', type='proceedings-article'),
        {'csl': {'type': 'document', 'title': 'Purrs Are Enough Too', 'author': [{'given': 'Noor', 'family': 'Hale'}], 'issued': {'date-parts': [[2017]]}, 'publisher': 'NeurIPS'}},
        item('h', '10.5555/pami.8', 'Cats Compared Twice', [('Lena', 'Stone')], 2024, 'CVPR 2024')]
with app() as a:
    page, items, details, dialog = a.use('page items details dialog')
    def registry(route):
        url = urllib.parse.unquote(route.request.url); ok = lambda body: route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps(body))
        w = next((w for d, w in WORKS.items() if d in url), None) if 'crossref' in url else None
        # (as CSL, Crossref names one place only: the first)
        if w: return ok({**w, 'author': [{**x, 'sequence': 'first', 'affiliation': []} for x in w['author']], 'title': w['title'][0], 'container-title': w['container-title'][0], 'page': '1-9'} if 'transform' in url else {'message': w})
        # (one only Semantic Scholar has: out at a conference, and registered as its preprint alone)
        if 'semanticscholar' in url and 'Purrs Are Enough' in url: return ok({'data': [{'paperId': 'p9', 'title': 'Purrs Are Enough Too', 'year': 2017, 'venue': 'Neural Information Processing Systems', 'externalIds': {'ArXiv': '1706.00042'}, 'authors': [{'name': 'Noor Hale'}], 'publicationTypes': ['Conference'], 'publicationVenue': {'type': 'conference'}}]})
        if 'datacite' in url and '1706.00042' in url: return ok({'type': 'article', 'title': 'Purrs Are Enough Too', 'author': [{'given': 'Noor', 'family': 'Hale'}], 'issued': {'date-parts': [[2016]]}, 'publisher': 'arXiv', 'DOI': '10.48550/arxiv.1706.00042'})
        if 'query' in url: return ok({'message': {'items': []}, 'data': []})
        route.fulfill(status=404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body='{}')
    a.ctx.route(re.compile(r'https://api\.(crossref\.org|datacite\.org|semanticscholar\.org)/.*'), registry)
    kept = lambda: {i['csl'].get('DOI', '-'): i for i in page.evaluate('''() => new Promise((ok) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const q = r.result.transaction('items').objectStore('items').getAll(); q.onsuccess = () => { r.result.close(); ok(q.result) } } })''')}
    a.take([{'name': 'all.bibcat.json', 'mimeType': 'application/json', 'buffer': json.dumps({'format': 'bibcat-library', 'version': 1, 'collections': [], 'items': KEPT}).encode()}]); expect(items).to_have_count(9)
    page.wait_for_timeout(300); assert kept()['10.5555/cvpr.7']['csl']['type'] == 'paper-conference'
    # one kept as confirmed by an older check, and a kind as Crossref says it: read again, neither stands
    page.evaluate('''() => new Promise((ok) => { const r = indexedDB.open('bibcat'); r.onsuccess = () => { const s = r.result.transaction('items', 'readwrite').objectStore('items'), q = s.getAll(); q.onsuccess = () => { for (const i of q.result) { if (i.csl.DOI !== '10.5555/cvpr.7') continue; i.csl.type = 'proceedings-article'; i.checked = { of: JSON.stringify(Object.keys(i.csl).sort().map((k) => [k, i.csl[k]])), at: 1, result: { verdict: 'confirmed', differences: [], asked: [], kind: 'conference' } }; s.put(i, i.id) } s.transaction.oncomplete = () => { r.result.close(); ok() } } } })''')
    page.reload(); expect(items).to_have_count(9); expect(page.locator('[data-item] [data-verdict]')).to_have_count(0)
    page.wait_for_timeout(400); assert kept()['10.5555/cvpr.7']['csl']['type'] == 'paper-conference'

    page.locator('[data-tools]').get_by_role('button', name='참고문헌 검증').click()
    row = lambda t: dialog.locator('[data-ref]', has_text=t); off = lambda t, f: row(t).locator(f'[data-field={f}][data-differs]'); all_ = dialog.locator('[data-put-all]')
    expect(dialog.get_by_role('progressbar')).to_have_count(0, timeout=60_000)
    for title, field, shown in (('Whiskers Seen', 'venue', 'Workshops (CVPRW)'), ('Purring Slimmed', 'venue', 'Computer Vision – ECCV 2022'), ('Naps at', 'venue', 'International Conference on Learning Representations'), ('tails', 'title', 'Mobile-friendly'), ('Field Guide', 'authors', 'Ilse Van Marrow'), ('Yarn Is', 'venue', 'Neural Information Processing')):
        expect(row(title)).to_have_attribute('data-verdict-of', 'differs'); expect(off(title, field)).to_contain_text(shown)
    for title in ('Residual Cats', 'Cats Compared'): expect(row(title)).to_have_attribute('data-verdict-of', 'confirmed'); expect(row(title).locator('[data-differs]')).to_have_count(0)
    expect(all_).to_have_text(re.compile(r'찾은 정보로 모두 고치기\(7\)')); a.shot('checked-all')
    # one called not found by hand isn't put right with the rest
    row('Field Guide').get_by_role('button', name=re.compile('판정')).click(); page.get_by_role('menuitemradio', name='찾지 못함').click(); expect(all_).to_contain_text('(6)')
    was = kept(); all_.click(); expect(all_).to_have_count(0, timeout=30_000); expect(page.get_by_text('6개를 찾은 정보로 고쳤습니다')).to_be_visible()
    page.wait_for_timeout(300); now = kept(); csl = lambda d: now[f'10.5555/{d}']['csl']
    assert csl('cvprw.1')['container-title'] == CVPR + ' Workshops (CVPRW)' and csl('cvprw.1')['type'] == 'paper-conference', csl('cvprw.1')
    assert (csl('eccv.2')['container-title'], csl('eccv.2')['collection-title'], csl('eccv.2')['type']) == ('Computer Vision – ECCV 2022', LNCS, 'paper-conference'), csl('eccv.2')
    assert csl('iclr.3')['container-title'] == 'International Conference on Learning Representations', csl('iclr.3')
    assert csl('cvpr.4')['title'] == 'Light, mobile-friendly tails' and csl('cvpr.4')['container-title'] == 'CVPR', csl('cvpr.4')  # (its capitals, and the venue's short name, as they were)
    assert csl('nips.6')['container-title'] == 'Advances in Neural Information Processing Systems' and csl('nips.6')['type'] == 'paper-conference' and 'publisher' not in csl('nips.6'), csl('nips.6')
    purrs = next(i['csl'] for i in now.values() if i['csl']['title'].startswith('Purrs')); assert (purrs['container-title'], purrs['type'], purrs['issued'], purrs.get('publisher')) == ('Neural Information Processing Systems', 'paper-conference', {'date-parts': [[2017]]}, None), purrs
    now = {d: i for d, i in now.items() if i['csl'] is not purrs}
    for d in ('cvpr.5', 'cvpr.7', 'pami.8'): assert csl(d) == was[f'10.5555/{d}']['csl'], csl(d)
    for d, i in now.items(): assert i['csl']['author'] == was[d]['csl']['author'] and i['csl']['issued'] == was[d]['csl']['issued'] and i['csl']['DOI'] == d and i['csl']['URL'] == was[d]['csl']['URL'], i['csl']
    for title in ('Whiskers Seen', 'Purring Slimmed', 'Naps at', 'tails', 'Yarn Is'): expect(row(title)).to_have_attribute('data-verdict-of', 'confirmed')
    # back with one Undo
    page.keyboard.press('Escape'); expect(dialog).to_have_count(0); page.locator('body').press('Control+z'); page.wait_for_timeout(400)
    assert {d: i['csl'] for d, i in kept().items()} == {d: i['csl'] for d, i in was.items()}
    # the surname, by its own button
    items.filter(has_text='Field Guide').click(); items.filter(has_text='Field Guide').click(button='right'); page.get_by_role('menuitem', name=re.compile('검증')).first.click()
    dialog.get_by_role('button', name='찾은 정보로 고치기').click(); expect(dialog.locator('[data-differs]')).to_have_count(0); page.wait_for_timeout(300)
    assert kept()['10.5555/cvpr.5']['csl']['author'][0] == {'given': 'Ilse', 'family': 'Van Marrow'}, kept()['10.5555/cvpr.5']['csl']
print('all passed')
