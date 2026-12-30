"""Find PDF on the server for askcat (findpdf.py, the page's find-pdf.ts): CVF's PDF of a CVPR paper (through plugin.py's own); PMLR's, as
OpenAlex knows it published; arXiv's, said so with why (the published one isn't free); none: where it may be read; put in AppData/bibcat/PDFs
and attached (one step); one there already by its hash attached instead. Nothing real is asked (the test answers); invented papers.
Run: uv run python tests/test_ask_findpdf.py"""
import io, json, os, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
from urllib.parse import quote
from fastapi.testclient import TestClient
from corecat import ToolError, config as C
from corecat.server import create_app
import bibcat_server.plugin as plugin
import bibcat_server.tools as tools
import bibcat_server.verify as verify

served = create_app(C.load(tempfile.mkdtemp())); core = served.state.core
boss = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50000)); boss.post('/api/core/setup', json={'username': 'boss', 'password': 'correct horse'}).raise_for_status()
me = core.db.one('select * from users where username = ?', 'boss')
def push(*changes): boss.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{time.time_ns()}{k}', 'body': c} for k, c in enumerate(changes)]}).raise_for_status()
item = lambda id, title, venue, year, who, **csl: {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'type': 'paper-conference', 'title': title, 'container-title': venue, 'issued': {'date-parts': [[year]]},
                                                   'author': [{'given': g, 'family': f} for g, f in who], **csl}, 'tags': [], 'collections': [], 'files': [], 'note': '', 'added': 1, 'modified': 1}}
def call(name, args):
    with core.tools.call(me, 'bibcat', name, args, by='test') as r:
        return r.data, (r.undo.id if r.undo else None)
lib = lambda: tools.library_of(core, me['id'])['items']
pdf = lambda s: b'%PDF-1.5\n' + s.encode() + b'\n%%EOF'

# the outside world
CVF_PAGE = '<dl><dt class="ptitle"><br><a href="/content/CVPR2023/html/Kol_Purring_Networks_CVPR_2023_paper.html">Purring Networks for Low-Light Detection</a></dt>' \
           '<dd><form><input type="hidden" name="query_author" value="Dev Kol"></form></dd><dd>[<a href="/content/CVPR2023/papers/Kol_Purring_Networks_CVPR_2023_paper.pdf">pdf</a>]</dd></dl>'
SERVED = {'https://openaccess.thecvf.com/CVPR2023': CVF_PAGE.encode(), 'https://openaccess.thecvf.com/content/CVPR2023/papers/Kol_Purring_Networks_CVPR_2023_paper.pdf': pdf('cvf purring')}
asked = []
def paper_get(url, limit, seconds, pdf=False):
    asked.append(url)
    if url not in SERVED: raise LookupError(url)
    return io.BytesIO(SERVED[url]), len(SERVED[url])
plugin._paper_get = paper_get
OA = 'https://api.openalex.org'; F = 'id,doi,display_name,publication_year,type,primary_location,locations,authorships'
def oa_title(t): return f'{OA}/works?filter=title.search:{quote(t, safe="")}&sort=cited_by_count:desc&per-page=8&select={F}'
WEB = {
    f'{OA}/works/doi:{quote("10.5555/loaf.icml", safe="")}?select={F}': {'id': 'https://openalex.org/W1', 'display_name': 'Loaf Geometry at Scale', 'locations': [
        {'is_oa': True, 'version': 'publishedVersion', 'pdf_url': 'https://proceedings.mlr.press/v202/holt23a/holt23a.pdf', 'landing_page_url': 'https://proceedings.mlr.press/v202/holt23a.html'},
        {'is_oa': True, 'version': 'submittedVersion', 'pdf_url': 'https://arxiv.org/pdf/2301.00007', 'landing_page_url': 'https://arxiv.org/abs/2301.00007'}]},
    'https://proceedings.mlr.press/v202/holt23a/holt23a.pdf': pdf('pmlr loaf'),
    f'{OA}/works/doi:{quote("10.5555/tail.closed", safe="")}?select={F}': {'id': 'https://openalex.org/W2', 'display_name': 'Tail Flicks in Closed Rooms', 'locations': [
        {'is_oa': False, 'version': 'publishedVersion', 'landing_page_url': 'https://doi.org/10.5555/tail.closed'},
        {'is_oa': True, 'version': 'submittedVersion', 'pdf_url': 'https://arxiv.org/pdf/2302.00009', 'landing_page_url': 'https://arxiv.org/abs/2302.00009'}]},
    'https://arxiv.org/pdf/2302.00009': pdf('arxiv tail'),
    f'{OA}/works/doi:{quote("10.5555/nowhere", safe="")}?select={F}': {'id': 'https://openalex.org/W3', 'display_name': 'Whiskers Behind Paywalls', 'locations': [
        {'is_oa': True, 'version': 'publishedVersion', 'pdf_url': 'https://example.org/whiskers.pdf', 'landing_page_url': 'https://example.org/whiskers'}]},
}
def fetch(url, most=0, seconds=0, headers=None, app=''):
    asked.append(url); body = WEB.get(url)
    if body is None: return {'status': 404, 'type': '', 'bytes': b'', 'url': url, 'name': ''}
    return {'status': 200, 'type': 'application/pdf' if isinstance(body, bytes) else 'application/json', 'bytes': body if isinstance(body, bytes) else json.dumps(body).encode(), 'url': url, 'name': ''}
