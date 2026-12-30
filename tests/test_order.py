"""Collections put in order and one into another by dragging; one with nothing in it deleted without asking; EndNote's files read; tidying
up says why, keeps the one chosen, and only suggests those nearly alike; a range picked with Ctrl from a row; the mouse's Back and
Forward between collections; the trash emptied only once asked, for good. Build first (npm run build), then:
uv run python tests/test_order.py [folder for screenshots]"""
import re
from playwright.sync_api import expect
from app import app, FILES

def drag(page, a, b, dy=0, steps=12):
    x, y = a.bounding_box(), b.bounding_box()
    page.mouse.move(x['x'] + 30, x['y'] + x['height'] / 2); page.mouse.down()
    page.mouse.move(y['x'] + 40, y['y'] + y['height'] / 2 + dy, steps=steps); page.mouse.up()

with app() as a:
    page, items, details, dialog = a.use('page items details dialog')
    side = lambda name: page.locator('[data-section=collection]:not(.corecat-lifted *)', has_text=name)  # (not in the copy corecat's drag carries)
    names = lambda: [x.strip() for x in page.locator('[data-collection-row]:not(.corecat-lifted) [data-section=collection]').all_text_contents()]
    for name in ('Alpha', 'Beta', 'Gamma'):
        page.keyboard.press('Shift+n'); n = page.get_by_role('textbox', name='이름 바꾸기'); n.fill(name); n.press('Enter'); page.locator('[data-section=all]').click()
    # (a name's old words go as its new ones come: read once they've gone)
    for _ in range(50):
        if names() == ['Alpha', 'Beta', 'Gamma']: break
        page.wait_for_timeout(100)
    assert names() == ['Alpha', 'Beta', 'Gamma'], names()
    page.wait_for_timeout(600)  # (they've grown into their places)
    # put before another (its upper edge), and into another (its middle)
    drag(page, side('Gamma'), side('Alpha'), dy=-12); expect(page.locator('[data-collection-row]:not(.corecat-lifted) [data-section=collection]').first).to_have_text('Gamma'); assert names() == ['Gamma', 'Alpha', 'Beta'], names()
    page.wait_for_timeout(600); drag(page, side('Beta'), side('Alpha')); expect(side('Beta')).to_have_count(1); expect(side('Beta')).to_have_attribute('style', re.compile('padding-left: 26px'))  # (inside Alpha, unfolded: gone from where it was)
    side('Alpha').click(); expect(page.locator('[data-folder]')).to_contain_text('Beta')
    # one with nothing in it: deleted at once
    page.locator('[data-section=collection]', has_text='Gamma').click(button='right'); page.get_by_role('menuitem', name='컬렉션 삭제').click(); expect(dialog).to_have_count(0); expect(side('Gamma')).to_have_count(0)

    # EndNote's file: all of it chosen; the keywords as tags
    page.locator('[data-section=all]').click(); a.take(str(FILES / 'refs.enw')); expect(items).to_have_count(3); expect(page.locator('[data-section=tag]', has_text='sample')).to_contain_text('3')
    # (the details' title: one line)
    items.filter(has=page.locator('[data-cell=title]', has_text='Deep Learning')).click(); expect(details.locator('input[data-field=title]')).to_have_value('Deep Learning'); page.keyboard.press('Escape')

    # tidying up: the same DOI is sure; a title a little apart (same author and year) only suspected, left unchecked
    a.add('10.1109/CVPR.2016.90'); expect(items).to_have_count(4); expect(dialog).to_have_count(0); a.add('10.1109/CVPR.2016.90'); expect(items).to_have_count(5)
    a.take([{'name': 'near.bib', 'mimeType': 'text/plain', 'buffer': b'@book{x, title={Deep learning.}, author={Goodfellow, Ian and Bengio, Yoshua}, year={2016}, publisher={MIT}}'}]); a.apart()
    a.take([{'name': 'nearer.bib', 'mimeType': 'text/plain', 'buffer': b'@book{y, title={Deep Learnig}, author={Goodfellow, I.}, year={2016}}'}])
    page.locator('[data-tools]').get_by_role('button', name='서지 정리').click(); groups = dialog.locator('[data-group]'); expect(groups).to_have_count(2); a.shot('order-tidy')
    sure, guess = groups.filter(has=page.locator('[data-reason=doi]')), groups.filter(has=page.locator('[data-reason=similar]'))
    # (ticked: to the trash; a sure group, all but the first; one only suspected, none, its three titles shown)
    sure_boxes, guess_boxes = sure.get_by_role('checkbox'), guess.get_by_role('checkbox')
    expect(sure_boxes.nth(0)).not_to_be_checked(); expect(sure_boxes.nth(1)).to_be_checked(); expect(guess_boxes).to_have_count(3)
    for k in range(3): expect(guess_boxes.nth(k)).not_to_be_checked()
    expect(guess.locator('[data-title]')).to_have_count(3)
    # (the first to go instead of the second (the second's let off first: one is always left): what the one left lacks is said)
    sure_boxes.nth(1).click(); sure_boxes.nth(0).click(); expect(sure_boxes.nth(0)).to_be_checked(); expect(sure_boxes.nth(1)).not_to_be_checked(); expect(sure.locator('[data-gains]')).to_be_visible()
    dialog.get_by_role('button', name='1개 휴지통으로').click(); expect(groups).to_have_count(1); page.keyboard.press('Escape'); expect(items).to_have_count(6)

    # with Ctrl, a range from on a row (besides those picked: none here)
    page.keyboard.press('Escape'); page.wait_for_timeout(500); expect(page.locator('[data-item][aria-selected=true]')).to_have_count(0)
    b1, b3 = items.nth(0).bounding_box(), items.nth(2).bounding_box()
    page.keyboard.down('Control'); page.mouse.move(b1['x'] + 300, b1['y'] + 6); page.mouse.down(); page.mouse.move(b3['x'] + 300, b3['y'] + 10, steps=6); page.mouse.up(); page.keyboard.up('Control')
    expect(page.locator('[data-item][aria-selected=true]')).to_have_count(3); page.keyboard.press('Escape')

    # the mouse's Back and Forward: between the collections looked at
    side('Alpha').click(); page.locator('[data-folder]').click(); expect(page.locator('[data-heading]:not([inert])')).to_have_text('Beta')
    page.evaluate("for (const t of ['mousedown', 'mouseup']) dispatchEvent(new MouseEvent(t, { button: 3, bubbles: true }))")
    expect(page.locator('[data-heading]:not([inert])')).to_have_text('Alpha')
    page.evaluate("for (const t of ['mousedown', 'mouseup']) dispatchEvent(new MouseEvent(t, { button: 4, bubbles: true }))"); expect(page.locator('[data-heading]:not([inert])')).to_have_text('Beta')

    # the trash: emptied only once asked (the button that does it has the focus), and for good: no undoing it
    page.locator('[data-section=all]').click(); items.first.click(); page.keyboard.press('d'); page.locator('[data-section=trash]').click(); expect(items).to_have_count(2)  # (and the one merged away)
    page.locator('[data-main-action]').click(); expect(dialog).to_contain_text('되돌릴 수 없습니다'); expect(dialog.get_by_role('button', name='휴지통 비우기')).to_be_focused()
    page.keyboard.press('Enter'); expect(items).to_have_count(0); page.keyboard.press('Control+z'); page.wait_for_timeout(300); expect(items).to_have_count(0)
