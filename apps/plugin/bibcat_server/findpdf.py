"""Find PDF on the server, for askcat (task 64): the page's find-pdf.ts, as the server does it. The paper looked for where it's free to read,
as it was published first (where the reference says it came out, or what the reference check finds): CVF's lists (CVPR, ICCV, WACV), ACL
Anthology by its DOI, what OpenAlex knows (PMLR, NeurIPS), then arXiv's, which is said. The PDF is put in the person's files
(AppData/bibcat/PDFs, as the page puts it; one that's there already, by its SHA-256, is attached instead) and attached to the reference.
Everything outside is asked through corecat's safe fetch; CVF's, ACL's and NeurIPS's through plugin.py's own (PAPER_HOSTS)."""
import hashlib
import re
from urllib.parse import quote

from corecat import ToolError

from . import verify as VF
from .edits import _changed, _item, _lib, _ms, _put, _title
from .plugin import app
from .tools import TOUCHES, can_change, is_ko, stepped

ARXIV_IN = (re.compile(r'arxiv\.org/(?:abs|pdf)/((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7}))', re.I), re.compile(r'10\.48550/arxiv\.(\d{4}\.\d{4,5})', re.I))
OPEN = re.compile(r'^https://(?:proceedings\.mlr\.press|raw\.githubusercontent\.com/mlresearch)/')
SERVED = re.compile(r'^https://(?:openaccess\.thecvf\.com|aclanthology\.org|proceedings\.neurips\.cc|papers\.nips\.cc)/')
CVF = [(re.compile(r'\bCVPR\b|computer vision and pattern recognition', re.I), 'CVPR'), (re.compile(r'\bICCV\b|international conference on computer vision\b', re.I), 'ICCV'),
       (re.compile(r'\bWACV\b|winter conference on applications of computer vision', re.I), 'WACV')]
OPENALEX = 'https://api.openalex.org'
OA_FIELDS = 'id,doi,display_name,publication_year,type,primary_location,locations,authorships'
PDF_MOST = 100 * 1024 * 1024


def _arxiv_in(url) -> str | None:  # arxivIn
    for p in ARXIV_IN:
        m = p.search(str(url or ''))
        if m:
            return m[1]
    return None


def _is_early(venue: str) -> bool:  # isEarly
    return not venue or bool(re.search(r'arxiv|\bcorr\b|biorxiv|medrxiv|openreview|withdrawn|reject|submitted', venue, re.I))


def _surname(authors: str) -> str:  # surname
    first = (re.split(r',|;|&|\band\b', authors)[0] or '').strip().split()
    return first[-1] if first else ''


def _web_link(url):  # webLink
    return url.strip() if isinstance(url, str) and re.match(r'^https?://', url.strip(), re.I) else None


# ---- where they can be fetched from
def _is_pdf(b: bytes) -> bool:
    return b'%PDF-' in b[:1024]


def _direct(url: str) -> bytes | None:  # direct
    try:
        got = app.core.fetch(url, most=PDF_MOST, seconds=45, headers={'Accept': 'application/pdf'}, app='bibcat')
    except app.core.FetchError:
        return None
    return got['bytes'] if got['status'] < 300 and _is_pdf(got['bytes']) else None


def _bytes(url: str) -> bytes | None:  # bytes: the PDF at an address, or none
    if OPEN.search(url):
        return _direct(url)
    if not SERVED.search(url):
        return None
    from . import plugin as P
    try:
        f, _ = P._paper_get(url, P.MAX_PAPER, 80, pdf=True)
        with f:
            b = f.read()
        return b if _is_pdf(b) else None
    except (LookupError, OSError, ValueError) as e:
        print(f'bibcat: find PDF: {url}: {e}')
        return None


# ---- where it came out
def _out_of(item, ref) -> dict | None:  # outOf
    if not _is_early(ref['venue']):
        return {'title': ref['title'], 'first': _surname(ref['authors']), 'venue': ref['venue'], 'year': ref['year'], 'doi': ref['doi']}
    kept = VF.checked_of(item)
    known = kept and kept.get('result')
    if not (known and (known.get('rules') or 0) >= VF.RULES and known.get('why') != 'failed'):
        try:
            known = VF.check(ref)
        except Exception as e:
            print(f'bibcat: find PDF: {e}')
            known = None
    found = (known or {}).get('found')
    if not found or found.get('status') or found.get('kind') not in ('conference', 'journal'):
        return None
    return {'title': found['title'], 'first': ((found.get('authors') or [{}])[0] or {}).get('family') or '', 'venue': found.get('venue') or '',
            'year': str(found.get('year') or ''), 'doi': found.get('doi') or ''}


def _cvf_of(out) -> dict | None:  # cvfOf
    venue = out['venue']
    conf = None if re.search(r'workshop|findings', venue, re.I) else next((c for p, c in CVF if p.search(venue)), None)
    named = re.search(r'\b20\d\d\b', venue)
    try:
        years = [int(named[0])] if named else [int(out['year']), int(out['year']) + 1]
    except (TypeError, ValueError):
        years = []
    years = [y for y in years if y >= (2020 if conf == 'WACV' else 2013)]
    return {'conf': conf, 'years': years} if conf and years else None


