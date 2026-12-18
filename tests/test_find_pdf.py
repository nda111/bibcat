"""Find PDF, in a reference's details, with no server: as published first (PMLR, which a page may fetch from), also with an arXiv number;
arXiv's where it's only there, or where CVF's needs a server, said; by its DOI and then its title, where the preprint is a record of
its own; not another paper of nearly the same title; one free elsewhere offered to be opened; none, said. Attached at once, taken off by Undo,
and the button gone while there's a PDF. Made-up works; OpenAlex's and arXiv's answers are the test's.
Build first (npm run build), then: uv run python tests/test_find_pdf.py"""
import json, re, urllib.parse
from playwright.sync_api import expect
from app import app

BIB = """@misc{a, title={Purring by Number}, author={Wren, Iris}, year={2021}, eprint={2101.00001}, archiveprefix={arXiv}, doi={10.48550/arxiv.2101.00001}}
@article{b, title={Whiskers Considered at Length and in the Dark}, author={Kol, Dev}, year={2022}, doi={10.5555/whiskers}}
@article{c, title={Tails Considered at Length and in the Rain}, author={Vale, Oren}, year={2020}, doi={10.5555/tails}}
@article{d, title={Naps Nobody Has for Free}, author={Park, Sun}, year={2019}}
@misc{e, title={Deep Purring for Cat Recognition}, author={Marrow, Ilse}, year={2015}, eprint={1512.00001}, archiveprefix={arXiv}, doi={10.48550/arxiv.1512.00001}}
@inproceedings{f, title={Scaling Whiskers with Rectified Fur}, author={Quill, Mara}, year={2021}, booktitle={International Conference on Cat Learning}, url={https://arxiv.org/abs/2101.00006}}"""
CVPR = {'DOI': '10.5555/cvpr.9', 'title': ['Deep Purring for Cat Recognition'], 'author': [{'family': 'Marrow', 'given': 'Ilse'}], 'issued': {'date-parts': [[2016]]}, 'container-title': ['2016 IEEE Conference on Computer Vision and Pattern Recognition (CVPR)'], 'type': 'proceedings-article'}
def work(n, title, who, at=()): return {'id': f'https://openalex.org/W{n}', 'doi': None, 'display_name': title, 'publication_year': 2022, 'type': 'article', 'cited_by_count': 1, 'primary_location': None, 'locations': [{'is_oa': True, 'pdf_url': u, 'landing_page_url': u, 'source': None} for u in at], 'authorships': [{'author': {'display_name': who}}], 'topics': [], 'keywords': [], 'referenced_works': []}
with app() as a:
    page, items, details = a.use('page items details'); asked, fetched = [], []
    def openalex(route):
        url = urllib.parse.unquote(route.request.url); asked.append(url); ok = lambda b, s=200: route.fulfill(status=s, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps(b))
        if 'doi:10.5555/whiskers' in url: return ok(work(1, 'Whiskers Considered at Length and in the Dark', 'Dev Kol'))
        if 'doi:10.5555/tails' in url: return ok(work(2, 'Tails Considered at Length and in the Rain', 'Oren Vale', ['https://press.example.org/tails.pdf']))
        if 'Rectified' in url: return ok({'results': [{**(w := work(6, 'Scaling Whiskers with Rectified Fur', 'Mara Quill', ['http://proceedings.mlr.press/v1/quill21a/quill21a.pdf', 'https://arxiv.org/abs/2101.00006'])), 'locations': [{**l, 'version': v} for l, v in zip(w['locations'], ('publishedVersion', 'submittedVersion'))]}]})
        if 'Whiskers' in url: return ok({'results': [work(3, 'Whiskers Considered at Length and in the Dark', 'Somebody Else', ['https://arxiv.org/pdf/2202.99999']), work(4, 'Whiskers Considered at Length and in the Dark', 'Dev Kol', ['https://arxiv.org/abs/2202.00002v3'])]})
        if 'Naps' in url: return ok({'results': [work(5, 'Naps Everybody Has for Free', 'Sun Park', ['https://arxiv.org/pdf/2202.88888'])]})
        ok({'results': []})
    a.ctx.route(re.compile(r'https://api\.openalex\.org/.*'), openalex)
    def registry(route):  # (Crossref has the one of CVPR; nothing else is anywhere)
        url = urllib.parse.unquote(route.request.url); hit = 'crossref' in url and 'query' in url and 'Deep Purring' in url
        data = {'data': {'id': 'x', 'attributes': {'doi': '10.48550/arxiv.1512.00001', 'titles': [{'title': CVPR['title'][0]}], 'creators': [{'name': 'Marrow, Ilse', 'familyName': 'Marrow', 'givenName': 'Ilse'}], 'publicationYear': 2015, 'publisher': 'arXiv', 'types': {'resourceTypeGeneral': 'Preprint'}}}} if 'datacite' in url and '1512.00001' in url else None
        route.fulfill(status=200 if hit or data or 'query' in url else 404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps(data or {'message': {'items': [CVPR] if hit else []}, 'data': []}))
    a.ctx.route(re.compile(r'https://api\.(crossref|datacite|semanticscholar)\.org/.*'), registry)
    a.ctx.route(re.compile(r'https://proceedings\.mlr\.press/.*'), lambda r: (fetched.append(r.request.url), r.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/pdf'}, body='%PDF-1.4 as published')))
    a.ctx.route(re.compile(r'https://arxiv\.org/pdf/.*'), lambda r: (fetched.append(r.request.url.split('/pdf/')[1]), r.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/pdf'}, body=f'%PDF-1.4 {r.request.url}')))
    a.take([{'name': 'four.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(items).to_have_count(6)
    button, files = details.locator('[data-find-pdf]'), details.locator('[data-attachment]')
    def find(t): items.filter(has_text=t).click(); expect(button).to_have_text(re.compile('PDF 찾기')); expect(button.locator('svg')).to_have_count(1); button.click()
    find('Purring by'); expect(files).to_have_count(1, timeout=30_000); expect(files).to_contain_text('Purring by Number.pdf'); expect(button).to_have_count(0); assert fetched == ['2101.00001'], (fetched, asked); a.shot('find-pdf')
    page.get_by_text('arXiv(2101.00001)에서 PDF를 첨부했습니다').locator('xpath=ancestor::li').get_by_role('button', name='실행 취소').or_(page.get_by_role('button', name='되돌리기')).first.click(); expect(files).to_have_count(0); expect(button).to_have_count(1)
    find('Whiskers Considered'); expect(files).to_have_count(1, timeout=30_000); assert fetched[-1] == '2202.00002', fetched  # (the one by its author)
    find('Tails'); expect(page.get_by_text('공개된 PDF를 찾았지만')).to_be_visible(timeout=30_000); expect(page.get_by_role('button', name='열기', exact=True)).to_be_visible(); expect(files).to_have_count(0)
    find('Naps'); expect(page.get_by_text('공개된 PDF를 찾지 못했습니다')).to_be_visible(timeout=30_000); expect(files).to_have_count(0); assert len(fetched) == 2, fetched
    # as published, though it has an arXiv number; CVF's only through a server: arXiv's, and why
    find('Scaling'); expect(files).to_have_count(1, timeout=30_000); expect(page.get_by_text('게재본 PDF를 첨부했습니다(International Conference on Cat Learning 2021)')).to_be_visible(); assert fetched[2:] == ['https://proceedings.mlr.press/v1/quill21a/quill21a.pdf'], fetched
    find('Deep Purring'); expect(files).to_have_count(1, timeout=30_000); expect(page.get_by_text('게재본(CVPR 2016)은 내 서버에 연결해야')).to_be_visible(); assert fetched[3:] == ['1512.00001'], fetched
print('all passed')
