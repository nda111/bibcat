"""The right-click menus, as the shared order has them (csw-studio task 07, bibcat task 50): each kind's rows read once, in order, with
where the groups part. The commands themselves are tested elsewhere; Export ▸ (with dbcat) in test_hub.py.
Build first (npm run build), then: uv run python tests/test_menus.py"""
import re
from playwright.sync_api import expect
from app import app

BIB = """@article{a, title={A Paper About Purring}, author={Marrow, Ilse}, year={2017}, doi={10.5555/made.1}}
@article{b, title={Whiskers at Scale}, author={Kol, Dev}, year={2020}}"""
with app() as a:
    page = a.page; a.take([{'name': 'r.bib', 'mimeType': 'text/plain', 'buffer': BIB.encode()}]); expect(a.items).to_have_count(2)
    def rows(target):
        target.click(button='right'); menu = page.get_by_role('menu'); expect(menu).to_be_visible(); page.wait_for_timeout(200)
        said = menu.locator('[role=menuitem], [role=separator]').evaluate_all("(all) => all.map((e) => e.getAttribute('role') === 'separator' ? '|' : e.textContent.replace(/\\s+/g, ' ').trim())")
        page.keyboard.press('Escape'); expect(page.get_by_role('menu')).to_have_count(0); return [r for r in said if r]
    def order(said, *want):
        got = [next((r for r in said if r.startswith(w)), None) if w != '|' else '|' for w in want]; assert None not in got, (said, want)
        flat = [r for r in said if r == '|' or any(r.startswith(w) for w in want if w != '|')]; assert flat == [g for g in got], (said, want)
    # a reference: open, related | cite, check | copy, export | select all | trash
    a.items.filter(has_text='Purring').click(); said = rows(a.items.filter(has_text='Purring')); order(said, '첨부 파일 열기', '관련 논문', '|', '인용', '이 참고문헌 검증', '|', '인용 복사', '내보내기', '|', '모두 선택', '|', '휴지통으로 이동')
    # a collection: how they build on each other | add, sub, rename, import, check | export | delete
    page.locator('[data-collections-head] button').click(); page.keyboard.type('Reading group'); page.keyboard.press('Enter'); col = page.locator('[data-collection-row]').first; expect(col).to_be_visible()
    order(rows(col), '인용 관계 보기', '|', '추가', '하위 컬렉션', '이름 바꾸기', '여기로 가져오기', '참고문헌 검증', '|', '“Reading group” 내보내기', '|', '컬렉션 삭제')
    # a reference in a collection: Remove from collection beside Move to trash, in the last group
    a.items.first.drag_to(col); col.click(); expect(a.items).to_have_count(1)
    said = rows(a.items.first); assert said[-3:] == ['|', next(r for r in said if r.startswith('이 컬렉션에서 빼기')), next(r for r in said if r.startswith('휴지통으로 이동'))], said
    # in the trash: restore | select all | delete permanently
    page.locator('[data-section=all]').click(); a.items.first.click(); page.keyboard.press('d'); page.locator('[data-section=trash]').click(); expect(a.items).to_have_count(1)
    order(rows(a.items.first), '되살리기', '|', '모두 선택', '|', '완전히 삭제')
print('all passed')
