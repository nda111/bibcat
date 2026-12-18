"""Related works of a paper OpenAlex doesn't know, with a PDF attached: its list of references read from the PDF (as pdfcat reads it),
those OpenAlex has found there by DOI, the others as the PDF writes them; what cites it said not to be known. A made-up paper, written
here as a PDF of one page; the answers are the test's own (openalex.py).
Build first (npm run build), then: uv run python tests/test_related_pdf.py"""
import pathlib, tempfile
from playwright.sync_api import expect
from app import app
from openalex import OpenAlex

def pdf(title, lines):
    """A PDF of one page: these lines, one under another, and a title in its metadata"""
    esc = lambda s: s.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    text = ''.join(f'BT /F1 {size} Tf 50 {y} Td ({esc(s)}) Tj ET\n' for s, size, y in lines).encode('latin-1')
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
            b'<< /Length %d >>\nstream\n' % len(text) + text + b'endstream', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
            b'<< /Title (' + title.encode('latin-1') + b') >>']
    out, at = bytearray(b'%PDF-1.4\n'), []
    for k, o in enumerate(objs, 1): at.append(len(out)); out += b'%d 0 obj\n' % k + o + b'\nendobj\n'
    xref = len(out); out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + b''.join(b'%010d 00000 n \n' % a for a in at)
    out += b'trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)
    return bytes(out)

LINES = [('A Paper OpenAlex Has Never Heard Of', 16, 720), ('Some words of it, as a paper has.', 10, 690), ('References', 12, 640),
         ('[1] I. Marrow. An old one, cited most. Journal of Feline Studies, 1990. doi:10.5555/old.1', 9, 620),
         ('[2] D. Kol. A study of purring at home. Purr Letters, 2015.', 9, 606),
         ('[3] S. Park and O. Vale. Whiskers in the dark at night. In Proceedings of the Cat Vision Conference, 2018.', 9, 592)]

with app() as a, tempfile.TemporaryDirectory() as tmp:
    page, net, d = a.page, OpenAlex(a.ctx), a.page.locator('[data-related]')
    f = pathlib.Path(tmp, 'never-heard.pdf'); f.write_bytes(pdf('A Paper OpenAlex Has Never Heard Of', LINES))
    a.take([str(f)]); expect(a.items).to_have_count(1, timeout=15_000); a.items.first.click(); page.locator('[data-open-related]').click()
    # its references: the one with a DOI as OpenAlex has it; the other two as the PDF writes them; where they're from, said
    expect(d.locator('[data-work=W10]')).to_be_visible(timeout=20_000); expect(d.locator('[data-work]')).to_have_count(3)
    expect(d).to_contain_text('A study of purring at home'); expect(d).to_contain_text('Whiskers in the dark at night'); expect(d).to_contain_text('PDF의 참고문헌 목록을 읽었고')
    assert any('doi:10.5555/old.1' in u for u in net.asked), net.asked
    # what cites it: not known
    d.get_by_role('tab').nth(1).click(); expect(d).to_contain_text('이 논문을 인용한 논문은 알 수 없습니다')
print('all passed')
