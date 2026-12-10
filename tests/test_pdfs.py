"""PDFs added: what they are taken from what they say of themselves (their metadata) or their names, not from the links in their pages
(mostly to the works they cite). One named as CVF names its papers, with nothing said of itself, its references linking to other works'
DOIs: found by its title instead; one that can't be found: added by its title. Build first (npm run build), then:
uv run python tests/test_pdfs.py [folder for screenshots]"""
import json, pathlib, re, tempfile
from playwright.sync_api import expect
from app import app

# (its pages link to a work it cites, as a paper's references do)
CITING = b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n2 0 obj<</Type/Annot/Subtype/Link/A<</S/URI/URI(https://doi.org/10.1109/CVPR.2016.90)>>>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF'
A2XP = {'DOI': '10.1109/CVPR52733.2024.02222', 'title': ['A2XP: Towards Private Domain Generalization'], 'type': 'proceedings-article', 'container-title': ['2024 IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)'],
        'issued': {'date-parts': [[2024]]}, 'author': [{'given': 'Geunhyeok', 'family': 'Yu'}, {'given': 'Hyoseok', 'family': 'Hwang'}]}
CSL = {'DOI': A2XP['DOI'], 'title': A2XP['title'][0], 'type': 'paper-conference', 'container-title': A2XP['container-title'][0], 'issued': A2XP['issued'], 'author': A2XP['author']}

with app() as a, tempfile.TemporaryDirectory() as tmp:
    page, items, details = a.use('page items details')
    def registry(route):
        url = route.request.url; a.asked.append(url)
        ok = lambda body: route.fulfill(status=200, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=json.dumps(body))
        if 'api.crossref.org/works?' in url: return ok({'message': {'items': [A2XP] if 'A2XP' in url else []}})
        if 'CVPR52733.2024.02222' in url: return ok(CSL)
        route.fulfill(status=404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body='{}')
    a.ctx.route(re.compile(r'https://api\.(crossref\.org/works\?|semanticscholar\.org/|crossref\.org/works/10\.1109%2FCVPR52733).*'), registry)

    f = pathlib.Path(tmp) / 'Yu_A2XP_Towards_Private_Domain_Generalization_CVPR_2024_paper.pdf'; f.write_bytes(CITING)
    a.take(str(f)); expect(items).to_have_count(1)
    expect(items.first).to_contain_text('A2XP: Towards Private Domain Generalization'); expect(items.first).to_contain_text('Yu, Hwang')
    assert not any('10.1109%2FCVPR.2016.90' in u or '10.1109/CVPR.2016.90' in u for u in a.asked), a.asked  # (the work it cites: not asked about)

    g = pathlib.Path(tmp) / 'Smith_A_Study_Nobody_Has_Written_ICCV_2023_paper.pdf'; g.write_bytes(CITING)
    a.take(str(g)); expect(items).to_have_count(2); expect(items.filter(has_text='A Study Nobody Has Written')).to_contain_text('Smith')
