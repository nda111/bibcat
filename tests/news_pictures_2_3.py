"""The pictures of bibcat 2.3.0's "What's new" (apps/web/public/news): made-up papers, people and places only, nothing asked outside. 800×500,
light. Build first (npm run build), then: uv run python tests/news_pictures_2_3.py"""
import functools, http.server, io, json, pathlib, re, sys, threading, urllib.parse
from PIL import Image
from playwright.sync_api import expect, sync_playwright
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from app import Quiet

ROOT = pathlib.Path(__file__).parent.parent; OUT = ROOT / 'apps/web/public/news'
srv = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=str(ROOT / 'apps/web/dist'))); threading.Thread(target=srv.serve_forever, daemon=True).start()
CATS = 'International Conference on Cat Learning'
W = {d: {'DOI': d, 'title': [t], 'author': [{'given': g, 'family': f} for g, f in who], 'issued': {'date-parts': [[y]]}, 'container-title': v, 'type': k} for d, t, who, y, v, k in (
    ('10.5555/made.1', 'A Field Guide to Sunbeam Naps', [('Iris', 'Wren'), ('Dev', 'Kol')], 2024, ['Workshop on Afternoon Vision'], 'proceedings-article'),
    ('10.5555/made.2', 'Whisker-friendly Doorways', [('Mara', 'Quill')], 2022, ['Lecture Notes in Computer Science', 'Feline Computing – FELCOM 2022'], 'book-chapter'),
    ('10.5555/made.3', 'Purring as a Signal of Contentment', [('Ilse', 'Van Marrow'), ('Oren', 'Vale')], 2023, [CATS], 'proceedings-article'),
    ('10.5555/made.4', 'Scaling Yarn with Patient Paws', [('Lena', 'Stone'), ('Tom', 'Birch')], 2023, [CATS], 'proceedings-article'))}
BIB = """@inproceedings{b, title={Whiskerfriendly Doorways}, author={Quill, Mara}, year={2022}, booktitle={Lecture Notes in Computer Science}, doi={10.5555/made.2}}
@inproceedings{a, title={A Field Guide to Sunbeam Naps}, author={Wren, Iris and Kol, Dev}, year={2024}, doi={10.5555/made.1}}
@inproceedings{c, title={Purring as a Signal of Contentment}, author={Marrow, Ilse and Vale, Oren}, year={2023}, booktitle={International Conference on Cat Learning}, doi={10.5555/made.3}}
@inproceedings{d, title={Scaling Yarn with Patient Paws}, author={Stone, Lena and Birch, Tom}, year={2023}, booktitle={International Conference on Cat Learning}, doi={10.5555/made.4}}"""
outside = []
def answer(route):
    url = urllib.parse.unquote(route.request.url); ok = lambda body: route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps(body))
    w = next((w for d, w in W.items() if d in url), None)
    if 'crossref' in url and w: return ok({**w, 'title': w['title'][0], 'container-title': w['container-title'][0]} if 'transform' in url else {'message': w})
    if 'openalex' in url and 'made.4' in url: return ok({'id': 'https://openalex.org/W4', 'doi': 'https://doi.org/10.5555/made.4', 'display_name': w['title'][0], 'publication_year': 2023, 'type': 'article', 'cited_by_count': 1, 'primary_location': None, 'locations': [{'is_oa': True, 'version': 'publishedVersion', 'pdf_url': 'https://proceedings.mlr.press/v0/made.pdf', 'landing_page_url': None, 'source': None}], 'authorships': [], 'topics': [], 'keywords': [], 'referenced_works': []})
    if 'mlr.press' in url: return route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/pdf'}, body=b'%PDF-1.4 ' + b'x' * 1_840_000)
    if re.search('crossref|datacite|semanticscholar|openalex', url): return route.fulfill(status=404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body='{}')
    outside.append(url); route.abort()
def still(page, name, clip=None):
    im = Image.open(io.BytesIO(page.screenshot(clip=clip))).convert('RGB').resize((800, 500), Image.LANCZOS); buf = io.BytesIO(); im.save(buf, 'WEBP', quality=84, method=6); (OUT / name).write_bytes(buf.getvalue()); print(name, buf.tell())
with sync_playwright() as p:
    ctx = p.chromium.launch(headless=True).new_context(locale='en-US', viewport={'width': 1120, 'height': 700}, device_scale_factor=2); ctx.route(re.compile(r'^https?://(?!localhost).*'), answer)
    page = ctx.new_page(); page.on('pageerror', lambda e: print('PAGEERR', e)); page.goto(f'http://localhost:{srv.server_port}/')
    page.locator('input[type=file]').first.set_input_files([{'name': 'x.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); pk = page.locator('[data-import]'); pk.wait_for(); pk.get_by_role('button', name=re.compile(r'^Import \d|^Add \d')).last.click(); pk.wait_for(state='detached'); page.keyboard.press('Escape'); expect(page.locator('[data-sonner-toast]')).to_have_count(0, timeout=30_000)  # (the import's own notice gone)
    page.locator('[data-item]').filter(has_text='Scaling Yarn').click(); find = page.locator('[data-find-pdf]'); find.scroll_into_view_if_needed(); find.click(); expect(page.locator('[data-attachment]')).to_have_count(1, timeout=30_000); expect(page.get_by_text('PDF attached, as published')).to_be_visible()
    page.locator('[data-attachment]').scroll_into_view_if_needed(); page.mouse.move(5, 5); page.wait_for_timeout(700); still(page, '2.3.0-find-pdf.webp', {'x': 284, 'y': 177, 'width': 836, 'height': 522})
    expect(page.locator('[data-sonner-toast]')).to_have_count(0, timeout=30_000)  # (its notice gone: it'd lie over the next)
    page.keyboard.press('Escape'); page.locator('[data-tools]').get_by_role('button', name='Check references').click(); d = page.get_by_role('dialog'); expect(d.locator('[data-put-all]')).to_contain_text('(3)', timeout=60_000); expect(d.get_by_role('progressbar')).to_have_count(0)
    page.mouse.move(5, 5); page.wait_for_timeout(900); b = d.bounding_box(); h = min(b['height'], b['width'] / 1.6); still(page, '2.3.0-check.webp', {'x': b['x'], 'y': b['y'] + b['height'] - h, 'width': h * 1.6, 'height': h})
assert not outside, outside
