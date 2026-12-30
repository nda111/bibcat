"""References added that the library has already (task 63): asked about first, in one dialog. Each row shows what differs (there → new),
with its own choice, and one choice for all at the top (merge to begin with). Merged: the one there's filled fields kept, those it lacks
filled in. Overwritten: the new one's details over its own. Kept: as it is. Notes, tags and collections stay whatever's chosen. The whole
add is one step to undo; cancelled, nothing's added. Invented papers. Build first (npm run build), then: uv run python tests/test_same.py"""
import json, re
from playwright.sync_api import expect
from app import app

def bib(*entries): return ('\n'.join(entries)).encode()
OWN = {'format': 'bibcat-library', 'version': 1, 'collections': [{'id': 'c1', 'name': 'Naps', 'parent': None}], 'items': [
    {'csl': {'type': 'paper-conference', 'title': 'Purring at Scale', 'author': [{'family': 'Wren', 'given': 'Iris'}], 'issued': {'date-parts': [[2021]]}, 'container-title': 'CatConf'},
     'tags': ['purr'], 'note': 'Read twice.', 'collections': ['c1']},
    {'csl': {'type': 'article-journal', 'title': 'Kneading Considered Harmful', 'author': [{'family': 'Kol', 'given': 'Dev'}], 'issued': {'date-parts': [[2019]]}}, 'tags': ['knead']},
    {'csl': {'type': 'article-journal', 'title': 'Whiskers, Measured', 'author': [{'family': 'Marrow', 'given': 'Ilse'}], 'issued': {'date-parts': [[2020]]}}},
]}
NEW = bib('@inproceedings{a, title={Purring at Scale}, author={Wren, Iris}, year={2021}, booktitle={CatConf Workshops}, pages={1--9}}',
          '@article{b, title={Kneading Considered Harmful}, author={Kol, Dev}, year={2020}, journal={Journal of Paws}}',
          '@article{c, title={Whiskers, Measured}, author={Marrow, Ilse}, year={2020}}',
          '@article{d, title={Tails All the Way Down}, author={Kim, Minji}, year={2024}}')

with app() as a:
    page, items, details = a.use('page items details')
    a.take([{'name': 'own.bibcat.json', 'mimeType': 'application/json', 'buffer': json.dumps(OWN).encode()}]); expect(items).to_have_count(3)
    field = lambda title, f: (items.filter(has_text=title).click(), details.locator(f'[data-field={f}]'))[1]
    same = page.locator('[data-same]'); rows = same.locator('[data-same-row]'); row = lambda title: rows.filter(has_text=title)
    choose = lambda title, how: row(title).get_by_role('radio', name=how).click()

    # cancelled: nothing added, nothing changed
    a.picker.set_input_files([{'name': 'new.bib', 'mimeType': 'text/plain', 'buffer': NEW}]); page.locator('[data-import]').get_by_role('button', name=re.compile('개 가져오기$')).click()
    expect(rows).to_have_count(3); same.get_by_role('button', name='취소').click(); expect(same).to_have_count(0); expect(items).to_have_count(3)

    # asked: what differs, each row; merged for all to begin with
    a.picker.set_input_files([{'name': 'new.bib', 'mimeType': 'text/plain', 'buffer': NEW}]); page.locator('[data-import]').get_by_role('button', name=re.compile('개 가져오기$')).click()
    expect(same).to_contain_text('3편은 이미 라이브러리에 있어요'); expect(same.locator('[data-same-all]')).to_contain_text('합치기'); a.shot('same')
    expect(row('Purring').locator('[data-same-diff=container-title]')).to_contain_text('CatConf'); expect(row('Purring').locator('[data-same-diff=container-title]')).to_contain_text('CatConf Workshops')
    expect(row('Purring').locator('[data-same-diff=page]')).to_contain_text('(없음)'); expect(row('Whiskers')).to_contain_text('정보가 같아요')
    # (for all: keep, then each its own; the top says they differ)
    same.locator('[data-same-all]').get_by_role('radio', name='유지').click(); expect(row('Kneading')).to_contain_text('유지')
    choose('Purring', '합치기'); choose('Kneading', '덮어쓰기'); expect(same.locator('[data-same-all]')).to_contain_text('문헌마다 다름')
    same.locator('[data-same-go]').click(); expect(same).to_have_count(0); expect(items).to_have_count(4)

    # merged: its own venue kept, the pages it lacked filled in; its tags, note and collection as they were
    expect(field('Purring', 'container-title')).to_have_value('CatConf'); expect(details.locator('[data-field=page]')).to_have_value(re.compile('1.9'))
    expect(details).to_contain_text('purr'); expect(details).to_contain_text('Read twice.')
    expect(page.locator('[data-section=collection]', has_text='Naps')).to_contain_text('1')
    # overwritten: the new year and journal; its tag still. Kept: as it was
    expect(field('Kneading', 'issued')).to_have_value(re.compile('2020')); expect(details.locator('[data-field=container-title]')).to_have_value('Journal of Paws'); expect(details).to_contain_text('knead')
    expect(field('Whiskers', 'issued')).to_have_value(re.compile('2020'))

    # one step: undone at once, as it was before the add
    page.keyboard.press('Escape'); page.locator('main').click(position={'x': 5, 'y': 5}); a.button('실행 취소').click(); expect(items).to_have_count(3)
    expect(field('Purring', 'page')).to_have_value(''); expect(field('Kneading', 'issued')).to_have_value(re.compile('2019'))
