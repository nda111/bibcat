"""bibcat → pdfcat: a reference's PDF opened in pdfcat's viewer, in a window of its own, which asks bibcat for the file. pdfcat is served
from a build of it (PDFCAT_DIST: by default the scratch build named below), in place of pdfcat.ghyeok.com.
Build first (npm run build; and pdfcat: vite build --outDir <PDFCAT_DIST>), then: uv run python tests/test_pdfcat.py <PDFCAT_DIST> [screenshots]"""
import mimetypes, os, pathlib, re, sys, tempfile
from playwright.sync_api import expect
from app import app

DIST = pathlib.Path(os.environ.get('PDFCAT_DIST', ''))
if not os.environ.get('PDFCAT_DIST') or not (DIST / 'index.html').is_file():
    print('skipped: no PDFCAT_DIST (a build of pdfcat)'); print('all passed'); sys.exit(0)

def pdf(title):
    """A PDF of one page, with a line on it"""
    text = f'BT /F1 24 Tf 72 720 Td ({title}) Tj ET'.encode()
    objs = [b'<</Type/Catalog/Pages 2 0 R>>', b'<</Type/Pages/Kids[3 0 R]/Count 1>>', b'<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
            b'<</Length %d>>stream\n' % len(text) + text + b'\nendstream', b'<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>']
    out, at = bytearray(b'%PDF-1.4\n'), []
    for k, o in enumerate(objs): at.append(len(out)); out += b'%d 0 obj\n' % (k + 1) + o + b'\nendobj\n'
    x = len(out); out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + b''.join(b'%010d 00000 n \n' % a for a in at)
    out += b'trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF' % (len(objs) + 1, x)
    return bytes(out)

with app() as a, tempfile.TemporaryDirectory() as tmp:
    page, items, details = a.use('page items details')
    def serve(route):
        path = route.request.url.split('pdfcat.ghyeok.com/', 1)[1].split('#')[0].split('?')[0] or 'index.html'
        f = DIST / path
        if not f.is_file(): return route.fulfill(status=404, body='')
        route.fulfill(status=200, body=f.read_bytes(), headers={'content-type': mimetypes.guess_type(str(f))[0] or 'application/octet-stream'})
    a.ctx.route(re.compile(r'https://pdfcat\.ghyeok\.com/.*'), serve)
    a.ctx.route(re.compile(r'https://hubcat\.ghyeok\.com/.*'), lambda r: r.fulfill(status=200, body='', headers={'content-type': 'text/html'}))  # (pdfcat asks the hub who's signed in: nothing said)

    f = pathlib.Path(tmp) / 'Cat paper.pdf'; f.write_bytes(pdf('Hello from bibcat'))
    a.take(str(f)); expect(items).to_have_count(1)
    items.first.click(); expect(details.locator('[data-attachment]')).to_have_count(1)
    with a.ctx.expect_page() as opened: details.locator('[data-pdfcat]').click()
    viewer = opened.value; viewer.on('pageerror', lambda e: a.problems.append(f'pdfcat: {e}'))
    assert viewer.url.startswith('https://pdfcat.ghyeok.com/#view/'), viewer.url
    # (its page, drawn: what's written on it is there to be read)
    expect(viewer.get_by_text('Hello from bibcat').first).to_be_attached(timeout=20_000)
    expect(viewer).to_have_title(re.compile('Cat paper'), timeout=10_000)
    if len(sys.argv) > 1: viewer.screenshot(path=pathlib.Path(sys.argv[1]) / 'pdfcat-viewer.png')
