"""Files with several references: chosen from first, in a dialog (each checked, a collection's all at once, Shift for those between);
bibcat's own file, dropped on the page, makes its collections here, one in another (or fills those of the same name). Exported as
bibcat's file, and read back. Build first (npm run build), then: uv run python tests/test_import.py [folder for screenshots]"""
import base64, json
from playwright.sync_api import expect
from app import app, FILES

def drop(page, path, mime='application/json'):
    """Dropped on the page, as from the file manager"""
    page.evaluate("""([name, data, mime]) => {
        const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0)), d = new DataTransfer()
        d.items.add(new File([bytes], name, { type: mime }))
        for (const type of ['dragover', 'drop']) document.querySelector('main').dispatchEvent(new DragEvent(type, { dataTransfer: d, bubbles: true, cancelable: true }))
    }""", [path.name, base64.b64encode(path.read_bytes()).decode(), mime])

with app() as a:
    page, items, dialog = a.use('page items dialog')
    # one reference only: added at once, nothing to choose
    a.picker.set_input_files([{'name': 'one.bib', 'mimeType': 'text/plain', 'buffer': b'@article{a, title={Only one}, author={Kim, A.}, year={2020}}'}]); expect(items).to_have_count(1); expect(dialog).to_have_count(0)

    # bibcat's own file, dropped: grouped by collection, one in another
    drop(page, FILES / 'library.bibcat.json'); picker = page.locator('[data-import]'); expect(picker).to_be_visible(); a.shot('import')
    expect(picker).to_contain_text('참고문헌 19개와 컬렉션 5개'); rows = picker.locator('[data-import-item]'); expect(rows).to_have_count(19)
    expect(picker.locator('[data-import-group="Vision / Detection and segmentation"]')).to_be_visible()
    # (a collection's all at once; Shift: those between)
    picker.get_by_role('checkbox', name='Foundations', exact=True).click(); expect(picker.get_by_role('button', name='13개 가져오기')).to_be_visible()
    rows.nth(0).click(); rows.nth(2).click(modifiers=['Shift']); expect(picker.get_by_role('button', name='16개 가져오기')).to_be_visible()  # (the first three, Foundations')
    picker.get_by_role('checkbox', name='전체').click(); expect(picker.get_by_role('button', name='19개 가져오기')).to_be_visible()
    picker.get_by_role('checkbox', name='Foundations', exact=True).click(); picker.get_by_role('button', name='13개 가져오기').click(); expect(picker).to_have_count(0)
    expect(items).to_have_count(14)
    side = lambda name: page.locator('[data-section=collection]', has_text=name)
    expect(side('Vision')).to_contain_text('4'); expect(side('Language models')).to_contain_text('5'); expect(side('To read')).to_contain_text('2'); expect(side('Foundations')).to_have_count(0)
    side('Vision').click(); expect(page.locator('[data-folder]')).to_contain_text('Detection and segmentation'); page.locator('[data-folder]').click(); expect(items).to_have_count(3)
    # (its tags and notes too)
    page.locator('[data-section=all]').click(); expect(page.locator('[data-section=tag]', has_text='transformer')).to_contain_text('2')

    # again, into the same: the collections of the same name filled, not made twice
    drop(page, FILES / 'library.bibcat.json'); every = picker.get_by_role('checkbox', name='전체')
    picker.get_by_role('checkbox', name='Vision', exact=True).click(); every.click(); expect(every).to_be_checked(); every.click()  # (from some, all; then none)
    picker.get_by_role('checkbox', name='Language models', exact=True).click(); picker.get_by_role('button', name='5개 가져오기').click()
    # (those five there already: asked about first, merged to begin with; not made twice)
    same = page.locator('[data-same]'); expect(same.locator('[data-same-row]')).to_have_count(5); expect(same.locator('[data-same-all]')).to_contain_text('합치기'); same.locator('[data-same-go]').click()
    expect(side('Language models')).to_have_count(1); expect(side('Language models')).to_contain_text('5')

    # exported as bibcat's file: what it has, read back
    side('Vision').click(button='right'); page.get_by_role('menuitem', name='“Vision” 내보내기…').click(); dialog.get_by_role('radio', name='bibcat').click()
    with page.expect_download() as d: dialog.get_by_role('button', name='내려받기').click()
    out = json.loads(open(d.value.path(), encoding='utf-8').read())
    assert out['format'] == 'bibcat-library' and len(out['items']) == 4 and sorted(c['name'] for c in out['collections']) == ['To read', 'Vision'], out['collections']  # (one of them is in To read too: kept)

# a book's publisher "A and B", which citation-js reads as a list of two: shown and kept as one piece of text, the list not broken by it
with app() as a:
    page = a.page; broke = []; page.on('pageerror', lambda e: broke.append(str(e)))
    a.take([{'name': 'b.bib', 'mimeType': 'text/plain', 'buffer': b'@book{n, title={A Field Guide to Naps}, author={Wren, Iris}, year={2019}, publisher={Society for Napping and Applied Sleep}}\n@book{m, title={Whiskers}, author={Kol, Dev}, year={2020}}'}])
    expect(a.items).to_have_count(2); a.items.filter(has_text='Field Guide').click()
    expect(a.details.locator('[data-field=publisher]')).to_have_value('Society for Napping and Applied Sleep'); assert not broke, broke

# a .bib that starts with comments (as one a script wrote, "% moved out of main.bib"): its entries read all the same
with app() as a:
    a.take([{'name': 'dropped.bib', 'mimeType': 'text/plain', 'buffer': b'% ====\n% Entries moved out of main.bib (2)\n% ====\n\n@inproceedings{a, title={Purring at scale}, author={Wren, Iris}, year={2021}}\n\n@article{b, title={Naps, revisited}, author={Kol, Dev}, year={2022}}\n'}])
    expect(a.items).to_have_count(2)
