"""The organize picture of bibcat 2.4.0's "What's new" (apps/web/public/news/2.4.0-organize.webp; 2.4.0-ask.webp is news_pictures_2_4_cat.py's): askcat's chat
with bibcat on, a scripted model (askcat's own page tests' fake ollama), invented papers only, on a fresh server at 127.0.0.1.
Needs an askcat 1.0.0 copy, set up: `git -C ../askcat archive <1.0.0> | tar -x -C DIR`, then in DIR `uv sync`, `npm ci`,
`npm run build:test -w @askcat/web`, `uv pip install -e <bibcat>/apps/plugin`, and corecat's test hub built into HUB
(`node node_modules/@corecat/client/test-hub/build.mjs --app askcat --out HUB`, plus `_corecat/site.json` = {}).
Run: uv run python tests/news_pictures_2_4_ask.py DIR HUB"""
import functools, http.server, io, json, os, pathlib, re, socket, subprocess, sys, tempfile, threading, time
import httpx
from PIL import Image
from playwright.sync_api import sync_playwright

for name in ('DISPLAY', 'WAYLAND_DISPLAY'): os.environ.pop(name, None)
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASKCAT, HUB_DIR = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
OUT = ROOT / 'apps/web/public/news'
CHROME = pathlib.Path.home() / '.cache/ms-playwright/chromium-1255/chrome-linux64/chrome'
PASSWORD = 'correct horse'
REAL = re.compile(r'(?i)mask r-cnn|attention is all|dinov|imagenet|resnet|transformer|kaiming|vaswani|bert\b')

def free():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

ANSWER = ('You have two papers on sunbeam naps:\n\n'
          '- **A Field Guide to Sunbeam Naps** (Iris Wren, 2021, *Annals of Napping Research*), and you have its PDF.\n'
          '- **Measuring Sunbeam Naps at Home** (Yuki Saito and Kofi Mensah, 2024).\n\n'
          'The field guide finds that housecats follow the sunlight across the floor through the day, and nap longest in the late morning patch. '
          'The 2024 paper measures this at home with a window camera.')
PLAN = ['new: Sleep', 'move: Sunbeam => Sleep', 'rename: misc => Purring', 'file: b3 => Purring', 'tag: b1, b2 => to-read']
class Model(http.server.BaseHTTPRequestHandler):
    last = {}
    def log_message(self, *a): pass
    def _json(self, b):
        raw = json.dumps(b).encode(); self.send_response(200); self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self): self._json({'version': '1', 'models': [{'name': 'm', 'size': 1}], 'data': [{'id': 'm'}]})
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path == '/api/show': return self._json({'capabilities': ['completion', 'tools'], 'model_info': {'x.context_length': 32768}})
        asked = next((m['content'] for m in reversed(b['messages']) if m['role'] == 'user'), '')
        last = max((i for i, m in enumerate(b['messages']) if m['role'] == 'user'), default=0); n = sum(m['role'] == 'tool' for m in b['messages'][last:])
        plan = ([('bibcat_find', {'words': 'sunbeam naps'}), ('bibcat_get', {'id': 'b1'})] if 'sunbeam' in asked
                else [('bibcat_outline', {}), ('bibcat_organize', {'plan': PLAN})] if 'rganize' in asked else [])
        if b.get('tools'): Model.last = b
        self.send_response(200); self.end_headers()
        m = {'role': 'assistant', 'content': '' if n < len(plan) else (ANSWER if 'sunbeam' in asked else 'Done.'),
             **({'tool_calls': [{'function': {'name': plan[n][0], 'arguments': plan[n][1]}}]} if n < len(plan) else {})}
        self.wfile.write((json.dumps({'message': m, 'done': False}) + '\n' + json.dumps({'message': {'role': 'assistant', 'content': ''}, 'done': True, 'done_reason': 'stop', 'eval_count': 3, 'prompt_eval_count': 3}) + '\n').encode())

def serve(handler, port=0):
    s = http.server.ThreadingHTTPServer(('127.0.0.1', port), handler); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