def _at_cvf(user, out, conf, year) -> str | None:  # atCvf (plugin.py's /cvf, asked as the account)
    from . import plugin as P
    try:
        return P.cvf(user, title=out['title'], first=out['first'], conf=conf, year=year).get('pdf')
    except Exception as e:
        print(f'bibcat: find PDF: CVF: {e}')
        return None


def _acl_of(doi: str) -> str | None:  # aclOf
    m = re.match(r'^10\.(?:18653|3115)/v1/([\w.-]+)$', doi or '', re.I)
    if not m:
        return None
    i = m[1]
    return f'https://aclanthology.org/{i.upper() if re.match(r"^[a-z]\d\d-\d+$", i, re.I) else i}.pdf'


def _pdf_at(loc) -> str | None:  # pdfAt
    page = re.sub(r'^http:', 'https:', loc.get('landing_page_url') or '')
    nips = re.match(r'^(https://(?:proceedings\.neurips\.cc|papers\.nips\.cc)/paper(?:_files/paper)?/\d{4})/hash/(\w+)-Abstract([\w-]*)\.html$', page)
    pdf = _web_link(loc.get('pdf_url'))
    if pdf:
        return re.sub(r'^http:(?=//proceedings\.mlr\.press/)', 'https:', pdf)
    return f'{nips[1]}/file/{nips[2]}-Paper{nips[3]}.pdf' if nips else _acl_of(re.sub(r'^https://doi\.org/', '', page))


def _openalex(path: str):
    from .tools import fetched_json
    return fetched_json(OPENALEX + path, seconds=15)


def _found_of(raw) -> dict:
    """An OpenAlex work as the check's Found (related.ts's asFound(fromOpenAlex(raw)), as much as fits needs: its title and people)"""
    names = [str((a.get('author') or {}).get('display_name') or '') for a in raw.get('authorships') or []]
    venue = (((raw.get('primary_location') or {}).get('source') or {}).get('display_name')) or ''
    return {'source': 'openalex', 'title': re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', raw.get('display_name') or '')).strip(),
            'authors': [{'family': n.split()[-1] if n.split() else '', 'name': n} for n in names if n][:30], 'year': raw.get('publication_year'),
            'years': [], 'venue': venue, 'kind': 'other', 'doi': re.sub(r'^https?://(?:dx\.)?doi\.org/', '', raw.get('doi') or '', flags=re.I), 'url': '', 'updates': []}


def _in_openalex(ref, out) -> dict:  # inOpenAlex
    published, arxiv, other = [], ref.get('arxiv') or None, None

    def see(raw):
        nonlocal arxiv, other
        for loc in (raw or {}).get('locations') or []:
            number = _arxiv_in(loc.get('pdf_url')) or _arxiv_in(loc.get('landing_page_url'))
            pdf = _pdf_at(loc) if loc.get('is_oa') and not number else None
            arxiv = arxiv or number
            if pdf and loc.get('version') == 'publishedVersion':
                if pdf not in published:
                    published.append(pdf)
            else:
                other = other or pdf
    for doi in dict.fromkeys(d.lower() for d in (ref['doi'], (out or {}).get('doi') or '') if d and not d.startswith('10.48550/')):
        see(_openalex(f'/works/doi:{quote(doi, safe="")}?select={OA_FIELDS}'))
    if (not arxiv or not published) and len(VF.letters(ref['title'])) >= 8:
        for title in [t for t in (ref['title'], VF.parted(ref['title'])) if t]:
            words = re.sub(r'[\W_]+', ' ', title).strip()
            got = _openalex(f'/works?filter=title.search:{quote(words, safe="")}&sort=cited_by_count:desc&per-page=8&select={OA_FIELDS}') or {}
            same = []
            for raw in got.get('results') or []:
                fit = VF.fits(ref, _found_of(raw))
                if fit.get('title') == 'same' and VF.is_it(fit, ref) and fit.get('first') is not False and (fit.get('first') or len(VF.letters(ref['title'])) > 24):
                    same.append(raw)
            for raw in same:
                see(raw)
            if same:
                break
    return {'published': published, 'arxiv': arxiv, 'other': other}


