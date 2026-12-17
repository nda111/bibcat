"""The pictures of bibcat's "What's new" (apps/web/public/news), made from a made-up world of papers (news_world.py): nothing real in them,
nothing asked outside. 800×500, light; webp stills, and a short silent webm made by the browser itself (a canvas recorded).
Build first (npm run build), then: uv run python tests/news_pictures.py"""
import base64, functools, http.server, io, json, pathlib, re, sys, threading, urllib.parse
from PIL import Image
from playwright.sync_api import expect, sync_playwright
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from app import Quiet
import news_world as world

ROOT = pathlib.Path(__file__).parent.parent; OUT = ROOT / 'apps/web/public/news'
srv = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=str(ROOT / 'apps/web/dist'))); threading.Thread(target=srv.serve_forever, daemon=True).start()
REAL = re.compile(r'(?i)mask r-cnn|attention is all|dinov|imagenet|resnet|transformer|kaiming|vaswani')

def fit(img):
    w, h = img.size; t = int(w * 10 / 16)
    img = img.crop((0, 0, w, t)) if t <= h else img.crop(((w - int(h * 1.6)) // 2, 0, (w - int(h * 1.6)) // 2 + int(h * 1.6), h))
    return img.resize((800, 500), Image.LANCZOS)
def still(page, name):
    im = fit(Image.open(io.BytesIO(page.screenshot(clip=page.locator('[data-related]').bounding_box()))).convert('RGB')); q = 82
    while True:
        buf = io.BytesIO(); im.save(buf, 'WEBP', quality=q, method=6)
        if buf.tell() < 150_000 or q < 40: break
        q -= 8
    (OUT / name).write_bytes(buf.getvalue()); print(name, buf.tell())
def plain(page):
    text = page.locator('[data-related]').inner_text(); assert not REAL.search(text), REAL.search(text)

with sync_playwright() as p:
    ctx = p.chromium.launch(headless=True).new_context(locale='en-US', viewport={'width': 1280, 'height': 800}); asked, outside = [], []
    world.route(ctx, asked, outside); page = ctx.new_page(); r = page.locator('[data-related]'); page.on('pageerror', lambda e: print('PAGEERR', e))
    page.goto(f'http://localhost:{srv.server_port}/'); page.locator('input[type=file]').first.set_input_files([{'name': 'x.bib', 'mimeType': 'text/plain', 'buffer': world.BIB.encode()}])
    pk = page.locator('[data-import]'); pk.wait_for(); pk.get_by_role('button', name=re.compile(r'^Import \d|^Add \d')).last.click(); pk.wait_for(state='detached'); page.keyboard.press('Escape'); page.wait_for_timeout(600)
    # 1: the list
    page.mouse.move(5, 5); page.locator('[data-item]').filter(has_text='Purr Frequency').click(); page.wait_for_timeout(400); page.locator('[data-open-related]').click(); page.mouse.move(5, 5)
    expect(r.locator('[data-work]').first).to_be_visible(timeout=20_000); page.wait_for_timeout(1500); plain(page); still(page, '2.2.0-related.webp')
    # 3: the field
    r.locator('[data-to=field]').click(); expect(r.locator('[data-view=field][data-ready]')).to_be_visible(timeout=30_000); page.wait_for_timeout(2500); page.mouse.move(5, 5); plain(page); still(page, '2.2.0-field.webp')
    # 2: by time, sliding back and on
    r.locator('[data-to=time]').click(); expect(r.locator('[data-view=time][data-ready]')).to_be_visible(timeout=20_000); page.wait_for_timeout(1500); page.mouse.move(5, 5); plain(page)
    box = r.bounding_box(); cdp = ctx.new_cdp_session(page); got = []
    cdp.on('Page.screencastFrame', lambda e: (got.append((e['metadata']['timestamp'], e['data'])), cdp.send('Page.screencastFrameAck', {'sessionId': e['sessionId']})))
    cdp.send('Page.startScreencast', {'format': 'jpeg', 'quality': 90}); page.wait_for_timeout(700)
    for way, wait in (('past', 1300), ('past', 1300), ('future', 1300), ('future', 1500)): r.locator(f'[data-end={way}]').click(); page.mouse.move(5, 5); page.wait_for_timeout(wait)
    cdp.send('Page.stopScreencast'); page.wait_for_timeout(200); t0 = got[0][0]; frames = []
    for t, d in got:
        im = fit(Image.open(io.BytesIO(base64.b64decode(d))).convert('RGB').crop((int(box['x']), int(box['y']), int(box['x'] + box['width']), int(box['y'] + box['height'])))); buf = io.BytesIO(); im.save(buf, 'JPEG', quality=88)
        frames.append((round((t - t0) * 1000), 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()))
    rec = ctx.new_page(); rec.goto('about:blank')
    webm = rec.evaluate("""async (frames) => {
      const c = document.createElement('canvas'); c.width = 800; c.height = 500; document.body.append(c); const g = c.getContext('2d')
      const imgs = await Promise.all(frames.map(([t, u]) => new Promise((ok) => { const i = new Image(); i.onload = () => ok([t, i]); i.src = u })))
      g.drawImage(imgs[0][1], 0, 0)
      const r = new MediaRecorder(c.captureStream(30), { mimeType: 'video/webm;codecs=vp9', videoBitsPerSecond: 650000 }), parts = []
      r.ondataavailable = (e) => parts.push(e.data); const done = new Promise((ok) => r.onstop = ok); r.start(); const start = performance.now()
      for (const [t, i] of imgs) { while (performance.now() - start < t) await new Promise((f) => requestAnimationFrame(f)); g.drawImage(i, 0, 0) }
      await new Promise((f) => setTimeout(f, 400)); r.stop(); await done
      const buf = new Uint8Array(await new Blob(parts).arrayBuffer()); let s = ''; for (const x of buf) s += String.fromCharCode(x); return btoa(s) }""", frames)
    (OUT / '2.2.0-time.webm').write_bytes(base64.b64decode(webm)); print('2.2.0-time.webm', len(base64.b64decode(webm)), len(frames), 'frames'); rec.close()
    Image.open(io.BytesIO(base64.b64decode(frames[len(frames) // 3][1].split(',')[1]))).save('/tmp/news-time-frame.png') if False else None
    page.keyboard.press('Escape'); page.wait_for_timeout(600)
    # 4: from pdfcat: a paper known by its arXiv number only, shown, not added
    page.mouse.move(5, 5); page.evaluate('(h) => { location.hash = h }', '#related=' + urllib.parse.quote(json.dumps({'type': 'article', 'title': '', 'number': 'arXiv:2501.01234'})))
    expect(r.locator('[data-add-this]')).to_be_visible(timeout=20_000); r.locator('[data-to=list]').click(); page.mouse.move(5, 5); expect(r.locator('[data-work]').first).to_be_visible(timeout=20_000); page.wait_for_timeout(1500); plain(page); still(page, '2.2.0-pdfcat.webp')
    assert not outside, outside
    print('asked OpenAlex (made up)', len(asked), 'times; nothing else')