SERVER, HUB_PORT = free(), free()
SRV, HUB = f'http://127.0.0.1:{SERVER}', f'http://hub.csw.localhost:{HUB_PORT}'
serve(functools.partial(Quiet, directory=str(HUB_DIR)), HUB_PORT)
model, web = serve(Model), serve(functools.partial(Quiet, directory=str(ASKCAT / 'apps/web/dist-test')))
home = f'http://askcat.csw.localhost:{web.server_port}/'
data = tempfile.mkdtemp(prefix='bibcat-news-')
pathlib.Path(data, 'config.toml').write_text(f'[askcat]\nollama_url = "http://127.0.0.1:{model.server_port}"\ncontext = 32768\nimage_url = ""\nsearch_url = "http://127.0.0.1:9"\n')
SERVE = f"""
from corecat import config as C
from corecat.server import create_app
import askcat_server.plugin as askcat
import bibcat_server.plugin as bibcat
import uvicorn
async def _all(user, got, words, session, apps=()): return (got, got) if 'rganize' in str(words) else ([], [])
askcat._pick_skills = _all  # (no embedding model here: the organize skill for the organize question only, as meaning would pick it)
uvicorn.run(create_app(C.load({data!r}, port={SERVER}, hub_origins={HUB!r}), apps=[askcat.app, bibcat.app]), host='127.0.0.1', port={SERVER}, log_level='warning')
"""
def item(id, title, year, who, venue='', colls=(), abstract='', files=()):
    names = [{'given': a.split()[0], 'family': a.split()[1]} for a in who]
    return {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'type': 'article-journal', 'title': title, 'author': names, 'issued': {'date-parts': [[year]]}, 'container-title': venue, 'abstract': abstract},
            'tags': [], 'collections': list(colls), 'files': list(files), 'note': '', 'added': 1, 'modified': 1}}
coll = lambda id, name, parent=None: {'kind': 'collection', 'id': id, 'value': {'id': id, 'name': name, 'parent': parent, 'added': 1}}

def crop(page, box, name, pad=24, top=False):
    w, h = box['width'] + 2 * pad, box['height'] + 2 * pad
    if w / h < 1.6: w = h * 1.6
    else: h = w / 1.6
    x, y = max(0, box['x'] + box['width'] / 2 - w / 2), max(0, box['y'] - pad if top else box['y'] + box['height'] / 2 - h / 2)
    im = Image.open(io.BytesIO(page.screenshot(clip={'x': x, 'y': y, 'width': w, 'height': h}))).convert('RGB').resize((800, 500), Image.LANCZOS)
    q = 82
    while True:
        buf = io.BytesIO(); im.save(buf, 'WEBP', quality=q, method=6)
        if buf.tell() < 150_000 or q < 40: break
        q -= 8
    (OUT / name).write_bytes(buf.getvalue()); print(name, buf.tell())

