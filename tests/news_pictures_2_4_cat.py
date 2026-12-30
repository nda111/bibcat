"""Two pictures of bibcat 2.4.0's "What's new": askcat's command window in bibcat, opened about two picked references, its scope chips
and suggestions, the cat with the mortarboard (apps/web/public/news/2.4.0-cat.webp); and its answer about them (2.4.0-ask.webp). Invented papers only (news_world's people and
venues); askcat stood in for (as test_hub.py's); a fresh server at 127.0.0.1; nothing asked outside.
Build first (npm run build), then: uv run python tests/news_pictures_2_4_cat.py"""
import functools, http.server, io, json, os, pathlib, re, socket, subprocess, sys, tempfile, threading, time
import httpx
from PIL import Image
from playwright.sync_api import expect, sync_playwright

for name in ('DISPLAY', 'WAYLAND_DISPLAY'): os.environ.pop(name, None)
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / 'tests'))
from app import Quiet
OUT, ANSWER_OUT = ROOT / 'apps/web/public/news/2.4.0-cat.webp', ROOT / 'apps/web/public/news/2.4.0-ask.webp'
REAL = re.compile(r'(?i)mask r-cnn|attention is all|dinov|imagenet|resnet|transformer|kaiming|vaswani|bert\b|goodfellow')
PASSWORD = 'correct horse'
def free():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]
SERVER, HUB_PORT = free(), free()
SRV, HUB = f'http://127.0.0.1:{SERVER}', f'http://hub.csw.localhost:{HUB_PORT}'
hub_out = pathlib.Path(tempfile.mkdtemp(prefix='bibcat-hub-'))
subprocess.run(['node', 'node_modules/@corecat/client/test-hub/build.mjs', '--app', 'bibcat', '--out', str(hub_out)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
               env={**os.environ, 'PATH': f"{ROOT / '.venv/bin'}:{os.environ['PATH']}"})
(hub_out / '_corecat').mkdir(); (hub_out / '_corecat/site.json').write_text('{}')
for d, port in ((hub_out, HUB_PORT), (ROOT / 'apps/web/dist', 0)):
    s = http.server.ThreadingHTTPServer(('127.0.0.1' if port else 'localhost', port), functools.partial(Quiet, directory=str(d))); threading.Thread(target=s.serve_forever, daemon=True).start()
home = f'http://localhost:{s.server_port}/'
data = tempfile.mkdtemp(prefix='bibcat-news-')
ANSWER = ('Both are about where housecats nap through the day.\n\n'
          '- **A Field Guide to Sunbeam Naps** (Wren, 2021) follows cats as the sunlight moves across the floor: they nap longest in the late morning patch.\n'
          '- **Measuring Sunbeam Naps at Home** (Saito and Mensah, 2024) measures the same with a window camera, and finds naps follow the sun within minutes.\n\n'
          'The second confirms the first at home, over a longer time.')
SERVE = f"""
from corecat import App, config as C
from corecat.server import create_app
import bibcat_server.plugin as bibcat
import uvicorn
ANSWER = {ANSWER!r}
askcat = App(name='askcat', version='1.0.0', provides=['ask'])
@askcat.provide('ask')
class Asker:
    def __init__(self, core): pass
    def ready(self, user): return {{'ready': True, 'model': 'tiny'}}
    def start(self, asking): asking.lent.close(); return {{'run': 'r1', 'chat': 'c1'}}
    def state(self, user, app, run, after, tafter): return {{'at': 1, 'text': ANSWER[after:], 'done': True}}
    def stop(self, user, app, run): pass
    def approve(self, user, app, run, card, say, words): return True
    def picture(self, user, app, data, type): return {{'file': 'p'}}
uvicorn.run(create_app(C.load({data!r}, port={SERVER}, hub_origins={HUB!r}), apps=[bibcat.app, askcat]), host='127.0.0.1', port={SERVER}, log_level='warning')
"""
item = lambda id, title, year, who, venue, colls=(): {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'type': 'article-journal', 'title': title, 'author': [{'given': a.split()[0], 'family': a.split()[1]} for a in who],
    'issued': {'date-parts': [[year]]}, 'container-title': venue}, 'tags': [], 'collections': list(colls), 'files': [], 'note': '', 'added': year, 'modified': 1}}
coll = lambda id, name: {'kind': 'collection', 'id': id, 'value': {'id': id, 'name': name, 'parent': None, 'added': 1}}
LIB = [coll('k1', 'Sleep'), coll('k2', 'Purring'),
       item('a1', 'A Field Guide to Sunbeam Naps', 2021, ['Iris Wren'], 'Annals of Napping Research', ['k1']),
       item('a2', 'Measuring Sunbeam Naps at Home', 2024, ['Yuki Saito', 'Kofi Mensah'], 'Journal of Feline Studies', ['k1']),
       item('a3', 'Purr Frequency as a Signal of Contentment', 2017, ['Ilse Marrow', 'Dev Kol'], 'Journal of Feline Studies', ['k2']),
       item('a4', 'Chirps and Trills at Scale', 2022, ['Noor Haddad'], 'Purr Letters', ['k2']),
       item('a5', 'Counting Whiskers at Scale', 2025, ['Yuki Saito', 'Kofi Mensah'], 'Proceedings of the Cat Vision Conference'),
       item('a6', 'Tail Posture Across Breeds', 2019, ['Lena Holt'], 'Transactions on Whisker Science'),
       item('a7', 'Loaf Position and Room Warmth', 2023, ['Bo Moss', 'Ada Fenn'], 'Annals of Napping Research', ['k1'])]
