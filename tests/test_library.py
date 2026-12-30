"""The library in the built page: references added by DOI and arXiv number, imported from BibTeX, searched, sorted into collections
and tagged, edited, cited and exported, put in the trash and back; all of it there again after a reload. PDFs dropped are references
of their own, found by the DOI in them. Build first (npm run build), then: uv run python tests/test_library.py [folder for screenshots]"""
import base64, re
from playwright.sync_api import expect
from app import app, FILES

with app() as a:
    page, items, details, dialog = a.use('page items details dialog')
    expect(page.get_by_role('heading', name='라이브러리가 비어 있습니다')).to_be_visible(); a.shot('empty')

    # by a DOI, and an arXiv number: looked up, and only that is sent
    a.add('https://doi.org/10.1109/CVPR.2016.90'); expect(items).to_have_count(1); expect(items.first).to_contain_text('Deep Residual Learning for Image Recognition'); expect(items.first).to_contain_text('He, Zhang, Ren et al.')
    a.add('arXiv:1512.03385'); expect(items).to_have_count(2)
    assert all(re.match(r'https://api\.(crossref|datacite)\.org/', u) and ('10.1109' in u or '1512.03385' in u) for u in a.asked), a.asked
    # (one not registered: said, and kept in the box)
    a.add('10.9999/nothing.here'); expect(page.get_by_text('찾지 못함: 10.9999/nothing.here')).to_be_visible(); expect(dialog.get_by_role('textbox')).to_have_value('10.9999/nothing.here'); page.keyboard.press('Escape')

    # from a BibTeX file
    a.take(str(FILES / 'refs.bib')); expect(items).to_have_count(5); expect(page.get_by_text('3개 추가함')).to_be_visible()
    # searched: a button that stretches into a field, and back once it's left empty
    box = page.locator('[data-search]'); expect(box).to_have_attribute('data-search', 'closed'); box.click(); expect(box).to_have_attribute('data-search', 'open')
    page.get_by_role('searchbox').fill('bert pre-training'); expect(items).to_have_count(1); page.get_by_role('button', name='지우기').click(); expect(items).to_have_count(5)
    page.locator('main header h1').click(); expect(box).to_have_attribute('data-search', 'closed')
    # numbered in the library's own order (what's empty a dash); sorted by year, the numbers stay each one's
    number = lambda text: items.filter(has_text=text).first.locator('[data-number]').text_content()
    assert number('Attention Is All You Need') == '3' and a.titles()[0].startswith('Deep Residual'), a.titles()
    expect(items.filter(has_text='Deep Learning').locator('span', has_text='-').first).to_be_visible()  # (no tags)
    year = page.get_by_role('button', name='연도', exact=True); year.click(); expect(year.locator('[data-arrow]')).to_have_attribute('data-arrow', 'down')
    assert a.titles()[0].startswith('BERT') and number('Attention Is All You Need') == '3', a.titles()
    num = page.get_by_role('button', name='번호', exact=True); num.click(); expect(num.locator('[data-arrow]')).to_have_attribute('data-arrow', 'up'); expect(year.locator('[data-arrow]')).to_have_count(0); assert a.titles()[0].startswith('Deep Residual'), a.titles()
    # put in another order by hand: kept
    items.filter(has_text='Deep Learning').click(); items.filter(has_text='Deep Learning').drag_to(items.first, target_position={'x': 200, 'y': 4})
    expect(items.first).to_contain_text('Deep Learning'); assert number('Deep Learning') == '1', number('Deep Learning')
    # picked by dragging down the numbers; none by Escape, or a click where there are none
    page.wait_for_timeout(600)  # (they glide to their places first)
    n1, n3 = items.nth(0).locator('[data-number]').bounding_box(), items.nth(2).locator('[data-number]').bounding_box()
    page.mouse.move(n1['x'] + 5, n1['y'] + 5); page.mouse.down(); page.mouse.move(n3['x'] + 5, n3['y'] + 8, steps=6); page.mouse.up()
    expect(page.locator('[data-item][aria-selected=true]')).to_have_count(3); page.keyboard.press('Escape'); expect(page.locator('[data-item][aria-selected=true]')).to_have_count(0)
    items.first.click(); list_box = page.get_by_role('listbox', name='참고문헌').bounding_box(); page.mouse.click(list_box['x'] + 300, list_box['y'] + list_box['height'] - 10); expect(page.locator('[data-item][aria-selected=true]')).to_have_count(0)

    # a collection: made, named, references dragged into it; what's added there is in it
    page.get_by_role('button', name='새 컬렉션').click(); name = page.get_by_role('textbox', name='이름 바꾸기'); name.fill('읽을 논문'); name.press('Enter')
    folder = page.locator('[data-section=collection]', has_text='읽을 논문'); expect(folder).to_be_visible()
    items.filter(has_text='Attention Is All You Need').click(); items.filter(has_text='Attention Is All You Need').drag_to(folder); expect(folder).to_contain_text('1')
    folder.click(); expect(items).to_have_count(1); a.add('10.1109/CVPR.2016.90'); expect(items).to_have_count(2); expect(folder).to_contain_text('2')
    page.locator('[data-section=all]').click(); expect(items).to_have_count(6)

    # one picked: its details, changed (the list has it as it's typed); a tag, which the side then has, and is offered for the next
    items.filter(has_text='Deep Learning').first.click(); expect(details).to_be_visible(); a.shot('details')
    title = details.locator('[data-field=title]'); title.fill('Deep Learning (2nd draft)'); expect(items.filter(has_text='Deep Learning (2nd draft)')).to_have_count(1)
    tag = details.get_by_role('combobox', name='태그 추가'); tag.fill('교과서'); tag.press('Enter'); expect(page.locator('[data-section=tag]', has_text='교과서')).to_be_visible()
    items.filter(has_text='Attention').click(); expect(details.locator('[data-field=title]')).to_have_value('Attention Is All You Need'); tag.fill('교'); expect(page.locator('#bibcat-tag-list [role=option]', has_text='교과서')).to_be_visible(); tag.press('Enter'); expect(page.locator('[data-section=tag]', has_text='교과서')).to_contain_text('2')
    # (a long abstract scrolls by the wheel, in its box)
    ab = details.locator('[data-field=abstract]'); ab.fill('\n'.join(f'line {k}' for k in range(40))); ab.hover(); page.mouse.wheel(0, 300); page.wait_for_timeout(300); assert ab.evaluate('e => e.scrollTop') > 100
    # (a file of any kind attached; taken off again)
    details.locator('input[type=file]').set_input_files([{'name': 'data.csv', 'mimeType': 'text/csv', 'buffer': b'a,b\n1,2'}]); expect(details.locator('[data-attachment]', has_text='data.csv')).to_be_visible()
    details.get_by_role('button', name='data.csv 빼기').click(); expect(details.locator('[data-attachment]')).to_have_count(0)
    # (the type, from bibcat's own menu); saved: closed
    details.get_by_role('button', name='종류').click(); page.get_by_role('menuitemradio', name='프리프린트').click(); expect(details.get_by_role('button', name='종류')).to_contain_text('프리프린트')
    details.get_by_role('button', name='저장').click(); expect(details).to_have_count(0)

    # cited: APA, then IEEE; copied
    items.filter(has_text='2nd draft').click(); page.keyboard.press('Control+c'); expect(page.get_by_text('APA 형식으로 복사했습니다')).to_be_visible(); assert 'Goodfellow, I.' in page.evaluate('navigator.clipboard.readText()'); page.keyboard.press('c'); expect(dialog.locator('[data-bibliography]')).to_contain_text('Goodfellow, I., Bengio, Y., & Courville, A. (2016)')
    dialog.get_by_role('radio', name='IEEE').click(); expect(dialog.locator('[data-bibliography]')).to_contain_text('I. Goodfellow, Y. Bengio, and A. Courville'); expect(dialog.locator('[data-in-text]')).to_have_text('[1]')
    dialog.get_by_role('button', name='참고문헌 목록 복사').click(); expect(page.get_by_text('복사했습니다', exact=True)).to_be_visible(); assert 'Goodfellow' in page.evaluate('navigator.clipboard.readText()'); a.shot('cite'); page.keyboard.press('Escape')

    # all of them, as BibTeX
    page.keyboard.press('Control+a'); page.locator('[data-item]').first.click(button='right'); page.get_by_role('menuitem', name='내보내기…').click()
    with page.expect_download() as d: dialog.get_by_role('button', name='내려받기').click()
    bib = open(d.value.path(), encoding='utf-8').read(); assert bib.count('\n@') + bib.startswith('@') == 6 and 'Vaswani2017Attention' in bib and '2nd draft' in bib, bib[:400]
    # (an arXiv preprint as @misc with its eprint; in titles only what mustn't be lower-cased in braces)
    assert 'eprint = {1512.03385},' in bib and 'archivePrefix = {arXiv},' in bib and '@misc{' in bib and '{BERT}' in bib and '{Is}' not in bib, bib
    assert 'booktitle = {Proceedings of {NAACL}-{HLT}},' in bib and '{Conference}' not in bib and 'organization = ' not in bib, bib

    # to the trash and back; deleted for good from there
    items.filter(has_text='BERT').click(); page.keyboard.press('d'); expect(items).to_have_count(5)
    page.keyboard.press('Control+z'); expect(items).to_have_count(6); page.keyboard.press('Control+Shift+z'); expect(items).to_have_count(5)
    # (with the keyboard set to Hangul, D is ㅇ: the same key)
    items.filter(has_text='Attention').click(); page.evaluate("dispatchEvent(new KeyboardEvent('keydown', { key: 'ㅇ', code: 'KeyD', bubbles: true }))"); expect(items).to_have_count(4)
    page.get_by_role('button', name='실행 취소').click(); expect(items).to_have_count(5)
    page.locator('[data-section=trash]').click(); expect(items).to_have_count(1); items.first.click(); details.get_by_role('button', name='되살리기').click(); expect(items).to_have_count(0)
    page.locator('[data-section=all]').click(); expect(items).to_have_count(6)
    expect(page.locator('[data-main-action]')).to_have_attribute('data-main-action', 'add')

    # written by hand: left empty, not kept; with a title, saved
    a.page.keyboard.press('n'); dialog.get_by_role('button', name='직접 입력').click(); expect(items).to_have_count(7); page.keyboard.press('Escape'); expect(items).to_have_count(6)
    a.page.keyboard.press('n'); dialog.get_by_role('button', name='직접 입력').click(); details.locator('[data-field=title]').fill('My notes'); details.get_by_role('button', name='저장').click(); expect(items).to_have_count(7)
    items.filter(has_text='My notes').click(); page.keyboard.press('d')

    # sections' menus: a subcollection; a tag deleted, said what it does first; the trash emptied
    page.locator('[data-section=collection]', has_text='읽을 논문').click(button='right'); page.get_by_role('menuitem', name='하위 컬렉션 추가').click()
    name = page.get_by_role('textbox', name='이름 바꾸기'); name.fill('2장'); name.press('Enter'); expect(page.locator('[data-section=collection]', has_text='2장')).to_be_visible()
    page.locator('[data-section=tag]', has_text='교과서').click(button='right'); page.get_by_role('menuitem', name='태그 삭제').click()
    expect(dialog).to_contain_text('참고문헌 2개에서 태그를 삭제합니다.\n참고문헌은 삭제되지 않습니다.'); dialog.get_by_role('button', name='삭제').click(); expect(page.locator('[data-section=tag]')).to_have_count(0)
    page.locator('[data-section=trash]').click(); expect(page.locator('[data-main-action]')).to_have_attribute('data-main-action', 'empty')
    page.locator('[data-section=trash]').click(button='right'); page.get_by_role('menuitem', name='휴지통 비우기').click(); dialog.get_by_role('button', name='삭제').click(); expect(page.get_by_text('휴지통이 비어 있습니다.')).to_be_visible()
    page.locator('[data-section=all]').click(); expect(items).to_have_count(6)

    # a PDF with a DOI in it: looked up, and attached
    pdf = b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n% <rdf:Description><prism:doi>10.1109/CVPR.2016.90</prism:doi></rdf:Description>\ntrailer<</Root 1 0 R>>\n%%EOF'
    a.picker.set_input_files([{'name': 'resnet.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}]); a.apart(); expect(items).to_have_count(7)
    expect(details.get_by_role('button', name='resnet.pdf', exact=True)).to_be_visible(); expect(items.filter(has_text='Deep Residual Learning')).to_have_count(4)  # (by DOI twice, from arXiv, and this)

    # all of it there again
    page.reload(); expect(items).to_have_count(7); expect(page.locator('[data-section=collection]', has_text='읽을 논문')).to_contain_text('2'); a.shot('library')