env = {**os.environ, 'CORECAT_NO_UPDATES': '1', 'CORECAT_NO_MDNS': '1', 'CORECAT_NO_TAILSCALE': '1', 'CORECAT_NO_DIALOG': '1'}
server = p = None
try:
    server = subprocess.Popen([str(ASKCAT / '.venv/bin/python'), '-c', SERVE], cwd=str(ASKCAT), env=env)
    for _ in range(300):
        try: httpx.get(f'{SRV}/api/core/server'); break
        except httpx.HTTPError: time.sleep(.1)
    boss = httpx.Client(base_url=SRV)
    boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}); boss.post('/api/core/login', json={'username': 'boss', 'password': PASSWORD})
    pdf = b'%PDF-1.7 sunbeams'; import hashlib; h = hashlib.sha256(pdf).hexdigest(); boss.put(f'/api/bibcat/files/{h}', content=pdf).raise_for_status()
    ops = [coll('k1', 'Sunbeam'), coll('k2', 'misc'),
           item('b1', 'A Field Guide to Sunbeam Naps', 2021, ['Iris Wren'], 'Annals of Napping Research', ['k1'], 'We follow housecats through the day and find that they move with the sunlight across the floor, napping longest in the late morning patch.', [{'hash': h, 'name': 'sunbeam.pdf', 'size': len(pdf)}]),
           item('b2', 'Measuring Sunbeam Naps at Home', 2024, ['Yuki Saito', 'Kofi Mensah'], 'Journal of Feline Studies', ['k1'], 'A window camera measures nap length against the sun.'),
           item('b3', 'Purr Frequency as a Signal of Contentment', 2017, ['Ilse Marrow', 'Dev Kol'], 'Journal of Feline Studies'),
           item('b4', 'Chirps and Trills at Scale', 2022, ['Noor Haddad'], 'Purr Letters', ['k2']),
           item('b5', 'Counting Whiskers at Scale', 2025, ['Yuki Saito', 'Kofi Mensah'], 'Proceedings of the Cat Vision Conference', ['k2'])]
    boss.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{k}', 'body': c} for k, c in enumerate(ops)]}).raise_for_status()
    p = sync_playwright().start(); browser = p.chromium.launch(executable_path=str(CHROME))
    ctx = browser.new_context(locale='en-US', color_scheme='light', viewport={'width': 1280, 'height': 800})
    ctx.add_init_script(f"if (location.href.startsWith({json.dumps(home)})) localStorage.setItem('askcat:hub', {json.dumps(HUB)})")
    page = ctx.new_page(); page.set_default_timeout(20_000); page.on('pageerror', lambda e: print('PAGEERR', e)); page.goto(home)
    try: page.wait_for_selector('#connect', timeout=8000)
    except Exception: page.screenshot(path=os.environ.get('SHOT', '/dev/null')); print(page.content()[:1500]); raise
    page.click('#connect'); page.wait_for_url(lambda u: u.startswith(f'{HUB}/connect/')); page.wait_for_load_state('load')
    page.fill('#server', SRV); page.click('button'); page.wait_for_url(lambda u: u.startswith(SRV))
    page.wait_for_selector('#username', state='visible'); page.fill('#username', 'boss'); page.fill('#password', PASSWORD); page.keyboard.press('Enter')
    page.wait_for_url(lambda u: u.startswith(f'{SRV}/connect?')); page.wait_for_selector('#go', state='visible'); page.click('#go'); page.wait_for_url(lambda u: u.startswith(home)); page.wait_for_selector('#ask')
    end = time.monotonic() + 20
    while not page.evaluate("document.querySelector('#model')?.textContent.trim() === 'm'"): assert time.monotonic() < end; time.sleep(.05)
    def ask(words, card=None):
        page.fill('#ask', words); page.keyboard.press('Enter'); page.locator('#stop').wait_for(); end = time.monotonic() + 30
        while page.locator('#stop').count() and time.monotonic() < end:
            c = page.locator('[data-ask]:not([data-ask=bibcat_organize]) [data-say=once]:not([disabled])')
            if c.count(): c.first.click()
            if card and page.locator(f'[data-ask={card}]').count(): return page.locator(f'[data-ask={card}]')
            time.sleep(.1)
    ask('Which of my papers are about sunbeam naps?'); page.locator('#stop').wait_for(state='detached'); page.wait_for_timeout(800); page.mouse.move(5, 5)
    told = [m['content'] for m in Model.last.get('messages') or [] if m['role'] == 'tool']
    if not any('Sunbeam' in t for t in told):
        page.screenshot(path=os.environ.get('SHOT', '/dev/null')); print([t['function']['name'] for t in Model.last.get('tools') or []][:60]); raise AssertionError(told)
    page.get_by_text(re.compile('looked 2 times')).first.click(); page.wait_for_timeout(700); page.mouse.move(5, 5)
    turns = page.locator('#turns'); text = turns.inner_text(); assert not REAL.search(text), text; print(text[:400])
    bs = [b for b in (e.bounding_box() for e in turns.locator(':scope > *').all()) if b and b['height'] > 0]
    x0, y0 = min(b['x'] for b in bs), min(b['y'] for b in bs); x1, y1 = max(b['x'] + b['width'] for b in bs), max(b['y'] + b['height'] for b in bs)
    # (the answer's picture is the command window's now: news_pictures_2_4_cat.py)
    page.click('#new') if page.locator('#new').count() else None; page.wait_for_timeout(500)
    card = ask('Organize my library by topic, please.', 'bibcat_organize'); assert card, 'no organize card'
    card.wait_for(); page.wait_for_timeout(900); page.mouse.move(5, 5)
    text = card.inner_text(); assert not REAL.search(text), text; print(text[:600])
    crop(page, card.bounding_box(), '2.4.0-organize.webp')
finally:
    if p: p.stop()
    if server: server.terminate(); server.wait(10)
