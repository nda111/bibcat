"""Checking references (pdfcat's check: the registries stubbed here), from the tools and from a reference's menu, and what's found taken
over; the tools folded away, and kept so; the section looked at kept over a reload; collections picked with Ctrl and deleted together; a
menu closed by a click that does nothing else; the advanced search's conditions; a reference's details told on hover, under its row.
Build first (npm run build), then: uv run python tests/test_more.py [folder for screenshots]"""
import json, pathlib, re, sys, tempfile
from playwright.sync_api import expect
from app import app

BIB = r"""
@inproceedings{he,
  title={Deep Residual Learning for Image Recognition}, author={He, Kaiming and Zhang, Xiangyu and Ren, Shaoqing and Sun, Jian},
  booktitle={CVPR}, year={2012}, doi={10.1109/CVPR.2016.90}
}
@article{fake,
  title={A Wholly Imagined Study of Nothing in Particular}, author={Nobody, Some}, journal={Journal of Nowhere}, year={2021}
}
@article{bert,
  title={BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding}, author={Devlin, Jacob and Chang, Ming-Wei}, journal={NAACL}, year={2019}
}
@misc{hf,
  title={Transformers documentation}, author={{Hugging Face}}, year={2024}, url={https://huggingface.co/docs/transformers}
}
"""
HE = {'DOI': '10.1109/CVPR.2016.90', 'title': ['Deep Residual Learning for Image Recognition'], 'type': 'proceedings-article', 'container-title': ['2016 IEEE Conference on Computer Vision and Pattern Recognition (CVPR)'],
      'issued': {'date-parts': [[2016]]}, 'author': [{'given': 'Kaiming', 'family': 'He'}, {'given': 'Xiangyu', 'family': 'Zhang'}, {'given': 'Shaoqing', 'family': 'Ren'}, {'given': 'Jian', 'family': 'Sun'}]}
BERT = {'DOI': '10.18653/v1/N19-1423', 'title': ['BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding'], 'type': 'proceedings-article', 'container-title': ['NAACL'],
        'issued': {'date-parts': [[2019]]}, 'author': [{'given': 'Jacob', 'family': 'Devlin'}, {'given': 'Ming-Wei', 'family': 'Chang'}]}