core.fetch = fetch; verify.hurry(1000)

push(item('p1', 'Purring Networks for Low-Light Detection', 'IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)', 2023, [('Dev', 'Kol')]),
     item('p2', 'Loaf Geometry at Scale', 'International Conference on Machine Learning', 2023, [('Lena', 'Holt')], DOI='10.5555/loaf.icml'),
     item('p3', 'Tail Flicks in Closed Rooms', 'Journal of Feline Studies', 2022, [('Bo', 'Tabby')], DOI='10.5555/tail.closed', type='article-journal'),
     item('p4', 'Whiskers Behind Paywalls', 'Annals of Napping Research', 2021, [('Ada', 'Fenn')], DOI='10.5555/nowhere', type='article-journal'))

# CVPR's, from CVF (through plugin.py's own): put in AppData/bibcat/PDFs and attached, one step
assert core.tools.card(me, 'bibcat', 'find_pdf', {'id': 'p1'}, 'en').startswith('Find a free PDF of "Purring Networks for Low-Light Detection", put it in your files')
got, step = call('find_pdf', {'id': 'p1'})
assert got['found'] and got['as_published'] == 'CVPR 2023' and got['attached'] == 'Purring Networks for Low-Light Detection.pdf' and step, got
f = lib()['p1']['files'][0]; n = core.store.node(f['node'])
assert [c['name'] for c in core.store.crumbs(n)][-3:] == ['AppData', 'bibcat', 'PDFs'] and b''.join(core.store.read(core.db.one('select * from store_objects where id = ?', n['object']))) == pdf('cvf purring'), core.store.crumbs(n)
try: call('find_pdf', {'id': 'p1'}); raise AssertionError('no error')
except ToolError as e: assert e.code == 'bad-args' and 'attached already' in e.message
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and lib()['p1']['files'] == [], r.text
# PMLR's, as OpenAlex knows it was published (not arXiv's, which it also knows)
got, _ = call('find_pdf', {'id': 'p2'}); assert got['as_published'] == 'International Conference on Machine Learning 2023' and got['from'].startswith('https://proceedings.mlr.press/') and 'arxiv' not in got, got
# arXiv's, said: the published one isn't free
got, _ = call('find_pdf', {'id': 'p3'}); assert got['arxiv'] == '2302.00009' and "isn't free" in got['note'] and 'as_published' not in got, got
# none to fetch: where one may be read
got, step = call('find_pdf', {'id': 'p4'}); assert got == {'found': False, 'read_at': 'https://example.org/whiskers.pdf'} and lib()['p4']['files'] == [], got
# one there already by its hash (the CVF one, put back in My files): attached instead of a second copy
again, _ = call('find_pdf', {'id': 'p1'}); assert again['linked_existing_file'] is True and lib()['p1']['files'][0]['node'] == f['node'], again
print('ok')
