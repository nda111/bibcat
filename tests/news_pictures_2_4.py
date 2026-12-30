"""The picture of bibcat 2.4.0's "What's new" (apps/web/public/news/2.4.0-same.webp): the duplicates dialog, with invented papers only
(news_world's people and venues), nothing asked outside. Build first (npm run build), then: uv run python tests/news_pictures_2_4.py"""
import functools, http.server, io, pathlib, re, sys, threading
from PIL import Image
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).parent.parent; sys.path.insert(0, str(ROOT / 'tests'))
from app import Quiet
import news_world as world
OUT = ROOT / 'apps/web/public/news/2.4.0-same.webp'
REAL = re.compile(r'(?i)mask r-cnn|attention is all|dinov|imagenet|resnet|transformer|kaiming|vaswani')
srv = http.server.ThreadingHTTPServer(('localhost', 0), functools.partial(Quiet, directory=str(ROOT / 'apps/web/dist'))); threading.Thread(target=srv.serve_forever, daemon=True).start()
HAVE = """@article{a, title={Purr Frequency as a Signal of Contentment}, author={Marrow, Ilse and Kol, Dev}, year={2017}, journal={Journal of Feline Studies}}
@article{b, title={A Field Guide to Sunbeam Naps}, author={Wren, Iris}, year={2020}, journal={Annals of Napping Research}}
@inproceedings{c, title={Counting Whiskers at Scale}, author={Saito, Yuki and Mensah, Kofi}, year={2025}, booktitle={Proceedings of the Cat Vision Conference}}"""
NEW = """@article{a, title={Purr Frequency as a Signal of Contentment}, author={Marrow, Ilse and Kol, Dev}, year={2017}, journal={Journal of Feline Studies}, volume={12}, pages={41--58}, doi={10.5555/made.1}}
@article{b, title={A Field Guide to Sunbeam Naps}, author={Wren, Iris}, year={2021}, journal={Annals of Napping Research}, volume={3}}
@inproceedings{c, title={Counting Whiskers at Scale}, author={Saito, Yuki and Mensah, Kofi}, year={2025}, booktitle={Proceedings of the Cat Vision Conference}, pages={112--120}}"""
def take(page, bib):
    page.locator('input[type=file]').first.set_input_files([{'name': 'x.bib', 'mimeType': 'text/plain', 'buffer': bib.encode()}])
    pk = page.locator('[data-import]'); pk.wait_for(); pk.get_by_role('button', name=re.compile(r'^Import \d|^Add \d')).last.click()
with sync_playwright() as p:
    ctx = p.chromium.launch(headless=True).new_context(locale='en-US', viewport={'width': 1280, 'height': 800}, device_scale_factor=1); asked, outside = [], []
    world.route(ctx, asked, outside); page = ctx.new_page(); page.on('pageerror', lambda e: print('PAGEERR', e))
    page.goto(f'http://localhost:{srv.server_port}/'); take(page, HAVE); page.locator('[data-import]').wait_for(state='detached'); page.keyboard.press('Escape'); page.wait_for_timeout(600)
    take(page, NEW); d = page.locator('[data-same]'); d.wait_for(); page.wait_for_timeout(900); page.mouse.move(5, 5)
    text = d.inner_text(); assert not REAL.search(text); print(text[:600])
    b = d.bounding_box(); pad = 28; w = b['width'] + 2 * pad; h = b['height'] + 2 * pad
    if w / h < 1.6: w = h * 1.6
    else: h = w / 1.6
    x = max(0, b['x'] + b['width'] / 2 - w / 2); y = max(0, b['y'] + b['height'] / 2 - h / 2)
    im = Image.open(io.BytesIO(page.screenshot(clip={'x': x, 'y': y, 'width': w, 'height': h}))).convert('RGB').resize((800, 500), Image.LANCZOS)
    q = 82
    while True:
        buf = io.BytesIO(); im.save(buf, 'WEBP', quality=q, method=6)
        if buf.tell() < 150_000 or q < 40: break
        q -= 8
    OUT.write_bytes(buf.getvalue()); print(OUT.name, buf.tell(), 'outside:', outside)