with app() as a, tempfile.TemporaryDirectory() as tmp:
    page, items, details, dialog = a.use('page items details dialog')
    side = lambda name: page.locator('[data-section=collection]', has_text=name)
    def registry(route):
        url = route.request.url; a.asked.append(url)
        ok = lambda body: route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps(body))
        if 'api.crossref.org/works/10.1109' in url: return ok({'message': HE})
        if 'api.crossref.org/works?' in url: return ok({'message': {'items': [BERT] if 'BERT' in url else []}})
        if 'semanticscholar' in url: return route.fulfill(status=404, headers={'access-control-allow-origin': '*'}, body='{}')
        if 'api.datacite.org/dois?' in url: return ok({'data': []})
        route.fulfill(status=404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body='{}')
    a.ctx.route(re.compile(r'https://api\.(crossref\.org|datacite\.org|semanticscholar\.org)/.*'), registry)
    page.evaluate("1")
    f = pathlib.Path(tmp) / 'three.bib'; f.write_text(BIB); a.take(str(f)); expect(items).to_have_count(4)

    # checked from the tools: one as it is, one with another year than it has, one there's none of; what's found taken over
    tools = page.locator('[data-tools]')
    tools.get_by_role('button', name='참고문헌 검증').click(); v = dialog
    expect(v.locator('[data-verdict-of=confirmed]')).to_have_count(1, timeout=30_000); expect(v.locator('[data-verdict-of=differs]')).to_have_count(1, timeout=30_000)
    expect(v.locator('[data-verdict-of=missing]')).to_have_count(1, timeout=30_000); a.shot('more-verify')
    # (a web page: not looked for, said why; and nothing about it was asked)
    hf = v.locator('[data-ref]', has_text='Transformers documentation'); expect(hf).to_have_attribute('data-verdict-of', 'unsure'); expect(hf.locator('[data-remark]')).to_contain_text('웹 페이지')
    assert not any('Transformers' in u and 'documentation' in u for u in a.asked), a.asked
    he = v.locator('[data-ref]', has_text='Deep Residual'); expect(he.locator('[data-field=year][data-differs]')).to_have_count(1)
    he.get_by_role('button', name='찾은 정보로 고치기').click(); expect(v.locator('[data-verdict-of=confirmed]')).to_have_count(2)
    page.keyboard.press('Escape'); expect(dialog).to_have_count(0)
    items.filter(has_text='Deep Residual').click(); expect(details.locator('[data-field=issued]')).to_have_value(re.compile('2016'))
    page.keyboard.press('Escape')
    # one, from its menu
    items.filter(has_text='BERT').click(button='right'); page.get_by_role('menuitem', name=re.compile('이 참고문헌 검증')).click()
    expect(dialog.locator('[data-ref]')).to_have_count(1); expect(dialog.locator('[data-verdict-of=confirmed]')).to_have_count(1, timeout=30_000); page.keyboard.press('Escape'); expect(dialog).to_have_count(0)

    # what's found is kept with them: a medal for those confirmed, after a reload too; one changed since: no longer
    medals = page.locator('[data-item] [data-verdict=confirmed]'); expect(medals).to_have_count(2)
    page.reload(); expect(items).to_have_count(4); expect(medals).to_have_count(2); a.shot('more-medals')
    items.filter(has_text='BERT').click(); t = details.locator('input[data-field=title]'); t.fill('BERT: Pre-training of Deep Bidirectional Transformers'); t.press('Tab'); page.keyboard.press('Escape')
    expect(medals).to_have_count(1)
    # (any of what it says of itself changed, its volume say: no longer either)
    items.filter(has_text='Deep Residual').click(); v = details.locator('input[data-field=volume]'); v.fill('7'); v.press('Tab'); page.keyboard.press('Escape')
    expect(medals).to_have_count(0)
    tools.get_by_role('button', name='참고문헌 검증').click(); expect(dialog.locator('[data-verdict-of=confirmed]')).to_have_count(2, timeout=30_000); page.keyboard.press('Escape'); expect(dialog).to_have_count(0); expect(medals).to_have_count(2)
    # the report: as HTML here
    tools.get_by_role('button', name='참고문헌 검증').click(); expect(dialog.locator('[data-ref]')).to_have_count(4)
    expect(dialog.locator('[data-verdict-of=confirmed]')).to_have_count(2, timeout=30_000)
    dialog.get_by_role('button', name='보고서 내보내기').click(); report = page.get_by_role('dialog', name='보고서 내보내기')
    report.get_by_role('radio', name='HTML').click()
    with page.expect_download() as got: report.get_by_role('button', name='내보내기', exact=True).click()
    html = pathlib.Path(got.value.path()).read_text(); assert '참고문헌 검증 보고서' in html and 'Deep Residual' in html and 'bibcat' in html, html[:300]
    expect(report).to_have_count(0)
    # (and as a PDF: set in the fonts it has (Korean too), each page numbered)
    dialog.get_by_role('button', name='보고서 내보내기').click(); report.get_by_role('radio', name='PDF').click()
    with page.expect_download(timeout=60_000) as got: report.get_by_role('button', name='내보내기', exact=True).click()
    made = pathlib.Path(got.value.path()).read_bytes(); assert made.startswith(b'%PDF-') and len(made) > 5000, made[:200]; (pathlib.Path(sys.argv[1]) / 'report.pdf').write_bytes(made) if len(sys.argv) > 1 else None
    expect(report).to_have_count(0); page.keyboard.press('Escape'); expect(dialog).to_have_count(0)
    # one going on, its window closed: at the foot, opened again from there; stopped, those waiting are left so
    page.keyboard.press('n'); dialog.get_by_role('textbox').fill('@article{x1, title={One More Imagined Work}, author={Else, Some}, year={2020}}\n@article{x2, title={And Another Imagined Work}, author={Else, Some}, year={2020}}\n@article{x3, title={A Third Imagined Work}, author={Else, Some}, year={2020}}'); dialog.get_by_role('button', name='추가', exact=True).click()
    expect(items).to_have_count(7); expect(dialog).to_have_count(0)
    tools.get_by_role('button', name='참고문헌 검증').click(); expect(dialog.get_by_role('progressbar')).to_be_visible()
    page.keyboard.press('Escape'); bar = page.locator('[data-check-bar]'); expect(bar).to_be_visible(); a.shot('more-bar')
    bar.get_by_role('button', name='참고문헌 검증').click(); expect(dialog.get_by_role('progressbar')).to_be_visible()
    dialog.get_by_role('button', name='중지').click(); expect(dialog.locator('[data-stopped]').first).to_be_visible(); expect(dialog.get_by_role('progressbar')).to_have_count(0)
    page.keyboard.press('Escape'); expect(bar).to_have_count(0)

    # the tools folded away; a collection looked at: both as they were after a reload
    for name in ('Alpha', 'Beta'):
        page.keyboard.press('Shift+n'); n = page.get_by_role('textbox', name='이름 바꾸기'); n.fill(name); n.press('Enter'); page.locator('[data-section=all]').click()
    tools.get_by_role('button', name='도구').click(); expect(tools.get_by_role('button', name='서지 정리')).to_have_count(0)
    side('Beta').click(); expect(page.locator('[data-heading]:not([inert])')).to_have_text('Beta')
    page.reload(); expect(page.locator('[data-heading]:not([inert])')).to_have_text('Beta'); expect(tools.get_by_role('button', name='서지 정리')).to_have_count(0)
    tools.get_by_role('button', name='도구').click(); expect(tools.get_by_role('button', name='서지 정리')).to_be_visible()

    # two collections picked with Ctrl, deleted together (nothing in them: at once)
    side('Alpha').click(modifiers=['Control']); expect(page.locator('[data-section=collection][data-chosen]')).to_have_count(2)
    side('Alpha').click(button='right'); page.get_by_role('menuitem', name='컬렉션 2개 삭제').click()
    expect(page.locator('[data-collection-row]')).to_have_count(0); expect(page.locator('[data-heading]:not([inert])')).to_have_text('모든 참고문헌')

    # a menu closed by a click elsewhere: only closed, what's under the click isn't clicked
    page.get_by_role('button', name='한국어').click(); expect(page.get_by_role('menu')).to_be_visible()  # (the row says the language in its own name, as every app's)
    b = items.first.bounding_box(); page.mouse.click(b['x'] + 200, b['y'] + b['height'] / 2); expect(page.get_by_role('menu')).to_have_count(0); page.wait_for_timeout(300); expect(page.locator('[data-item][aria-selected=true]')).to_have_count(0); expect(details).to_have_count(0)

    # the advanced search: conditions added by +, and taken off
    tools.get_by_role('button', name='세부 검색').click()
    dialog.get_by_role('button', name='조건 추가').click(); page.get_by_role('menuitem', name='연도').click()
    dialog.get_by_role('textbox', name='시작 연도').fill('2021'); expect(dialog.locator('[data-found]')).to_have_attribute('data-found', '2')
    dialog.get_by_role('button', name='조건 추가').click(); page.get_by_role('menuitem', name='종류').click(); expect(dialog.locator('[data-cond]')).to_have_count(2)
    dialog.get_by_role('button', name='“연도” 조건 삭제').click(); expect(dialog.locator('[data-cond]')).to_have_count(1); expect(dialog.locator('[data-found]')).to_have_attribute('data-found', '7')
    top = dialog.bounding_box()['y']; dialog.get_by_role('button', name='조건 추가').click(); page.get_by_role('menuitem', name='태그').click(); page.wait_for_timeout(400)
    assert abs(dialog.bounding_box()['y'] - top) < 1, (top, dialog.bounding_box())  # (its top stays where it was)
    a.shot('more-search'); page.keyboard.press('Escape')

    # a reference's details, on hover: under its row, where the title begins, wherever the pointer is in it
    row = items.filter(has_text='BERT'); b = row.bounding_box(); page.mouse.move(b['x'] + b['width'] - 60, b['y'] + 8)
    tip = page.locator('[data-item-tip]'); expect(tip).to_be_visible(timeout=3000); expect(tip).to_contain_text('Devlin'); page.wait_for_timeout(400)
    tb = tip.bounding_box(); assert abs(tb['y'] - (b['y'] + b['height'] + 4)) < 3, (tb, b); a.shot('more-tip')
    # (beside the pointer: to its left, and it follows it along the row)
    assert tb['x'] + tb['width'] <= b['x'] + b['width'] - 60, tb
    page.mouse.move(b['x'] + b['width'] - 260, b['y'] + 10, steps=4); page.wait_for_timeout(500); assert tip.bounding_box()['x'] < tb['x'] - 150, (tb, tip.bounding_box())
    # Escape: gone, and not again over the same one; over another, as before
    page.keyboard.press('Escape'); expect(tip).to_have_count(0); page.mouse.move(b['x'] + b['width'] - 250, b['y'] + 12); page.wait_for_timeout(1200); expect(tip).to_have_count(0)
    o = items.filter(has_text='Deep Residual').bounding_box(); page.mouse.move(o['x'] + 500, o['y'] + 10); expect(tip).to_be_visible(timeout=3000); expect(tip).to_contain_text('He')
    page.mouse.move(5, 5); expect(tip).to_have_count(0)
    # one not checked yet: its details, checked meanwhile; then what was found, in their place
    o = items.filter(has_text='A Third Imagined Work').bounding_box(); page.mouse.move(o['x'] + 400, o['y'] + 10)
    expect(tip.locator('[data-details-tip]')).to_be_visible(timeout=3000); expect(tip.locator('[data-checked-tip=missing]')).to_be_visible(timeout=30_000); expect(tip.locator('[data-details-tip]')).to_have_count(0)
    expect(items.filter(has_text='A Third Imagined Work').locator('[data-verdict=missing]')).to_have_count(1); a.shot('more-tip-checked')
    page.mouse.move(5, 5); expect(tip).to_have_count(0)
    # its address: a link at the title's end
    expect(items.filter(has_text='Transformers documentation').locator('a[data-url]')).to_have_attribute('href', 'https://huggingface.co/docs/transformers')

    # the columns' edges: a line where they meet
    assert page.locator('[data-resize=title] > span').evaluate('e => getComputedStyle(e).width') == '1px'

    # fitted to what's shown: the authors' column as wide as its widest names, and kept so
    authors = page.locator('[data-col=authors]'); was = authors.bounding_box()['width']
    page.get_by_role('button', name='열 너비 자동 맞춤').click(); page.wait_for_timeout(500)
    fitted = authors.bounding_box()['width']; assert fitted != was and fitted < 200, (was, fitted)
    expect(page.get_by_role('button', name='열 너비 자동 맞춤')).to_have_attribute('aria-pressed', 'true'); a.shot('more-fit')
    # (off, and on again: the title glides from one width to the other, through those between)
    title = page.locator('[data-col=title]')
    for _ in range(2):
        before = title.bounding_box()['width']; page.get_by_role('button', name='열 너비 자동 맞춤').click(); page.wait_for_timeout(90)
        mid = title.bounding_box()['width']; page.wait_for_timeout(500); after = title.bounding_box()['width']
        print('glide', before, mid, after)
        if abs(after - before) > 20: assert min(before, after) + 2 < mid < max(before, after) - 2, (before, mid, after)
    # (fitted, an edge dragged: from where it is, the title too (not from as it was before it was fitted))
    if page.get_by_role('button', name='열 너비 자동 맞춤').get_attribute('aria-pressed') != 'true': page.get_by_role('button', name='열 너비 자동 맞춤').click(); page.wait_for_timeout(500)
    for col in ('authors', 'title'):
        box = page.locator(f'[data-col={col}]').bounding_box(); edge = page.locator(f'[data-resize={col}]').bounding_box()
        page.mouse.move(edge['x'] + edge['width'] / 2, edge['y'] + 8); page.mouse.down(); page.mouse.move(edge['x'] + edge['width'] / 2 + 3, edge['y'] + 8, steps=2); page.wait_for_timeout(100)
        now = page.locator(f'[data-col={col}]').bounding_box()['width']; page.mouse.up(); assert abs(now - (box['width'] + 3)) < 3, (col, box['width'], now)
    # the numbers' column: as wide as its numbers are
    w = page.locator('[data-col=num]').bounding_box()['width']; assert w <= 38, w  # ('#' and the arrow, sorted by it; and the gap after it)

    # a column hidden: it narrows and fades out, the others sliding over; shown again: it widens and fades in
    year = page.locator('[data-col=year]'); full = year.bounding_box()['width']
    page.get_by_role('button', name='열', exact=True).click(); page.get_by_role('menuitem', name='연도').click(); page.wait_for_timeout(120)
    mid = year.bounding_box()['width']; assert 0 < mid < full, (mid, full); expect(year).to_have_count(0)
    page.get_by_role('button', name='열', exact=True).click(); page.get_by_role('menuitem', name='연도').click(); expect(year).to_have_count(1); page.wait_for_timeout(120)
    mid = year.bounding_box()['width']; assert 0 <= mid < full, (mid, full); page.wait_for_timeout(500); assert abs(year.bounding_box()['width'] - full) < 2, (year.bounding_box(), full)
