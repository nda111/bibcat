"""What the web app's tests share: the built page (apps/web/dist) in Chromium, served here, with what Crossref and DataCite answer
(and Semantic Scholar, searched) recorded (tests/files: no network is needed, and nothing else may be asked for). Each test starts with
a browser of its own."""
import contextlib, functools, http.server, json, pathlib, re, sys, tempfile, threading
from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = ROOT / 'tests/files'
shots = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def recorded(url):
    """What the registries said, as kept in tests/files (crossref-<doi>.json, datacite-<doi>.json; / as -); None: not found"""
    # (searched for: what each said of "deep residual learning", whatever's asked)
    if re.match(r'https://api\.crossref\.org/works\?query', url): return (FILES / 'crossref-search.json').read_text()
    if re.match(r'https://api\.semanticscholar\.org/graph/v1/paper/search\?', url): return (FILES / 'semantic-search.json').read_text()
    m = re.match(r'https://api\.(crossref|datacite)\.org/(?:works/|dois/application/vnd\.citationstyles\.csl\+json/)([^?]+?)(?:/transform/.*)?$', url)
    if not m or (m[1] == 'crossref' and '/transform/' not in url): return None  # (what's kept is CSL, as the transform gives it; not the API's own form)
    from urllib.parse import unquote
    name = f'{m[1]}-{unquote(m[2]).replace("/", "-")}.json'.lower()  # (DOIs: either case, as the registries take them)
    f = next((f for f in FILES.iterdir() if f.name.lower() == name), None)
    return f.read_text() if f else None


class App:
    def __init__(self, ctx, url, drawn=True):
        self.ctx, self.problems, self.asked = ctx, [], []
        self.page = page = ctx.new_page()
        page.on('pageerror', lambda e: (self.problems.append(str(e)), print('page error:', str(e)[:600], flush=True)))
        # (a registry not having a DOI is said by the browser too: that's no trouble; nor pdfcat's extension not being there, asked of at a
        # bibcat of one's own (its hello.json), as the browser says of that too)
        page.on('console', lambda m: (self.problems.append(m.text), print(m.type, m.text[:600], flush=True)) if m.type == 'error' and '(Not Found)' not in m.text and not m.location.get('url', '').startswith('chrome-extension://') else None)
        page.goto(url)
        # (drawn, and corecat's loading circle gone: what's pressed from here is the app's)
        if drawn: page.locator('main header').first.wait_for(timeout=20_000); page.locator('.corecat-loading').first.wait_for(state='detached', timeout=20_000)
        self.items = page.locator('[data-item]:not(.corecat-lifted *):not([role=menu] *)')  # (not the copy corecat's drag carries, or lands, of a row; nor a menu's rows, which corecat 1.7 marks data-item too)
        self.picker = page.locator('input[type=file]').first
        self.details = page.locator('[data-details]')
        self.dialog = page.get_by_role('dialog')

    def use(self, names): return [getattr(self, n) for n in names.split()]
    def shot(self, name):
        if shots: self.page.wait_for_timeout(500); self.page.screenshot(path=shots / f'{name}.png')
    def button(self, name): return self.page.get_by_role('button', name=name, exact=True)
    def titles(self): return [i.locator('[data-cell=title] [data-title]').get_attribute('data-title') for i in self.items.all()]
    def take(self, files):
        """Files imported (of several references: all of them, as the dialog has them checked to begin with)"""
        self.picker.set_input_files(files); picker = self.page.locator('[data-import]')
        try: picker.wait_for(timeout=2500)
        except Exception: return
        picker.get_by_role('button', name=re.compile('개 가져오기$')).click(); picker.wait_for(state='detached')
    def apart(self):
        """Those the library has already, added apart after all (another edition): for all, in the dialog that asks (task 63)"""
        same = self.page.locator('[data-same]'); same.locator('[data-same-all]').get_by_role('radio', name='따로 추가').click(); same.locator('[data-same-go]').click(); expect(same).to_have_count(0)
    def add(self, text):
        expect(self.dialog).to_have_count(0)  # (the one before gone first: what's typed is for the new one)
        self.page.keyboard.press('n'); self.dialog.get_by_role('textbox').fill(text); self.dialog.get_by_role('button', name='추가', exact=True).click()
        # (one the library has already, added again as the test means to: apart, as another edition)
        same = self.page.locator('[data-same]')
        for _ in range(100):
            if same.count(): self.apart(); break
            if not self.dialog.count(): break
            self.page.wait_for_timeout(50)


@contextlib.contextmanager
def app(**device):
    """Without trouble in its console, nor any request outside the page's own but to the registries, or the test fails"""
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        srv = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=ROOT / 'apps/web/dist'))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        ctx = p.chromium.launch_persistent_context(f'{tmp}/profile', channel='chromium', headless=True, locale='ko-KR', permissions=['clipboard-read', 'clipboard-write'], **(device or {'viewport': {'width': 1400, 'height': 860}}))
        a = None
        def answer(route):
            url = route.request.url; a.asked.append(url)
            body = recorded(url)
            route.fulfill(status=200 if body else 404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=body or '{}')
        def elsewhere(route): a.problems.append(f'asked elsewhere: {route.request.url}'); route.abort()
        # (the last added is tried first)
        ctx.route(re.compile(r'^https?://(?!localhost).*'), elsewhere)
        ctx.route(re.compile(r'https://api\.(crossref|datacite)\.org/.*'), answer)
        ctx.route(re.compile(r'https://api\.semanticscholar\.org/graph/v1/paper/search\?.*'), answer)
        a = App(ctx, f'http://localhost:{srv.server_port}/')
        yield a
        ctx.close()
        assert not a.problems, a.problems
    print('all passed')