def look(user, item) -> dict:  # look: {bytes, said, more?} or {elsewhere?}
    ref = VF.reference_of(item)
    out = _out_of(item, ref)
    cvf = out and _cvf_of(out)
    where = (cvf['conf'] if len(cvf['years']) > 1 else f'{cvf["conf"]} {cvf["years"][0]}') if cvf else VF.out_in(out['venue'], out['year']) if out else ''
    tried = []

    def published(url):
        nonlocal where
        if not url or url in tried:
            return None
        tried.append(url)
        b = _bytes(url)
        return {'bytes': b, 'at': where or re.sub(r'^https?://([^/]+).*$', r'\1', url), 'url': url} if b else None
    if cvf:
        for year in cvf['years']:
            url = _at_cvf(user, out, cvf['conf'], year)
            if not url:
                continue
            where = f'{cvf["conf"]} {year}'
            got = published(url)
            if got:
                return got
            break
    got = published(_acl_of((out or {}).get('doi') or ref['doi']))
    if got:
        return got
    try:
        known = _in_openalex(ref, out)
    except Exception:
        if not ref.get('arxiv'):
            raise
        known = {'published': [], 'arxiv': ref['arxiv'], 'other': None}
    for url in known['published']:
        got = published(url)
        if got:
            return got
    if known['arxiv']:
        b = _direct(f'https://arxiv.org/pdf/{known["arxiv"]}')
        if not b:
            raise RuntimeError('arXiv')
        return {'bytes': b, 'arxiv': known['arxiv'], 'url': f'https://arxiv.org/pdf/{known["arxiv"]}',
                **({'not_published': where or re.sub(r'^https?://([^/]+).*$', r'\1', known['published'][0])} if where or known['published'] else {})}
    return {'elsewhere': next((x for x in [*known['published'], known['other'], *tried] if x), None)}


def _name(item) -> str:
    title = re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', str((item.get('csl') or {}).get('title') or ''))).strip()[:150]
    return f'{title or "PDF"}.pdf'


def _plan(call):
    lib = _lib(call.user)
    i = _item(lib, call.args.get('id'), trashed_too=False)
    can_change(lib, i)
    if any(isinstance(f, dict) for f in i.get('files') or []) and not call.args.get('again'):
        raise ToolError('bad-args', 'It has a PDF attached already (bibcat_get names it). To look for another, say again: true.')
    if call.store is None:
        raise ToolError('not-allowed', 'This server keeps no files, so a PDF found has nowhere to go.')
    return i


def _card(user, args, lang) -> str:
    lib = _lib(user)
    i = _item(lib, args.get('id'), trashed_too=False)
    return (f'"{_title(i)}"의 무료 PDF를 찾아 내 파일(AppData/bibcat/PDFs)에 넣고 첨부하기: 게재본을 먼저, 없으면 arXiv의 것' if is_ko(lang) else
            f'Find a free PDF of "{_title(i)}", put it in your files (AppData/bibcat/PDFs) and attach it: as published first, else arXiv\'s')


@app.tool('find_pdf', "Find a free PDF of a reference of the bibcat library and attach it, as \"Find PDF\" does: as it was published first (CVF, ACL "
          "Anthology, PMLR, NeurIPS, others OpenAlex knows), else arXiv's (said). Put in the person's files, AppData/bibcat/PDFs; one step. Says where "
          "it came from, or where one can be read if it can't be fetched. (PDF 찾기)",
          params={'id': {'type': 'string', 'description': "The reference's id"}, 'again': {'type': 'boolean', 'description': 'Look even though it has a PDF already'}},
          optional=('again',), kind='change', touches=TOUCHES, card=_card, limit=120, step=True, label={'en': 'Find PDF', 'ko': 'PDF 찾기'})
@stepped({'en': 'Find a PDF', 'ko': 'PDF 찾기'})
def find_pdf(call):
    i = _plan(call)
    try:
        got = look(call.user, i)
    except Exception as e:
        raise ToolError('failed', f'The PDF could not be looked for now ({str(e)[:120]}). Try again later.') from None
    if 'bytes' not in got:
        return {'found': False, **({'read_at': got['elsewhere']} if got.get('elsewhere') else {})}
    data = got['bytes']
    sha = hashlib.sha256(data).hexdigest()
    if any(isinstance(f, dict) and f.get('hash') == sha for f in i.get('files') or []):
        return {'found': True, 'attached_already': True}
    from . import plugin as P
    there = next((n for n in P.having(call.core, call.user['id'], sha) if not call.core.store.in_trash(n)), None)
    if there:  # (the same file there already: that one's attached, as the page links it)
        n, linked = dict(there), True
    else:
        top = call.core.store.appdata(call.user['id'], 'bibcat')
        with call.core.db.lock:
            folder = call.core.store._folder(top, 'PDFs')
        n, linked = call.store.put_file(call.who, _name(i), data, 'application/pdf', folder=folder['id']), False
    _put(call, _changed(i, _ms(), files=[*(i.get('files') or []), {'hash': sha, 'name': n['name'], 'size': len(data), 'node': n['id']}]), 'find-pdf')
    try:
        call.store.use(call.who, n['id'], i['id'], _title(i))
    except Exception:
        pass
    out = {'found': True, 'attached': n['name'], 'from': got['url'], **({'linked_existing_file': True} if linked else {})}
    if got.get('arxiv'):
        out['arxiv'] = got['arxiv']
        if got.get('not_published'):
            out['note'] = f"The published PDF ({got['not_published']}) couldn't be fetched, or isn't free, so this is arXiv's."
    else:
        out['as_published'] = got['at']
    return out
