"""What's new around the list: the title's column widened; a collection renamed at the head, its subcollections as folders, references
dropped on one; the advanced search and its results; tidying up references there twice; Escape closing a dialog before the details;
undone and done again. Build first (npm run build), then: uv run python tests/test_tools.py [folder for screenshots]"""
from playwright.sync_api import expect
from app import app, FILES

with app() as a:
    page, items, details, dialog = a.use('page items details dialog')
    a.take(str(FILES / 'refs.bib')); expect(items).to_have_count(3)
    a.add('10.1109/CVPR.2016.90'); expect(items).to_have_count(4)
    a.add('10.1109/CVPR.2016.90'); expect(items).to_have_count(5)  # (the same one again)

    # the title's column: as wide as it's dragged
    page.keyboard.press('Escape'); expect(details).to_have_count(0); page.wait_for_timeout(300)
    edge = page.locator('[data-resize=title]').bounding_box(); before = page.locator('[data-col=title]').bounding_box()['width']
    page.mouse.move(edge['x'] + 2, edge['y'] + 5); page.mouse.down(); page.mouse.move(edge['x'] - 120, edge['y'] + 5, steps=5); page.mouse.up()
    after = page.locator('[data-col=title]').bounding_box()['width']; assert after < before - 100, (before, after)

    # a collection, renamed at the head; a folder in it, references dropped on that
    page.keyboard.press('Shift+n'); name = page.get_by_role('textbox', name='이름 바꾸기'); expect(name).to_be_focused(); name.fill('논문'); name.press('Enter')
    head = page.locator('[data-heading]:not([inert])'); expect(head).to_have_text('논문'); head.click(); name.fill('졸업 논문'); name.press('Enter'); expect(page.locator('[data-section=collection]')).to_have_text('졸업 논문')
    page.keyboard.press('Shift+n'); name.fill('2장'); name.press('Enter'); expect(head).to_have_text('2장')
    page.locator('[data-section=collection]', has_text='졸업 논문').click(); folder = page.locator('[data-folder]'); expect(folder).to_contain_text('2장')
    page.locator('[data-section=all]').click(); items.filter(has_text='BERT').click()
    side = page.locator('[data-section=collection]', has_text='졸업 논문'); box = items.filter(has_text='BERT').bounding_box(); to = side.bounding_box()
    page.mouse.move(box['x'] + 200, box['y'] + 8); page.mouse.down(); page.mouse.move(to['x'] + 40, to['y'] + 10, steps=12); expect(page.locator('.corecat-lifted').first).to_contain_text('BERT'); page.mouse.up()
    expect(side).to_contain_text('1'); side.click(); expect(items).to_have_count(1)
    box = items.first.bounding_box(); f = folder.bounding_box(); page.mouse.move(box['x'] + 200, box['y'] + 8); page.mouse.down(); page.mouse.move(f['x'] + 60, f['y'] + 8, steps=10); page.mouse.up()
    folder.click(); expect(head).to_have_text('2장'); expect(items).to_have_count(1)
    page.locator('[data-section=all]').click(); expect(items).to_have_count(5); a.shot('tools-all')

    # the advanced search: a regular expression in the titles, from 2016 on; shown in the list, and exported
    page.locator('[data-tools]').get_by_role('button', name='세부 검색').click()
    dialog.get_by_role('textbox', name='찾을 내용').fill('^(deep|bert)'); dialog.get_by_role('checkbox', name='정규식').click()
    dialog.get_by_role('button', name='범위').click(); page.get_by_role('menuitemradio', name='제목').click()
    dialog.get_by_role('button', name='조건 추가').click(); page.get_by_role('menuitem', name='연도').click()
    dialog.get_by_role('textbox', name='시작 연도').fill('2017'); expect(dialog.locator('[data-found]')).to_have_attribute('data-found', '1')
    dialog.get_by_role('textbox', name='시작 연도').fill('2016'); expect(dialog.locator('[data-found]')).to_have_attribute('data-found', '4'); a.shot('tools-search')
    dialog.get_by_role('button', name='목록에 보기').click(); expect(items).to_have_count(4); expect(head).to_have_text('세부 검색')
    page.keyboard.press('Escape'); expect(items).to_have_count(5)

    # tidying up: the one there twice, made one (the other to the trash)
    page.locator('[data-tools]').get_by_role('button', name='서지 정리').click(); expect(dialog.locator('[data-group]')).to_have_count(1); a.shot('tools-tidy')
    # (ticked: those to the trash, all but the first added to begin with; the last one left can't be ticked; none ticked: nothing to do)
    boxes = dialog.locator('[data-group] [role=checkbox]'); expect(boxes).to_have_count(2); expect(boxes.nth(0)).not_to_be_checked(); expect(boxes.nth(1)).to_be_checked(); expect(boxes.nth(0)).to_be_disabled()
    boxes.nth(1).click(); expect(boxes.nth(1)).not_to_be_checked(); expect(dialog.get_by_role('button', name='0개 휴지통으로')).to_be_disabled(); expect(dialog.locator('[data-gains]')).to_contain_text('모두 남습니다')
    boxes.nth(0).click(); expect(boxes.nth(1)).to_be_disabled()  # (the first to go now: the other is the one left)
    dialog.get_by_role('button', name='1개 휴지통으로').click(); expect(dialog).to_contain_text('정리할 항목이 없습니다.'); page.keyboard.press('Escape'); expect(items).to_have_count(4)

    # Escape: the dialog first, then the details
    items.filter(has_text='Attention').click(); expect(details).to_be_visible(); page.keyboard.press('c'); expect(dialog).to_be_visible()
    page.keyboard.press('Escape'); expect(dialog).to_have_count(0); expect(details).to_be_visible(); page.keyboard.press('Escape'); expect(details).to_have_count(0)

    # the details' Save: only once something's changed; Ctrl+Enter, as it
    items.filter(has_text='Attention').click(); save = details.get_by_role('button', name='저장'); expect(save).to_be_disabled()
    details.locator('[data-field=volume]').fill('31'); expect(save).to_be_enabled(); page.keyboard.press('Control+Enter'); expect(details).to_have_count(0)
    # undone, by the button: the volume as it was
    page.get_by_role('button', name='실행 취소').click(); items.filter(has_text='Attention').click(); expect(details.locator('[data-field=volume]')).to_have_value('30')

    # RIS and CSL-JSON, as other programs (and bibcat itself) export them: read as BibTeX is
    n = items.count(); a.take(str(FILES / 'refs.ris')); a.apart(); expect(items).to_have_count(n + 3)
    a.take(str(FILES / 'refs.json')); a.apart(); expect(items).to_have_count(n + 6); expect(items.filter(has_text='Attention Is All You Need')).to_have_count(3)
