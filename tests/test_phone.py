"""On a phone (a Galaxy S25's screen): the library's parts in a drawer, one reference's details over the list, Back closing them first.
Build first (npm run build), then: uv run python tests/test_phone.py [folder for screenshots]"""
import re
from playwright.sync_api import expect
from app import app, FILES

with app(viewport={'width': 360, 'height': 780}, device_scale_factor=3, is_mobile=True, has_touch=True) as a:
    page, items, details = a.use('page items details')
    a.take(str(FILES / 'refs.bib')); expect(items).to_have_count(3); a.shot('phone-list')
    expect(page.get_by_role('navigation', name='라이브러리')).not_to_be_in_viewport()
    # the drawer: a part chosen in it, and it's closed
    page.get_by_role('button', name='메뉴', exact=True).click(); drawer = page.locator('[data-drawer]'); expect(drawer).to_be_visible(); a.shot('phone-drawer')
    drawer.locator('[data-section=trash]').click(); expect(drawer).to_have_count(0); expect(page.get_by_text('휴지통이 비어 있습니다.')).to_be_visible()
    page.get_by_role('button', name='메뉴', exact=True).click(); drawer.locator('[data-section=all]').click(); expect(items).to_have_count(3)
    # one tapped: its details over the list; the system's Back: the list again, and bibcat still there
    items.filter(has_text='BERT').tap(); expect(details).to_be_in_viewport(); a.shot('phone-details')
    page.wait_for_timeout(300); page.go_back(); expect(details).to_have_count(0); expect(items).to_have_count(3); assert page.url.endswith('/'), page.url
    page.get_by_role('button', name='메뉴', exact=True).click(); expect(drawer).to_be_visible(); page.wait_for_timeout(300); page.go_back(); expect(drawer).to_have_count(0)

    # the drawer pulled out by a finger across the list: it follows the finger, partway; let go past half, it opens; pushed back, it closes
    def touch(kind, x, y):
        page.evaluate('([kind, x, y]) => { const t = new Touch({ identifier: 1, target: document.elementFromPoint(x, y) ?? document.body, clientX: x, clientY: y }); (document.elementFromPoint(x, y) ?? document.body).dispatchEvent(new TouchEvent(kind, { bubbles: true, cancelable: true, touches: kind === "touchend" ? [] : [t], changedTouches: [t] })) }', [kind, x, y])
    box = page.locator('[role=dialog][aria-label=메뉴]')
    touch('touchstart', 30, 600)
    for x in range(40, 140, 10): touch('touchmove', x, 602); page.wait_for_timeout(16)
    left = box.bounding_box()['x']; assert -300 < left < -100, left  # (out as far as the finger's gone, not all the way)
    for x in range(150, 290, 10): touch('touchmove', x, 602); page.wait_for_timeout(16)
    page.wait_for_timeout(200); touch('touchend', 290, 602); expect(drawer).to_be_visible(); page.wait_for_timeout(400); assert abs(box.bounding_box()['x']) < 1
    touch('touchstart', 250, 600)
    for x in range(240, 60, -12): touch('touchmove', x, 602); page.wait_for_timeout(16)
    page.wait_for_timeout(200); touch('touchend', 60, 602); expect(drawer).to_have_count(0)
    # let go partway: it slides on from there (not at once to where it goes)
    touch('touchstart', 30, 600)
    for x in range(40, 200, 10): touch('touchmove', x, 602); page.wait_for_timeout(16)
    held = box.bounding_box()['x']; touch('touchend', 200, 602); page.wait_for_timeout(60); mid = box.bounding_box()['x']
    assert held + 2 < mid < -2, (held, mid)  # (on its way)
    expect(drawer).to_be_visible(); page.wait_for_timeout(400); assert abs(box.bounding_box()['x']) < 1
    page.go_back(); expect(drawer).to_have_count(0)

    # held long: its menu, and not its details; the system's Back closes the menu
    row = items.filter(has_text='BERT'); b = row.bounding_box()
    page.evaluate('([x, y]) => { const el = document.elementFromPoint(x, y); el.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: x, clientY: y })) }', [b['x'] + 100, b['y'] + 20])
    expect(page.get_by_role('menu')).to_be_visible(); expect(details).to_have_count(0); a.shot('phone-held')
    page.wait_for_timeout(300); page.go_back(); expect(page.get_by_role('menu')).to_have_count(0); expect(details).to_have_count(0); assert page.url.endswith('/'), page.url

    # searching: the head is the search alone; Back closes it
    page.locator('[data-search]').click(); page.get_by_role('searchbox').fill('BERT'); expect(items).to_have_count(1)
    page.wait_for_timeout(400); assert page.get_by_role('button', name='추가', exact=True).bounding_box() is None or page.get_by_role('button', name='추가', exact=True).bounding_box()['width'] < 2; a.shot('phone-search')
    page.go_back(); expect(items).to_have_count(3); expect(page.locator('[data-search=closed]')).to_have_count(1)

    # into a collection, and one in it: the system's Back goes back the way it came, a section at a time, to all references; only from there is bibcat left
    head = page.locator('[data-heading]:not([inert])')
    page.keyboard.press('Shift+N'); page.get_by_role('textbox', name='이름 바꾸기').fill('장'); page.keyboard.press('Enter')
    page.keyboard.press('Shift+N'); page.get_by_role('textbox', name='이름 바꾸기').fill('절'); page.keyboard.press('Enter')
    expect(head).to_have_text('절'); page.wait_for_timeout(400)
    page.go_back(); expect(head).to_have_text('장')
    page.wait_for_timeout(400); page.go_back(); expect(head).to_have_text('모든 참고문헌'); expect(items).to_have_count(3); assert page.url.endswith('/'), page.url
    # opened again where it was left (the collection), with nowhere before it: Back is all references, not leaving
    page.get_by_role('button', name='메뉴', exact=True).click(); page.locator('[data-drawer] [data-section=collection]', has_text='장').first.click(); expect(head).to_have_text('장')
    page.reload(); expect(head).to_have_text('장'); page.locator('[data-list-area]').click(position={'x': 150, 'y': 600}); page.wait_for_timeout(400)
    page.go_back(); expect(head).to_have_text('모든 참고문헌'); assert page.url.endswith('/'), page.url
    page.wait_for_timeout(400); page.go_back(); page.wait_for_timeout(400); assert not page.url.startswith('http://localhost'), page.url