server = subprocess.Popen([str(ROOT / '.venv/bin/python'), '-c', SERVE], cwd=str(ROOT), env={**os.environ, 'CORECAT_NO_UPDATES': '1', 'CORECAT_NO_MDNS': '1', 'CORECAT_NO_TAILSCALE': '1', 'CORECAT_NO_DIALOG': '1'})
try:
    for _ in range(150):
        try:
            if httpx.get(f'{SRV}/api/core/hello').status_code == 200: break
        except httpx.HTTPError: pass
        time.sleep(0.2)
    boss = httpx.Client(base_url=SRV); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status(); boss.post('/api/core/login', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
    boss.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{k}', 'body': c} for k, c in enumerate(LIB)]}).raise_for_status()
    with sync_playwright() as p:
        ctx = p.chromium.launch(headless=True).new_context(locale='en-US', color_scheme='light', viewport={'width': 1280, 'height': 800})
        ok = re.compile(r'^https?://(localhost|127\.0\.0\.1|hub\.csw\.localhost)[:/]'); outside = []
        ctx.route(re.compile(r'^https?://.*'), lambda r: r.continue_() if ok.match(r.request.url) else (outside.append(r.request.url), r.abort()))
        ctx.add_init_script(f"if (location.href.startsWith({json.dumps(home)})) localStorage.setItem('bibcat:hub', {json.dumps(HUB)})")
        page = ctx.new_page(); page.goto(home)
        page.click('#btn-account'); page.wait_for_selector('#account-connect', state='visible'); page.click('#account-connect')
        page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load'); page.fill('#server', SRV); page.click('button')
        page.wait_for_url(lambda u: u.startswith(SRV), timeout=15_000)
        for _ in range(100):
            if page.url.startswith(home): break
            try:
                if page.locator('#username').is_visible(): page.fill('#username', 'boss'); page.fill('#password', PASSWORD); page.keyboard.press('Enter'); page.wait_for_timeout(800)
                elif page.locator('#go').is_visible(): page.click('#go', timeout=2000)
            except Exception: pass
            page.wait_for_timeout(200)
        items = page.locator('[data-item]:not(.corecat-lifted *):not([role=menu] *)'); expect(items).to_have_count(7, timeout=15_000)
        page.locator('[data-command-cat]').wait_for()
        items.filter(has_text='A Field Guide to Sunbeam Naps').click(); items.filter(has_text='Measuring Sunbeam Naps').click(modifiers=['ControlOrMeta'])
        page.mouse.move(640, 790); page.wait_for_timeout(400); page.keyboard.press('Control+k')
        box = page.locator('[data-command-box]'); box.wait_for(); expect(page.locator('[data-command-scope="picked"]')).to_have_attribute('aria-checked', 'true')
        page.keyboard.type('Check these, and fill in what they lack'); page.wait_for_timeout(900)
        text = page.locator('body').inner_text(); assert not REAL.search(text), REAL.search(text)
        im = Image.open(io.BytesIO(page.screenshot())).convert('RGB').resize((800, 500), Image.LANCZOS)
        q = 82
        while True:
            buf = io.BytesIO(); im.save(buf, 'WEBP', quality=q, method=6)
            if buf.tell() < 150_000 or q < 40: break
            q -= 8
        OUT.write_bytes(buf.getvalue()); print(OUT.name, buf.tell(), 'outside:', outside)
        # (asked: the answer, in the window, about them)
        page.keyboard.press('Control+a'); page.keyboard.type('What are these two about?'); page.keyboard.press('Enter')
        page.locator('[data-command-answer]').wait_for(); expect(page.locator('[data-command-answer]')).to_contain_text('window camera'); page.mouse.move(640, 790); page.wait_for_timeout(900)
        text = page.locator('body').inner_text(); assert not REAL.search(text), REAL.search(text)
        im = Image.open(io.BytesIO(page.screenshot())).convert('RGB').resize((800, 500), Image.LANCZOS)
        q = 82
        while True:
            buf = io.BytesIO(); im.save(buf, 'WEBP', quality=q, method=6)
            if buf.tell() < 150_000 or q < 40: break
            q -= 8
        ANSWER_OUT.write_bytes(buf.getvalue()); print(ANSWER_OUT.name, buf.tell(), 'outside:', outside)
finally:
    server.terminate(); server.wait(10)
