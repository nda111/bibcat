"""Makes bibcat's icons from raw/bibcat.svg (the cat in its gown and cap, drawn in black): the logo the page colours itself, the tab's
icon in bibcat's green, and the installed app's. Only the drawing: no sheet behind it. Run after changing raw/: uv run python apps/assets/icons/make.py"""
import pathlib, re
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
APP = HERE.parents[1] / 'web/public/icons'  # (the installed app's, and the server's pages')
GREEN = '#17703a'  # (--primary in @corecat/ui/themes/bibcat.css)
PAPER = '#ffffff'  # (background_color in app.webmanifest: white, as pdfcat's)

raw = (HERE / 'raw/bibcat.svg').read_text()
inner = re.sub(r'^.*?<svg[^>]*>|</svg>\s*$', '', raw, flags=re.S)
inner = re.sub(r'<title>.*?</title>', '', inner, flags=re.S)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    # (the drawing's own bounds, made square: the file's box has room around it)
    page.set_content(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 768 768"><g id="all">{inner}</g></svg>')
    b = page.evaluate("(() => { const r = document.getElementById('all').getBBox(); return [r.x, r.y, r.width, r.height] })()")
    side = max(b[2], b[3]) * 1.02
    box = f'{b[0] + b[2] / 2 - side / 2:.1f} {b[1] + b[3] / 2 - side / 2:.1f} {side:.1f} {side:.1f}'
    svg = lambda color, size=24: f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="{box}">{inner.replace("#000", color)}</svg>'
    (HERE / 'logo.svg').write_text(svg('currentColor'))
    (HERE / 'cat-32.svg').write_text(svg(GREEN, 32))
    APP.mkdir(parents=True, exist_ok=True)
    (APP / 'logo.svg').write_text(svg('#000'))  # (a mask for the server's pages and the privacy page, in their own colour)
    shapes = svg(GREEN, 100)
    # the drawing by itself (a phone shows it on the app's colour as it starts); and one the system cuts to a shape of its own, with that colour all around
    alone = f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128"><svg x="6" y="6" width="116" height="116" viewBox="{box}">{inner.replace("#000", GREEN)}</svg></svg>'
    maskable = f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128"><rect width="128" height="128" fill="{PAPER}"/><svg x="24" y="24" width="80" height="80" viewBox="{box}">{inner.replace("#000", GREEN)}</svg></svg>'
    EXT = HERE.parents[1] / 'extension/public/icon'  # (the extension's: its toolbar button and the list of extensions)
    EXT.mkdir(parents=True, exist_ok=True)
    for to, art, size in ((APP / 'icon32.png', alone, 32), (APP / 'app-192.png', alone, 192), (APP / 'app-512.png', alone, 512), (APP / 'app-maskable-512.png', maskable, 512),
                          *((EXT / f'{n}.png', alone, n) for n in (16, 32, 48, 128))):
        page.set_viewport_size({'width': size, 'height': size})
        page.set_content(f'<body style="margin:0">{art.replace("width=%s128%s height=%s128%s" % ((chr(34),) * 4), f"width={chr(34)}{size}{chr(34)} height={chr(34)}{size}{chr(34)}", 1)}')
        page.screenshot(path=to, omit_background=True)
    browser.close()
