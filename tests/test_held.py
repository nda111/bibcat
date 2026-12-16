"""A key pressed as a dialog is still leaving waits for it. The menu opened meanwhile isn't told it (Ctrl+A chose "Select all" in it, and shut it;
D would have thrown the reference away), and what was pressed first comes first: all picked, then the menu for all of them.
Build first (npm run build), then: uv run python tests/test_held.py"""
from playwright.sync_api import expect
from app import app, FILES

with app() as a:
    page, items, dialog = a.use('page items dialog'); menu, on = page.get_by_role('menu'), page.locator('[data-item][aria-selected=true]')
    a.take(str(FILES / 'refs.bib')); expect(items).to_have_count(3); page.wait_for_timeout(500)
    b = items.first.bounding_box(); x, y = b['x'] + 300, b['y'] + 10
    for _ in range(6):
        page.mouse.click(x, y); page.mouse.move(5, 5); expect(on).to_have_count(1); page.keyboard.press('c'); expect(dialog).to_be_visible(); page.wait_for_timeout(350)
        page.keyboard.press('Escape'); page.keyboard.press('Control+a')
        # (as soon as the row can be pressed, the dialog still fading)
        page.wait_for_function("([x, y]) => document.elementFromPoint(x, y)?.closest('[data-item]')", arg=[x, y], polling=10); page.mouse.click(x, y, button='right'); page.wait_for_timeout(400)
        expect(menu).to_be_visible(); expect(on).to_have_count(3); page.mouse.move(5, 5); page.keyboard.press('Escape'); expect(menu).to_have_count(0)
