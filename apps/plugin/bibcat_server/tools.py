"""bibcat's tools, for askcat's models (corecat 1.10's `@app.tool`): what a model may do with the person's library, as the person and as
bibcat, so nothing they couldn't see or do in bibcat itself.

- `find` (read): references of the account's own library by words of their title, authors, year, venue or DOI; 20 at most.
- `get` (read): one in full, as CSL-JSON, with its PDFs the account can read, for the caller to read.
- `add` (change): references made from DOIs or arXiv numbers (or addresses with one in them), put in the library as a page would put
  them, in a collection if one is named. What the approval card shows is what's added: each looked up once, the card and the call
  taking the same (kept a while). The registries are asked by the server, with the identifier alone (as the pages ask them).

Shared collections the account is in are read too (corecat 1.11's share_read), as its page shows them; references in the trash aren't
found; `get` says one is there. The tools that change things are in edits.py, sharing and mail in sending.py."""
import contextvars
import functools
import json
import re
import threading
import time
import unicodedata
import uuid

from corecat import File, Result, ToolError

from .plugin import app, library_of, live, moved_node, stored_list

TOUCHES = {'en': 'your bibcat library', 'ko': 'bibcat 서재'}
MOST = 20


# ---------- reading the library ----------
def _fold(copy, ops) -> tuple[dict, dict]:
    """A share's data as share_read gives it (its copy, the changes after), as one: id -> reference, id -> collection"""
    base = (copy or {}).get('body') or {}
    items = {i['id']: i for i in base.get('items') or [] if isinstance(i, dict) and i.get('id')} if isinstance(base, dict) else {}
    colls = {c['id']: c for c in base.get('collections') or [] if isinstance(c, dict) and c.get('id')} if isinstance(base, dict) else {}
    for o in ops or []:
        body = o.get('body')
        for c in body if isinstance(body, list) else [body]:
            if not isinstance(c, dict) or not c.get('id'):
                continue
            into = items if c.get('kind') == 'item' else colls if c.get('kind') == 'collection' else None
            if into is None:
                continue
            if isinstance(c.get('value'), dict):
                into[c['id']] = c['value']
            else:
                into.pop(c['id'], None)
    return items, colls


def library_all(core, uid) -> dict:
    """The account's library as its page shows it: its own data, and each shared collection it's in (corecat's share_read), each of
    those references and collections marked with its share's id (`share`), the shared root where the account's stub puts it.
    `shares`: id -> {role, name, root, owner (whether the account owns it)}"""
    own = library_of(core, uid)
    items = {k: v for k, v in own['items'].items() if isinstance(v, dict)}
    colls = {k: v for k, v in own['collections'].items() if isinstance(v, dict) and not v.get('stub')}
    stubs = {k: v for k, v in own['collections'].items() if isinstance(v, dict) and v.get('stub')}
    shares = {}
    try:
        got = core.share_read(uid, 'bibcat')
    except Exception:
        got = []
    for s in got:
        its, cs = _fold(s.get('copy'), s.get('ops'))
        root = s.get('root')
        if root not in cs or root in colls:
            continue
        shares[s['id']] = {'role': s.get('role'), 'name': s.get('name') or cs[root].get('name') or '', 'root': root, 'owner': s.get('role') == 'owner'}
        stub = stubs.get(root) or {}
        for c in cs.values():
            colls.setdefault(c['id'], {**c, 'share': s['id']})
        colls[root] = {**cs[root], 'share': s['id'], 'parent': stub.get('parent') if stub.get('parent') in colls else None,
                       **({'rank': stub['rank']} if isinstance(stub.get('rank'), (int, float)) else {})}
        for i in its.values():
            items.setdefault(i['id'], {**i, 'share': s['id']})
    return {'items': items, 'collections': colls, 'shares': shares}


def _library(call) -> dict:
    return library_all(call.core, call.user['id'])


def _plain(s) -> str:
    """For matching: no accents, lower case, hyphens and dashes gone ("Self-slimmed", "selfslimmed": one)"""
    s = unicodedata.normalize('NFKD', str(s or ''))
    s = ''.join(c for c in s if not unicodedata.combining(c)).casefold()
    return re.sub(r'[-\u2010-\u2015\u00ad]', '', s)


def _name(n) -> str:
    if not isinstance(n, dict):
        return ''
    if n.get('literal'):
        return str(n['literal'])
    family = ' '.join(str(n[k]) for k in ('non-dropping-particle', 'family') if n.get(k))
    return ' '.join(x for x in (str(n.get('given') or ''), family) if x).strip()


def _year(csl) -> int | None:
    issued = csl.get('issued') or {}
    try:
        y = issued['date-parts'][0][0]
        return int(y)
    except (KeyError, IndexError, TypeError, ValueError):
        m = re.search(r'\b(1[5-9]\d\d|20\d\d)\b', str(issued.get('literal') or '')) if isinstance(issued, dict) else None
        return int(m[1]) if m else None


def _venue(csl) -> str:
    return str(csl.get('container-title') or csl.get('event-title') or csl.get('collection-title') or (csl.get('publisher') if csl.get('type') in ('article', 'report', 'thesis') else '') or '')


def _authors(csl, most=5) -> list[str]:
    names = [x for x in (_name(n) for n in csl.get('author') or [] if isinstance(csl.get('author'), list)) if x]
    return names[:most] + ([f'and {len(names) - most} more'] if len(names) > most else [])


def _short(i: dict, ids: dict | None = None) -> dict:
    """A reference in a few words; its id as `ids` (short_ids) has it, if given: the start of it that's no other's, for a small model to
    copy right (every tool takes it back)"""
    csl = i.get('csl') or {}
    return {'title': str(csl.get('title') or ''), 'authors': _authors(csl), 'year': _year(csl), 'venue': _venue(csl),
            'doi': str(csl.get('DOI') or ''), 'has_pdf': bool(i.get('files')), **({'tags': list(i['tags'])} if i.get('tags') else {}),
            'id': (ids or {}).get(i['id'], i['id'])}


def _said_collection(name) -> tuple[str, str]:
    """A collection as a model may name it: its words (quotes, "The collection open in bibcat: …" and runs of spaces gone; "A / B" as "A/B"),
    and the id said with it ("(bibcat collection id: X)", as the window's scope gives it), if any"""
    s = str(name or '').strip()
    m = re.search(r'\(?\s*(?:bibcat\s+)?collection\s+id\s*:\s*([^\s)]+)\s*\)?', s, re.I)
    sid = m[1].strip('"\'`') if m else ''
    s = (s[:m.start()] + s[m.end():]) if m else s
    s = re.sub(r'^\s*the collection open in bibcat\s*:\s*', '', s, flags=re.I)
    s = re.sub(r'\s*,?\s*with those inside it\.?\s*$', '', s, flags=re.I).strip().strip('.').strip()
    s = s.strip('"\'`\u201c\u201d\u2018\u2019\u300c\u300d').strip()
    s = re.sub(r'\s*/\s*', '/', re.sub(r'\s+', ' ', s)).strip('/')
    return s, sid


def _collection_tries(lib, name) -> tuple[dict | None, list[dict]]:
    """One of the account's collections (its own and those shared with it) as named: by its id; then its name or path ("A/B") as
    written; then in any case and accents; then without spaces; then a part of one name or path, if only one has it. Gives the one
    found, or none and those it could be (several alike)"""
    cs = [c for c in lib['collections'].values() if isinstance(c, dict) and c.get('id') and not c.get('stub')]
    raw = str(name or '').strip()
    if isinstance(lib['collections'].get(raw), dict) and not lib['collections'][raw].get('stub'):
        return lib['collections'][raw], []
    words, sid = _said_collection(raw)
    if sid and isinstance(lib['collections'].get(sid), dict) and not lib['collections'][sid].get('stub'):
        return lib['collections'][sid], []
    if words in lib['collections'] and not (lib['collections'][words] or {}).get('stub'):
        return lib['collections'][words], []
    paths = {c['id']: _path(lib, c) for c in cs}
    flat = lambda s: re.sub(r'\s+', '', _plain(s))
    for same in (lambda x: x == words, lambda x: _plain(x) == _plain(words), lambda x: flat(x) == flat(words)):
        hit = [c for c in cs if same(str(c.get('name') or ''))] or [c for c in cs if same(paths[c['id']])]
        if len(hit) == 1:
            return hit[0], []
        if hit:
            return None, hit
    part = flat(words)
    hit = [c for c in cs if part and (part in flat(c.get('name')) or part in flat(paths[c['id']]))] if len(part) >= 3 else []
    # (a part of a name and those inside it: the outermost)
    hit = [c for c in hit if not any(o is not c and o['id'] in _ups(lib, c) for o in hit)]
    return (hit[0], []) if len(hit) == 1 else (None, hit)


def _ups(lib, c) -> set:
    out, seen = set(), set()
    while c and c.get('parent') and c['parent'] not in seen:
        seen.add(c['parent']); out.add(c['parent']); c = lib['collections'].get(c['parent'])
    return out


def _collection(lib, name) -> dict | None:
    """One of the account's collections as named (see _collection_tries), or None"""
    return _collection_tries(lib, name)[0]


def _within(lib, root) -> set:
    """A collection and those inside it"""
    out, more = {root['id']}, True
    while more:
        more = False
        for c in lib['collections'].values():
            if isinstance(c, dict) and c.get('parent') in out and c['id'] not in out:
                out.add(c['id'])
                more = True
    return out


def tag_hint(lib, name, how='bibcat_tag and bibcat_untag change tags; find and list take tag') -> str:
    """When a collection asked for by name is none, but a tag is: said, as a small model mixes the two up"""
    want = str(name or '').strip().lower()
    if want and any(want in (str(x).lower() for x in i.get('tags') or []) for i in lib['items'].values() if isinstance(i, dict) and not i.get('trashed')):
        return f' {str(name).strip()!r} is a tag, not a collection: {how}.'
    return ''


def _names(lib) -> str:
    names = sorted(str(c.get('name') or '') for c in lib['collections'].values() if isinstance(c, dict) and not c.get('stub'))
    return ', '.join(names[:30]) + (f' and {len(names) - 30} more' if len(names) > 30 else '') if names else 'none'


# (the advanced search's conditions, for find and list: years, type, tag, with or without a PDF)
FILTERS = {'year_from': {'type': 'integer', 'description': 'Only those from this year on'},
           'year_to': {'type': 'integer', 'description': 'Only those up to this year'},
           'type': {'type': 'string', 'description': 'Only those of this type, as CSL names it (article-journal, paper-conference, article, book, chapter, thesis, …)'},
           'has_pdf': {'type': 'boolean', 'description': 'true: only those with a PDF; false: only those without'}}


def _kept(i, a) -> bool:
    csl, y = i.get('csl') or {}, None
    if a.get('year_from') is not None or a.get('year_to') is not None:
        y = _year(csl)
        if y is None or (a.get('year_from') is not None and y < int(a['year_from'])) or (a.get('year_to') is not None and y > int(a['year_to'])):
            return False
    if a.get('type') and str(csl.get('type') or '') != str(a['type']):
        return False
    if a.get('has_pdf') is not None and bool(i.get('files')) != bool(a['has_pdf']):
        return False
    if a.get('tag') and not any(_plain(t) == _plain(a['tag']) for t in i.get('tags') or []):
        return False
    return True


@app.tool('find', 'Find references in the bibcat library by words: of a topic, their title, abstract, authors, year, venue or DOI; best matches first; gives each one\'s id, title, authors, year, venue, DOI, whether it has a PDF, and matched_in: where the words were found (title, details: authors, year, venue, DOI or tags, abstract, note). Words are matched as written: a paper\'s common name (ResNet, BERT) is often not in its details, so if nothing is found, look again with words of its title or an author\'s surname. One matched only in its abstract may merely mention the topic: say so, or look with in: "title" for those about it. Ids are for other bibcat tools: never show them to the person. (찾기, 검색)',
          params={'words': {'type': 'string', 'description': 'Words to look for, such as a few words of the title, an author\'s surname, or a year'},
                  'collection': {'type': 'string', 'description': "Look only in this collection (its name), and those inside it"},
                  'in': {'type': 'string', 'enum': ['any', 'title'], 'description': 'title: look in titles only (papers about the topic); any (if not said): titles, details and abstracts'},
                  'tag': {'type': 'string', 'description': 'Only those with this tag'}, **FILTERS},
          optional=('collection', 'in', 'tag', *FILTERS), kind='read', touches=TOUCHES, label={'en': 'Find references', 'ko': '참고문헌 찾기'})
def find(call):
    lib = _library(call)
    words = _query(call.args.get('words'))
    if not words:
        raise ToolError('bad-args', 'Give some words to look for.')
    within, titles = None, call.args.get('in') == 'title'
    if call.args.get('collection'):
        within = _within(lib, _collection_named(lib, call.args['collection']))
    found = []
    for i in lib['items'].values():
        if not isinstance(i, dict) or not i.get('id') or i.get('trashed') or (within is not None and not within & set(i.get('collections') or [])) or not _kept(i, call.args):
            continue
        csl = i.get('csl') or {}
        authors = csl.get('author') if isinstance(csl.get('author'), list) else []
        tags = [_plain(t) for t in i.get('tags') or [] if isinstance(t, str)]
        fields = (('title', 2, ' '.join([_plain(csl.get('title')), _plain(csl.get('title-short'))])),
                  ('details', 1.5, ' '.join([*(_plain(_name(n)) for n in authors), str(_year(csl) or ''), _plain(_venue(csl)), _plain(csl.get('DOI')), *tags])),
                  ('abstract', 1, ' '.join([_plain(csl.get('abstract')), _plain(csl.get('keyword'))])),
                  ('note', 1, _plain(i.get('note'))))[:1 if titles else 4]
        score, whole, where = 0.0, 0, set()
        for joined, parts in words:
            best = 0.0
            for name, weight, hay in fields:
                m = 1.0 if joined in hay else (sum(p in hay for p in parts) / len(parts) if parts else 0.0)
                best = max(best, weight * m)
                if m:
                    where.add(name)
            score += best
            whole += any(joined in hay for *_, hay in fields)
        if score:
            found.append((-(whole == len(words)), -score, -(_year(csl) or 0), [n for n, *_ in fields if n in where], i))
    found.sort(key=lambda x: x[:3])
    ids = short_ids(lib['items'])
    out = [{**_short(i, ids), 'matched_in': m} for *_, m, i in found[:MOST]]
    res = {'references': out}
    if found and found[0][0] == 0:
        res['note'] = 'None has all the words: these have some of them, the best first.'
    if len(found) > MOST:
        res['more'] = f'{len(found) - MOST} more: add words to narrow it'
    if not found:
        res['note'] = ('Nothing matched. Words are matched as written: a paper\'s common name (ResNet, BERT) is often not in its details. '
                       'Look again with words of its title or an author\'s surname, in English as the reference has them.')
    return res


# (left out of a search: they'd match nearly everything)
STOP = frozenset('a an and are as at by for from in into is of on or the to with via using based towards toward we our its'.split())


def _query(s) -> list[tuple[str, tuple[str, ...]]]:
    """The words looked for: each whole (hyphens gone, as titles are matched) and, a hyphenated one, its parts too ("fine-tuning":
    "finetuning", or "fine" and "tuning" some way into it); small common words left out"""
    out = []
    for raw in re.split(r'[\s,;]+', str(s or '')):
        joined = _plain(raw).strip('.:()[]"\'')
        if not joined or joined in STOP:
            continue
        parts = [p for p in (_plain(x).strip('.:()[]"\'') for x in re.split(r'[-\u2010-\u2015]', raw)) if p and p not in STOP]
        out.append((joined, tuple(parts) if len(parts) > 1 else ()))
    return list(dict.fromkeys(out))


def _readable(call, i) -> list[File]:
    """The PDFs attached to a reference that the account can read through bibcat"""
    out, has = [], None
    for f in i.get('files') or []:
        if not isinstance(f, dict):
            continue
        nid = f.get('node')
        if not nid and f.get('hash'):
            has = has if has is not None else stored_list(call.core, call.user['id'])
            nid = (has.get(f['hash']) or {}).get('node') or moved_node(call.core, call.user['id'], f['hash'])
        n = live(call.core, nid) if nid else None
        if not n or call.store is None:
            continue
        try:
            o = call.store.object_of(call.who, n['id'])
        except Exception:
            continue
        if not o['locked'] and not call.store.in_trash(n) and all(x.node != n['id'] for x in out):
            out.append(File(n['id']))
    return out


@app.tool('get', 'Get one reference of the bibcat library in full, as CSL-JSON, with its collections, tags, note and its PDF for you to read. (자세히 보기)',
          params={'id': {'type': 'string', 'description': "The reference's id, as find gives it"}}, kind='read', touches=TOUCHES, label={'en': 'Read a reference', 'ko': '참고문헌 보기'})
def get(call):
    lib = _library(call)
    i = _item(lib, call.args.get('id'))
    files = _readable(call, i)
    names = [str(lib['collections'][c].get('name') or '') for c in i.get('collections') or [] if isinstance(lib['collections'].get(c), dict)]
    data = {'id': i['id'], 'csl': i.get('csl') or {}, 'collections': names, 'tags': i.get('tags') or [], 'note': i.get('note') or '',
            'pdfs': len(files), **({'attached': [str(f.get('name') or '') for f in i['files'] if isinstance(f, dict)]} if i.get('files') else {}),
            **({'in_trash': True} if i.get('trashed') else {}),
            **({'in_shared_collection': shared_name(lib, i)} if i.get('share') else {})}
    return Result(data=data, files=files)


# ---------- adding ----------
ARXIV = re.compile(r'(?:arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?$', re.I)
ARXIV_OLD = re.compile(r'^(?:arxiv:\s*)?([a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$', re.I)
DOI = re.compile(r'\b(10\.\d{4,9}/[^\s"<>]+)')


def identify(text: str) -> tuple[str, str] | None:
    """What a line of text identifies, as the pages' lookup.ts reads it: ('doi', doi) or ('arxiv', number); None"""
    from urllib.parse import unquote
    s = str(text or '').strip()
    a = ARXIV.search(s) or ARXIV_OLD.match(s)
    if a and (re.search('arxiv', s, re.I) or re.fullmatch(r'\d{4}\.\d{4,5}(v\d+)?', s)):
        return 'arxiv', a[1]
    d = DOI.search(unquote(s))
    if d:
        doi = re.sub(r'[.,;)\]]+$', '', d[1])
        old = re.match(r'^10\.48550/arxiv\.(.+)$', doi, re.I)
        return ('arxiv', old[1]) if old else ('doi', doi.lower())
    return None


FIELDS = {'type', 'title', 'title-short', 'author', 'editor', 'translator', 'issued', 'accessed', 'container-title', 'container-title-short',
          'collection-title', 'volume', 'issue', 'page', 'number', 'edition', 'publisher', 'publisher-place', 'event-title', 'event-place', 'genre',
          'DOI', 'URL', 'ISBN', 'ISSN', 'PMID', 'PMCID', 'abstract', 'language', 'note', 'number-of-pages', 'archive', 'archive_location'}
PERSON = {'family', 'given', 'literal', 'suffix', 'dropping-particle', 'non-dropping-particle'}
KINDS_OF = {'journal-article': 'article-journal', 'proceedings-article': 'paper-conference', 'posted-content': 'article', 'book-chapter': 'chapter',
            'monograph': 'book', 'edited-book': 'book', 'dissertation': 'thesis', 'other': 'document'}


def tidy(csl: dict) -> dict:
    """What of a registry's CSL is kept, as lookup.ts's tidy keeps it: the variables citation styles know; people's names alone"""
    out = {k: v for k, v in csl.items() if k in FIELDS and v not in (None, '', [])}
    for k in ('ISSN', 'ISBN', 'title', 'container-title'):
        if isinstance(out.get(k), list):
            out[k] = out[k][0] if out[k] else None
    for k in ('author', 'editor', 'translator'):
        if isinstance(out.get(k), list):
            out[k] = [{p: v for p, v in n.items() if p in PERSON} for n in out[k] if isinstance(n, dict)]
    if isinstance(out.get('abstract'), str):
        out['abstract'] = re.sub(r'\s+', ' ', re.sub(r'</?jats:[^>]+>', '', out['abstract'])).strip()
    if isinstance(out.get('DOI'), str):
        out['DOI'] = out['DOI'].lower()
    out['type'] = KINDS_OF.get(str(out.get('type') or ''), str(out.get('type') or 'article-journal'))
    return {k: v for k, v in out.items() if v not in (None, '', [])}


CSL = 'application/vnd.citationstyles.csl+json'


def fetched_json(url: str, accept: str = 'application/json', most: int = 8 * 1024 * 1024, seconds: float = 10):
    """JSON from the web, through corecat's safe fetch (1.13: public addresses only, a size cap, a time limit, corecat's own User-Agent):
    the answer, or None: not there (404, 410). Another answer, or a fetch refused: raised"""
    from .plugin import app as _app
    try:
        got = _app.core.fetch(url, most=most, seconds=seconds, headers={'Accept': accept}, app='bibcat')
    except _app.core.FetchError as e:
        raise RuntimeError(e.message) from None
    if got['status'] in (404, 410):
        return None
    if got['status'] >= 400:
        raise RuntimeError(f'it answered {got["status"]}')
    return json.loads(got['bytes'] or b'null')


def _ask(url: str):
    """A registry asked: its CSL, or None: not there"""
    return fetched_json(url, CSL, 4 * 1024 * 1024, 8)


def look_up(kind: str, ident: str) -> dict | None:
    """The reference an identifier is registered as (Crossref, then DataCite, which has arXiv's), or None"""
    from urllib.parse import quote
    if kind == 'arxiv':
        found = _ask(f'https://api.datacite.org/dois/{CSL}/{quote("10.48550/arXiv." + ident, safe="")}')
        return found and {**tidy(found), 'URL': f'https://arxiv.org/abs/{ident}', 'number': f'arXiv:{ident}', 'publisher': 'arXiv',
                          'type': 'article'}
    found = _ask(f'https://api.crossref.org/works/{quote(ident, safe="")}/transform/{CSL}') or _ask(f'https://api.datacite.org/dois/{CSL}/{quote(ident, safe="")}')
    return found and tidy(found)


_looked, _lock, KEEP = {}, threading.Lock(), 600  # ((kind, id) -> (when, its CSL or None): the card and the call take the same)


def looked_up(kind, ident):
    with _lock:
        had = _looked.get((kind, ident))
        if had and time.time() - had[0] < KEEP:
            return had[1]
    try:
        found = look_up(kind, ident)
    except Exception as e:
        raise ToolError('failed', f'Could not look up {ident}: {str(e)[:120]}. Try again later.') from None
    with _lock:
        for k in [k for k, (at, _) in _looked.items() if time.time() - at >= KEEP]:
            _looked.pop(k, None)
        _looked[(kind, ident)] = (time.time(), found)
    return found


def _key(csl) -> str | None:
    """What identifies one already there, to compare by: its DOI, or its arXiv number"""
    if csl.get('DOI'):
        got = identify(str(csl['DOI']))
        if got:
            return f'{got[0]} {got[1].lower()}'
    for k in ('number', 'URL'):
        got = identify(str(csl.get(k) or ''))
        if got and got[0] == 'arxiv':
            return f'arxiv {got[1].lower()}'
    return None


# ---------- writing, to the bundle each thing is in: the account's own data, or a shared collection's (as the page's shares.ts) ----------
MARKS = ('share', 'stub', 'refused')


def unmarked(v: dict) -> dict:
    return {k: x for k, x in v.items() if k not in MARKS}


def shared_name(lib, thing) -> str:
    sid = (thing or {}).get('share')
    return str(lib['shares'].get(sid, {}).get('name') or '') if sid else ''


def can_change(lib, *things):
    """Refused (not-allowed) where one is in a collection shared with the account to view only"""
    for x in things:
        sid = (x or {}).get('share')
        if sid and lib['shares'].get(sid, {}).get('role') == 'viewer':
            raise ToolError('not-allowed', f'The shared collection "{shared_name(lib, x)}" is shared with you to view only: nothing in it can be changed.')


# (the step a tool's changes are recorded in, to undo them at once: set by `stepped`, with the library as it was when the tool began)
_STEP = contextvars.ContextVar('bibcat_step', default=None)


def stepped(label: dict):
    """A change tool's call done as one step (corecat 1.12): each change write() makes recorded first, what it was and what it's made,
    so bibcat's Undo and askcat's undo put it all back at once (organize's @app.undo does it). `label` is {'en', 'ko'}, said of the call"""
    def wrap(fn):
        @functools.wraps(fn)
        def run(call):
            lib = library_all(call.core, call.user['id'])
            by = str(call.by or '').strip()
            with call.core.step(call, label={k: f'{by}: {v}' if by else v for k, v in label.items()}) as step:
                was = _STEP.set((step, {('item', k): v for k, v in lib['items'].items()} | {('collection', k): v for k, v in lib['collections'].items()}))
                try:
                    out = fn(call)
                finally:
                    _STEP.reset(was)
            if isinstance(out, Result):
                out.undo = out.undo or step
                return out
            return Result(text=out, undo=step) if isinstance(out, str) else Result(data=out, undo=step)
        return run
    return wrap


def write(core, uid, kind, value: dict, what: str, gone: bool = False):
    """One change put where it belongs: the share it's marked with, else the account's own data (gone: taken away there). Within a
    step (`stepped`), recorded there first"""
    from fastapi import HTTPException
    sid = value.get('share')
    body = {'kind': kind, 'id': value['id'], 'value': None if gone else unmarked(value)}
    rec = _STEP.get()
    if rec is not None:
        step, now = rec
        before = now.get((kind, value['id']))
        step.undo({'kind': kind, 'id': value['id'], 'before': unmarked(before) if isinstance(before, dict) else None, 'after': body['value']})
        if gone:
            now.pop((kind, value['id']), None)
        else:
            now[(kind, value['id'])] = value
    oid = f'tool-{what}-{value["id"]}-{time.time_ns()}'
    if not sid:
        core.sync_put(uid, 'bibcat', body, id=oid)
        return
    try:
        core.share_put(uid, 'bibcat', sid, body, id=oid)
    except HTTPException as e:
        raise ToolError('not-allowed' if e.status_code == 403 else 'not-found' if e.status_code == 404 else 'failed',
                        "That shared collection can't be changed by you now (you may view it only, or have left it)." if e.status_code in (403, 404) else str(e.detail)) from None


def file_into(core, uid, i: dict, c: dict, now: int) -> str | None:
    """A reference put in collection `c`, as the page's guard does it: in the same bundle, filed; unfiled and the account's own, moved into
    the shared collection; else copied there (each bundle has its own). What was done, or None: there already"""
    if c['id'] in (i.get('collections') or []):
        return None
    if i.get('share') == c.get('share'):
        write(core, uid, 'item', {**i, 'collections': [*(i.get('collections') or []), c['id']], 'modified': now}, 'file')
        return 'filed'
    if not i.get('share') and not i.get('collections'):
        write(core, uid, 'item', i, 'move', gone=True)
        write(core, uid, 'item', {**unmarked(i), 'collections': [c['id']], 'modified': now, **({'share': c['share']} if c.get('share') else {})}, 'move')
        return 'moved'
    copy = {**unmarked(i), 'id': str(uuid.uuid4()), 'collections': [c['id']], 'modified': now, **({'share': c['share']} if c.get('share') else {})}
    write(core, uid, 'item', copy, 'copy')
    return 'copied'


def file_out(core, uid, i: dict, c: dict, now: int) -> str | None:
    """Taken out of collection `c`; in a shared one and filed nowhere else there, it comes back to the account's own (as the page's)"""
    if c['id'] not in (i.get('collections') or []):
        return None
    rest = [x for x in i.get('collections') or [] if x != c['id']]
    if i.get('share') and not rest:
        write(core, uid, 'item', i, 'out', gone=True)
        write(core, uid, 'item', {**unmarked(i), 'collections': [], 'modified': now}, 'out')
        return 'back in your own library'
    write(core, uid, 'item', {**i, 'collections': rest, 'modified': now}, 'out')
    return 'taken out'


def where(lib, c, ko=False) -> str:
    """A collection as a card names it: shared ones said so"""
    name = f'"{c.get("name") or ""}"'
    if not c.get('share'):
        return name
    return name + (' (공유 컬렉션: 함께 쓰는 사람들도 봐요)' if ko else ' (shared: the others in it see this)')


TEXT_MOST = 200
FILE_MOST = 8 * 1024 * 1024


def _file_text(user, said) -> str:
    """A .bib, .ris or .json of the person's files (by its id, as askcat's window attaches it, or its name), as text"""
    from types import SimpleNamespace
    from corecat.storage.store import Who
    from .edits import file_node
    from .plugin import app as _app
    call = SimpleNamespace(user=user, store=getattr(_app.core, 'store', None), who=Who(user, 'bibcat', picks=True))
    n = file_node(call, said, '')
    if not call.store.may(call.who, n):
        call.store.pick(call.who, n['id'])
    o = call.store.object_of(call.who, n['id'])
    if o['locked']:
        raise ToolError('not-allowed', "It's locked (in a vault): bibcat can't read what's in it.")
    if o['size'] > FILE_MOST:
        raise ToolError('too-big', f'{n["name"]} is too big to read as references (at most {FILE_MOST // 1024 // 1024} MB).')
    return b''.join(call.store.read(o)).decode('utf-8', 'replace')


def plan(user, args) -> dict:
    """What add will do, from the library as it is: {add: [csl], there: [titles], unknown: [what], collection: the one or None}"""
    from .plugin import app as _app
    lib = library_all(_app.core, user['id'])
    what = [x for x in (args.get('ids') or []) if str(x).strip()]
    read = []
    if args.get('file') and not args.get('text'):
        args = {**args, 'text': _file_text(user, args['file'])}
    if args.get('text'):
        from .formats import parse
        how, read = parse(args['text'])
        if not read:
            raise ToolError('bad-args', 'No reference could be read from text: give BibTeX (@article{…}), RIS (TY  - …) or CSL-JSON.')
        if len(read) > TEXT_MOST:
            raise ToolError('too-big', f'{len(read)} references in text: at most {TEXT_MOST} at once.')
    if not what and not read:
        raise ToolError('bad-args', 'Give one or more DOIs or arXiv numbers, or text (BibTeX, RIS or CSL-JSON).')
    if len(what) > 10:
        raise ToolError('too-big', 'At most 10 at once.')
    coll = None
    if args.get('collection'):
        coll = _collection_named(lib, args['collection'])
        can_change(lib, coll)
    have = {k: i for i in lib['items'].values() if isinstance(i, dict) and not i.get('trashed') and (k := _key(i.get('csl') or {}))}
    out, seen = {'add': [], 'there': [], 'there_new': [], 'unknown': [], 'collection': coll}, set()
    for x in what:
        got = identify(str(x))
        if not got:
            raise ToolError('bad-args', f'{x!r} is not a DOI or an arXiv number (or an address with one in it).')
        key = f'{got[0]} {got[1].lower()}'
        if key in seen:
            continue
        seen.add(key)
        if key in have:
            # (looked up too: what it says now, to merge into the one there, or put over it, as the person chooses)
            out['there'].append(have[key])
            out['there_new'].append(looked_up(*got))
            continue
        csl = looked_up(*got)
        if not csl or not csl.get('title'):
            out['unknown'].append(str(x))
            continue
        out['add'].append(csl)
    for csl in read:  # (as read: those there already, by DOI or arXiv number, to merge, overwrite or keep)
        csl = {**tidy(csl), **{k: csl[k] for k in ('citation-key', 'keyword') if csl.get(k)}}
        key = _key(csl)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        if key in have:
            out['there'].append(have[key])
            out['there_new'].append(csl)
            continue
        out['add'].append(csl)
    return out


# ---- those there already (task 63): merged (the one there's own fields kept, those it hasn't filled from the new one), overwritten (the
# new one's over its own) or kept; its tags, collections, notes and attachments stay each time
SAME_FIELDS = (('title', 'Title', '제목'), ('author', 'Authors', '저자'), ('issued', 'Date', '날짜'), ('container-title', 'Venue', '학회·저널'),
               ('volume', 'Volume', '권'), ('issue', 'Issue', '호'), ('page', 'Pages', '쪽'), ('publisher', 'Publisher', '출판사'), ('DOI', 'DOI', 'DOI'),
               ('URL', 'URL', 'URL'))
SAME_HOW = ('merge', 'overwrite', 'keep', 'apart')  # (apart: added as one of its own after all, as another edition)


def _empty(v) -> bool:
    return v is None or v == '' or v == [] or v == {}


def _shown(k, v) -> str:
    if _empty(v):
        return ''
    if k in ('author', 'editor') and isinstance(v, list):
        return '; '.join(str(n.get('literal') or ', '.join(x for x in (n.get('family'), n.get('given')) if x)) for n in v if isinstance(n, dict))
    if k == 'issued' and isinstance(v, dict):
        return '-'.join(str(x) for x in ((v.get('date-parts') or [[]])[0] or [])) or str(v.get('literal') or '')
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return s if len(s) <= 120 else s[:119] + '…'


def differences(was: dict, now: dict, ko=False) -> list[str]:
    out = []
    for k, en, kr in SAME_FIELDS:
        a, b = _shown(k, was.get(k)), _shown(k, now.get(k))
        if b and a.casefold() != b.casefold():
            out.append(f'{kr if ko else en}: {a or ("(없음)" if ko else "(none)")} → {b}')
    return out


def combined(have: dict, csl: dict | None, how: str, collections: list, now: int) -> dict:
    fields = have.get('csl') or {}
    if csl and how == 'merge':
        fields = {**csl, **{k: v for k, v in fields.items() if not _empty(v)}}
    elif csl and how == 'overwrite':
        fields = {**fields, **csl}
    value = {**have, 'csl': fields, 'collections': [*(have.get('collections') or []), *(c for c in collections if c not in (have.get('collections') or []))], 'modified': now}
    if fields != (have.get('csl') or {}):
        value.pop('checked', None)  # (what it was checked as is no longer what it says)
    return value


def is_ko(lang) -> bool:
    """Korean, however the caller spells it: 'ko', 'ko-KR', 'ko_KR'"""
    return str(lang or '').strip().lower().replace('_', '-').split('-')[0] == 'ko'


def _card(user, args, lang):
    from corecat import views as V
    p = plan(user, args)
    ko = is_ko(lang)
    c = p['collection']
    at = c and where(None, c, ko)
    lines = []
    if p['add']:
        lines.append((f'bibcat 서재의 {at} 컬렉션에 참고문헌 {len(p["add"])}개 추가:' if c else f'bibcat 서재에 참고문헌 {len(p["add"])}개 추가:')
                     if ko else (f'Add {len(p["add"])} to the collection {at} in your bibcat library:' if c else f'Add {len(p["add"])} to your bibcat library:'))
        lines += [f'- {c["title"]}' + (f' ({_year(c)})' if _year(c) else '') for c in p['add']]
    blocks = []
    if p['add'] and (args.get('text') or args.get('file')):
        blocks.append(V.checks('new', [{'id': f'n{k}', 'text': str(x.get('title') or x.get('DOI') or ''), **({'aside': str(_year(x))} if _year(x) else {})}
                                       for k, x in enumerate(p['add'])], label='추가할 것' if ko else 'To add'))
    if p['there']:
        name = c and str(c.get('name') or '')
        lines.append(('이미 서재에 있음' + (f' ("{name}"에도 넣음)' if c else '') + ': 합치기, 덮어쓰기, 유지 중에서 골라요. 메모, 태그, 컬렉션, PDF는 그대로 남아요.') if ko else
                     ('Already in the library' + (f' (put in "{name}" too)' if c else '') + ': merge, overwrite or keep each. Its notes, tags, collections and PDFs stay.'))
        words = {'merge': ('합치기', 'Merge'), 'overwrite': ('덮어쓰기', 'Overwrite'), 'keep': ('유지', 'Keep'), 'apart': ('따로 추가', 'Add separately'), 'all': ('위와 같이', 'As above')}
        opt = lambda h: {'id': h, 'text': words[h][0 if ko else 1]}
        blocks.append(V.choice('all', '이미 있는 것 모두' if ko else 'All those already there', [opt(h) for h in SAME_HOW], value=_how(args.get('already'))))
        for k, (i, csl) in enumerate(zip(p['there'], p['there_new'])):
            title = (i.get('csl') or {}).get('title') or i['id']
            diff = differences(i.get('csl') or {}, csl or {}, ko) if csl else []
            lines.append(f'- {title}')
            lines += [f'  {d}' for d in diff[:6]] or [f'  {"정보가 같아요" if ko else "The same details"}']
            blocks.append(V.choice(f'r{k}', _line200(title), [opt('all'), *(opt(h) for h in SAME_HOW)], value='all'))
    if p['unknown']:
        lines.append(('찾지 못해 넣지 않음: ' if ko else 'Not found, not added: ') + ', '.join(p['unknown']))
    text = '\n'.join(lines) or ('추가할 것 없음' if ko else 'Nothing to add')
    return V.Card(text, V.view(*blocks, summary=_line200(lines[0] if lines else text))) if blocks else text


def _line200(s) -> str:
    s = str(s)
    return s if len(s) <= 200 else s[:199] + '…'


def _how(v) -> str:
    return v if v in SAME_HOW else 'merge'


@app.tool('add', 'Add references to the bibcat library by their DOIs or arXiv numbers, or from text in BibTeX, RIS or CSL-JSON (as Import does; '
          'one written by hand too, as CSL-JSON), optionally into a collection; gives the ids of those added. (추가, 가져오기)',
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': 'DOIs or arXiv numbers, or addresses with one in them (at most 10)'},
                  'text': {'type': 'string', 'description': f'Or references as text: BibTeX, RIS or CSL-JSON (at most {TEXT_MOST})'},
                  'file': {'type': 'string', 'description': "Or a .bib, .ris or .json file of the person's to import: its id (an attached file part's) or its name in their files"},
                  'collection': {'type': 'string', 'description': "An existing collection's name to put them in"},
                  'already': {'type': 'string', 'description': 'For those in the library already: merge (fill in what it lacks; the default), overwrite (the new details over it), keep (as it is) or apart (added as one of its own, another edition). The person may choose otherwise on the card'}},
          optional=('ids', 'text', 'file', 'collection', 'already'), kind='change', touches=TOUCHES, card=_card, limit=60, step=True, label={'en': 'Add references', 'ko': '참고문헌 추가'})
@stepped({'en': 'Add references', 'ko': '참고문헌 추가'})
def add(call):
    p = plan(call.user, call.args)
    uid, now = call.user['id'], int(time.time() * 1000)
    lib = library_all(call.core, uid)
    coll = p['collection']
    last = max([0, *(i.get('rank') if isinstance(i.get('rank'), (int, float)) else i.get('added') or 0 for i in lib['items'].values() if isinstance(i, dict))])
    added, filed = [], []
    hows = []
    for k, (i, csl) in enumerate(zip(p['there'], p['there_new'])):
        # (as chosen for this one on the card, else for all of them there, else as the call says; merged if nothing says)
        a = call.answer
        row = a.value(f'r{k}') if a is not None else None
        hows.append(row if row in SAME_HOW else _how(a.value('all') if a is not None else call.args.get('already')))
    apart = [csl for how, csl in zip(hows, p['there_new']) if how == 'apart' and csl]
    if (call.args.get('text') or call.args.get('file')) and call.answer is not None:
        keep = call.answer.ticked('new')
        p['add'] = [x for k, x in enumerate(p['add']) if f'n{k}' in keep]
    for k, csl in enumerate([*p['add'], *apart]):
        iid = str(uuid.uuid4())
        value = {'id': iid, 'csl': csl, 'tags': [], 'collections': [coll['id']] if coll else [], 'files': [], 'note': '', 'added': now + k,
                 'modified': now + k, 'rank': max(last, now) + k + 1, **({'share': coll['share']} if coll and coll.get('share') else {})}
        write(call.core, uid, 'item', value, 'add')
        added.append({'id': iid, 'title': csl.get('title'), 'year': _year(csl)})
    for i, csl, how in zip(p['there'], p['there_new'], hows):
        if how == 'apart' and csl:
            continue
        if how != 'keep' and csl and (not i.get('share') or (lib['shares'].get(i['share']) or {}).get('role') != 'viewer'):
            value = combined(i, csl, how, [coll['id']] if coll and coll.get('share') == i.get('share') else [], now)
            if value['csl'] != (i.get('csl') or {}) or value['collections'] != (i.get('collections') or []):
                write(call.core, uid, 'item', value, how)
            if coll and coll.get('share') != i.get('share'):
                file_into(call.core, uid, value, coll, now)
        elif coll:
            file_into(call.core, uid, i, coll, now)
        filed.append({'id': i['id'], 'title': (i.get('csl') or {}).get('title'), 'done': how if csl else 'keep'})
    return {'added': added, **({'already_there': filed} if filed else {}), **({'not_found': p['unknown']} if p['unknown'] else {}),
            **({'collection': coll.get('name')} if coll else {})}


# ---------- reading more (task 60): the tree, a list, a PDF's text, notes, export, related works, duplicates ----------
LIST_MOST = 200


def _own_collections(lib) -> list[dict]:
    return [c for c in lib['collections'].values() if isinstance(c, dict) and c.get('id') and not c.get('stub')]


def _path(lib, c) -> str:
    """A collection's names from the top: "Thesis/Cats\""""
    names, seen = [], set()
    while c and c['id'] not in seen:
        seen.add(c['id'])
        names.append(str(c.get('name') or ''))
        c = lib['collections'].get(c.get('parent')) if c.get('parent') else None
    return '/'.join(reversed(names))


def _live_items(lib) -> list[dict]:
    return [i for i in lib['items'].values() if isinstance(i, dict) and i.get('id') and not i.get('trashed')]


def _rank(i) -> float:
    r = i.get('rank')
    return r if isinstance(r, (int, float)) else (i.get('added') or 0)


def _collection_named(lib, name) -> dict:
    """A collection by its id, name or path, or a part of one name only one has; else not-found saying what was tried, and the
    choices (several alike) or the closest names"""
    c, alike = _collection_tries(lib, name)
    if c:
        return c
    words = _said_collection(name)[0] or str(name or '')
    tried = 'tried its id, the name or path as written, in any case, without spaces, and as a part of one name'
    after = (' Never ask the person to paste titles or lists bibcat has: call bibcat_collections for the names and ids, then name one by '
             'its id or path.')
    if alike:
        raise ToolError('bad-args', f'{len(alike)} collections fit {words!r}: ' + '; '.join(f'{_path(lib, x)!r} (id {x["id"]})' for x in alike[:12])
                        + '. Name one by its path or id.' + after)
    import difflib
    cs = [x for x in lib['collections'].values() if isinstance(x, dict) and x.get('id') and not x.get('stub')]
    near = difflib.get_close_matches(_plain(words), {_plain(_path(lib, x)): _path(lib, x) for x in cs}.keys(), n=5, cutoff=0.4)
    by = {_plain(_path(lib, x)): _path(lib, x) for x in cs}
    raise ToolError('not-found', f'No collection is named {words!r} ({tried}).'
                    + (f' The closest: {", ".join(repr(by[n]) for n in near)}.' if near else '')
                    + f' The collections: {_names(lib)}.' + tag_hint(lib, words) + after)


@app.tool('collections', "List the bibcat library's collections as a tree: each one's id, name, path and how many references are in it (itself, and with those inside it). Ids are for other bibcat tools: never show them to the person. (컬렉션 목록)",
          params={}, kind='read', touches=TOUCHES, label={'en': 'List collections', 'ko': '컬렉션 목록'})
def collections(call):
    lib = _library(call)
    cs, items = _own_collections(lib), _live_items(lib)
    def node(c):
        inside = sorted((x for x in cs if x.get('parent') == c['id']), key=lambda x: (x.get('rank') if isinstance(x.get('rank'), (int, float)) else float('inf'), _plain(x.get('name'))))
        within = _within(lib, c)
        return {'id': c['id'], 'name': c.get('name') or '', 'path': _path(lib, c),
                'references': sum(c['id'] in (i.get('collections') or []) for i in items),
                'with_inside': sum(bool(within & set(i.get('collections') or [])) for i in items),
                **({'shared': {'role': lib['shares'][c['share']]['role'], 'name': shared_name(lib, c)}} if c.get('share') in lib['shares'] and c['id'] == lib['shares'][c['share']]['root'] else {}),
                **({'inside': [node(x) for x in inside]} if inside else {})}
    ids = {c['id'] for c in cs}
    tops = sorted((c for c in cs if not c.get('parent') or c.get('parent') not in ids), key=lambda x: (x.get('rank') if isinstance(x.get('rank'), (int, float)) else float('inf'), _plain(x.get('name'))))
    out = {'collections': [node(c) for c in tops][:LIST_MOST], 'total': len(cs), 'references_in_library': len(items),
           'unfiled': sum(not (i.get('collections') or []) for i in items)}
    return out


@app.tool('list', "List the references of the bibcat library, of a collection, a tag or the trash, in the library's order, by pages: the tool to show the person their whole list or a collection's. A page that isn't the whole list starts with shown: ask for the next pages before saying a reference isn't there; gives each one's id, title, authors, year, venue, DOI, whether it has a PDF, and the total. Ids are for other bibcat tools: never show them to the person. To sort, split or regroup references into collections, use bibcat_outline (with collection for one) instead. (목록, 보기)",
          params={'collection': {'type': 'string', 'description': "A collection's name, path (\"A/B\") or id; those inside it too"},
                  'tag': {'type': 'string', 'description': 'Only those with this tag'},
                  'trash': {'type': 'boolean', 'description': 'List the trash instead'},
                  'unfiled': {'type': 'boolean', 'description': 'Only those in no collection'}, **FILTERS,
                  'offset': {'type': 'integer', 'description': 'How many to skip (from 0)'},
                  'limit': {'type': 'integer', 'description': f'How many at most (50 if not said, {LIST_MOST} at most)'}},
          optional=('collection', 'tag', 'trash', 'unfiled', 'offset', 'limit', *FILTERS), kind='read', touches=TOUCHES, label={'en': 'List references', 'ko': '참고문헌 목록'})
def list_(call):
    lib, a = _library(call), call.args
    trash = bool(a.get('trash'))
    items = [i for i in lib['items'].values() if isinstance(i, dict) and i.get('id') and bool(i.get('trashed')) == trash]
    if a.get('collection'):
        within = _within(lib, _collection_named(lib, a['collection']))
        items = [i for i in items if within & set(i.get('collections') or [])]
    if a.get('unfiled'):
        items = [i for i in items if not (i.get('collections') or [])]
    items = [i for i in items if _kept(i, a)]
    items.sort(key=(lambda i: -(i.get('trashed') or 0)) if trash else _rank)
    offset, limit = max(0, int(a.get('offset') or 0)), min(LIST_MOST, max(1, int(a.get('limit') or 50)))
    page = items[offset:offset + limit]
    out = {}
    if offset + limit < len(items):
        out['shown'] = f'{offset + 1}–{offset + len(page)} of {len(items)}: NOT the whole list; {len(items) - offset - len(page)} more come with offset {offset + limit}'
    ids = short_ids(lib['items'])
    out |= {'references': [_short(i, ids) | ({'tags': i['tags']} if i.get('tags') else {}) for i in page], 'total': len(items), 'offset': offset}
    if offset + limit < len(items):
        out['more'] = f'{len(items) - offset - limit} more: ask again with offset {offset + limit}'
    return out



def short_ids(ids) -> dict:
    """Each id's start, 8 letters or as many more as make it no other's: what outline shows, for a small model to copy right (_item and
    organize take them back)"""
    ids, out = list(ids), {}
    for x in ids:  # (sorted, a clash is the one beside it: no need to look at them all)
        out[x] = x
    s = sorted(ids)
    for k, x in enumerate(s):
        n = 8
        near = [y for y in (s[k - 1] if k else None, s[k + 1] if k + 1 < len(s) else None) if y]
        while n < len(x) and any(y.startswith(x[:n]) for y in near):
            n += 1
        out[x] = x[:n]
    return out


def whole_id(lib, said: str) -> str:
    """An id, or the start of one (6 or more letters, no other's): the whole id; else as it was said"""
    if said in lib['items'] or len(said) < 6:
        return said
    by = [k for k in lib['items'] if k.startswith(said)]
    return by[0] if len(by) == 1 else said


def _item(lib, iid, trashed_too=True) -> dict:
    """A reference by its id; or, as a model may give it, the start of its id (6 or more of its letters, if no other's starts so), or
    its title (whole, case and accents aside, if only one has it)"""
    said = str(iid or '').strip().strip('"\'')
    i = lib['items'].get(said) if said else None
    if not isinstance(i, dict) and said:
        live = [x for x in lib['items'].values() if isinstance(x, dict) and x.get('id') and (trashed_too or not x.get('trashed'))]
        by = [x for x in live if len(said) >= 6 and x['id'].startswith(said)] or [x for x in live if _plain((x.get('csl') or {}).get('title')).strip() == _plain(said).strip()]
        if len(by) > 1:
            raise ToolError('bad-args', f'{said!r} is more than one reference: ' + '; '.join(f'{(x.get("csl") or {}).get("title")} (id {x["id"]})' for x in by[:6]) + '. Give its id.')
        i = by[0] if by else None
    if not isinstance(i, dict) or (i.get('trashed') and not trashed_too):
        raise ToolError('not-found', f'No reference has the id {said!r}. Use bibcat_find or bibcat_list first (an id, the start of one, or a title as it is).')
    return i


PAGES_AT_ONCE = 10


def _pages(said: str) -> list[int]:
    out = []
    for part in str(said).replace(' ', '').split(','):
        m = re.fullmatch(r'(\d+)(?:-(\d+))?', part)
        if not m or int(m[1]) < 1 or (m[2] and int(m[2]) < int(m[1])):
            raise ToolError('bad-args', f'pages is like "3", "3-5" or "1,4": not {said!r}.')
        out += range(int(m[1]), int(m[2] or m[1]) + 1)
        if len(out) > PAGES_AT_ONCE:
            raise ToolError('too-big', f'At most {PAGES_AT_ONCE} pages at once: ask for fewer.')
    return sorted(set(out))


@app.tool('fulltext', "Read pages of a reference's attached PDF: gives the text of those pages (at most 10 at once).",
          params={'id': {'type': 'string', 'description': "The reference's id"},
                  'pages': {'type': 'string', 'description': 'Which pages, from 1: "3", "3-5" or "1,4" (1-3 if not said)'},
                  'pdf': {'type': 'integer', 'description': 'Which of its PDFs, from 1, if it has more than one (1 if not said)'}},
          optional=('pages', 'pdf'), kind='read', touches=TOUCHES, label={'en': 'Read a PDF', 'ko': 'PDF 읽기'})
def fulltext(call):
    i = _item(_library(call), call.args.get('id'))
    pages = _pages(call.args.get('pages') or '1-3')
    files = _readable(call, i)
    if not files:
        raise ToolError('not-found', 'It has no PDF you can read here (none attached, or locked with your vault: open it in bibcat). bibcat_get says what it has.')
    k = int(call.args.get('pdf') or 1)
    if not 1 <= k <= len(files):
        raise ToolError('bad-args', f'It has {len(files)} PDF{"s" if len(files) > 1 else ""}: pdf is 1 to {len(files)}.')
    title = str((i.get('csl') or {}).get('title') or i['id'])
    return Result(f'{title}, page{"s" if len(pages) > 1 else ""} {", ".join(map(str, pages))}.', files=[File(files[k - 1].node, pages=pages, type='application/pdf')])


@app.tool('notes', "Read the notes of one or more references: gives each one's id, title and note.",
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': "The references' ids (at most 50)"}},
          kind='read', touches=TOUCHES, label={'en': 'Read notes', 'ko': '노트 읽기'})
def notes(call):
    lib, ids = _library(call), list(dict.fromkeys(call.args.get('ids') or []))
    if not ids or len(ids) > 50:
        raise ToolError('bad-args' if not ids else 'too-big', 'Give 1 to 50 ids.')
    return {'notes': [{'id': i['id'], 'title': (i.get('csl') or {}).get('title') or '', 'note': i.get('note') or ''} for i in (_item(lib, x) for x in ids)]}


# (BibTeX made here, for a model: as the page's export (citation-js) makes it in kind, not to the letter)
BIB_TYPES = {'article-journal': 'article', 'article-magazine': 'article', 'article-newspaper': 'article', 'paper-conference': 'inproceedings',
             'chapter': 'incollection', 'book': 'book', 'thesis': 'phdthesis', 'report': 'techreport', 'webpage': 'online', 'dataset': 'misc'}


def _bib_name(n) -> str:
    if not isinstance(n, dict):
        return ''
    if n.get('literal'):
        return '{' + str(n['literal']) + '}'
    family = ' '.join(str(n[k]) for k in ('non-dropping-particle', 'family') if n.get(k))
    return ', '.join(x for x in (family, str(n.get('suffix') or ''), str(n.get('given') or '')) if x)


def _bib_value(s) -> str:
    return re.sub(r'(?<!\\)([&%#])', r'\\\1', str(s)).replace('\n', ' ')


ARXIV_IN = re.compile(r'(?:arxiv[:.]\s*|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})', re.I)


def preprint_of(csl) -> str | None:
    """An arXiv preprint's number (as the page's preprintOf): one known by its arXiv number and published nowhere else"""
    venue = str(csl.get('container-title') or '')
    if (venue and 'arxiv' not in venue.lower()) or (csl.get('type') and csl.get('type') not in ('article', 'manuscript', 'preprint')):
        return None
    for x in (csl.get('number'), csl.get('URL'), csl.get('DOI')):
        m = ARXIV_IN.search(str(x or ''))
        if m:
            return m[1]
    return None


def protect_title(v: str) -> str:
    """A BibTeX title (as the page's protectTitle): braces only round a word with a capital past its first letter (LoRA, BERT, GPT-3)"""
    out, depth, k = [], 0, 0
    while k < len(v):
        ch = v[k]
        if ch == '\\':
            out.append(v[k:k + 2]); k += 2; continue
        if ch in '{}':
            depth += 1 if ch == '{' else -1; out.append(ch); k += 1; continue
        m = re.match(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*', v[k:]) if depth == 0 else None
        if not m:
            out.append(ch); k += 1; continue
        w = m[0]
        out.append('{' + w + '}' if any(re.search('[A-Z]', p[1:]) for p in w.split('-')) else w)
        k += len(w)
    return ''.join(out)


def bib_key(i) -> str:
    """As the page's keyOf: the first author's family name, the year, the title's first word (as Zotero makes them)"""
    csl = i.get('csl') or {}
    a = (csl.get('author') or [{}])[0] if isinstance(csl.get('author'), list) and csl.get('author') else {}
    name = re.sub(r'[^\w]|_', '', unicodedata.normalize('NFKD', str(a.get('family') or a.get('literal') or 'anon')).lower()) if isinstance(a, dict) else 'anon'
    word = next((w for w in str(csl.get('title') or '').lower().split() if len(w) > 3 and w not in ('the', 'and', 'with', 'from', 'for', 'that', 'this')), '')
    return f'{name}{_year(csl) or ""}{re.sub(r"[^\w]|_", "", word)}'


_UNSAFE = re.compile(r'(?:</?.*?>|[\x20-\x2F\x3A-\x40\x5B-\x5E\x60\x7B-\x7F])+')


def _first_word(s) -> str:
    words = _UNSAFE.split(re.sub(r'[^\x20-\x7F]+', '', unicodedata.normalize('NFKD', str(s or ''))))
    return next((w for w in words if w and w.lower() not in ('the', 'a', 'an')), '')


def bib_label(i) -> str:
    """A BibTeX key as the page's export gives it (citation-js's label): the reference's own key if it has one, else the first author's
    family name, the year, and the year's letter or the title's first word, as written (Hu2021LoRA)"""
    csl = i.get('csl') or {}
    own = str(csl.get('citation-key') or '')
    if own and not _UNSAFE.search(own):
        return own
    a = csl.get('author')
    a = a[0] if isinstance(a, list) and a and isinstance(a[0], dict) else {}
    parts = (csl.get('issued') or {}).get('date-parts') if isinstance(csl.get('issued'), dict) else None
    year = parts[0][0] if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0] else ''
    label = _first_word(a.get('family') or a.get('literal')) + str(year or '') + (str(csl.get('year-suffix') or '') or _first_word(csl.get('title')))
    return label or _UNSAFE.sub('', str(i.get('id') or ''))


def bibtex(items) -> str:
    out, used = [], set()
    for i in items:
        csl = i.get('csl') or {}
        key = base = bib_label(i) or 'ref'
        n = 0
        while key in used:
            n += 1
            key = base + chr(ord('a') + (n - 1) % 26) + (str((n - 1) // 26) if n > 26 else '')
        used.add(key)
        kind = BIB_TYPES.get(str(csl.get('type') or ''), 'misc')
        f = {}
        for role in ('author', 'editor'):
            if isinstance(csl.get(role), list) and csl[role]:
                f[role] = ' and '.join(x for x in map(_bib_name, csl[role]) if x)
        eprint = preprint_of(csl)
        if eprint:
            kind = 'misc'  # (as arXiv gives it: no journal, its number as the eprint)
        if csl.get('title'):
            f['title'] = protect_title(_bib_value(csl['title']))
        venue = csl.get('container-title') or csl.get('event-title')
        if venue:
            f['journal' if kind == 'article' else 'booktitle'] = _bib_value(venue)
        if _year(csl):
            f['year'] = str(_year(csl))
        for k, b in (('volume', 'volume'), ('issue', 'number'), ('publisher', 'publisher'), ('publisher-place', 'address'), ('edition', 'edition'),
                     ('ISBN', 'isbn'), ('ISSN', 'issn')):
            if csl.get(k):
                f[b] = _bib_value(csl[k])
        if csl.get('page'):
            f['pages'] = re.sub(r'\s*[-\u2013]\s*', '--', str(csl['page']))
        if csl.get('number') and 'number' not in f:
            f['number'] = _bib_value(csl['number'])
        if kind == 'phdthesis' and csl.get('publisher'):
            f['school'] = f.pop('publisher')
        if kind == 'techreport' and csl.get('publisher'):
            f['institution'] = f.pop('publisher')
        if eprint:
            for k in ('journal', 'booktitle'):
                f.pop(k, None)
            if str(f.get('publisher', '')).lower() == 'arxiv':
                f.pop('publisher')
            if str(f.get('number', '')).lower().startswith('arxiv:'):
                f.pop('number')
            f['eprint'], f['archivePrefix'] = eprint, 'arXiv'
        if csl.get('DOI'):
            f['doi'] = str(csl['DOI'])
        if csl.get('URL'):
            f['url'] = str(csl['URL'])
        out.append(f'@{kind}{{{key},\n' + ',\n'.join(f'  {k} = {{{v}}}' for k, v in f.items()) + '\n}')
    return '\n\n'.join(out) + ('\n' if out else '')


RIS_TYPE = {'article-journal': 'JOUR', 'paper-conference': 'CPAPER', 'article': 'JOUR', 'book': 'BOOK', 'chapter': 'CHAP', 'thesis': 'THES',
            'report': 'RPRT', 'webpage': 'ELEC', 'dataset': 'DATA', 'software': 'COMP', 'article-magazine': 'MGZN', 'article-newspaper': 'NEWS',
            'manuscript': 'UNPB', 'patent': 'PAT', 'speech': 'CONF'}


def ris(items) -> str:
    """References as RIS (the tags citation-js writes)"""
    out = []
    for i in items:
        csl, lines = i.get('csl') or {}, []
        add = lambda tag, v: v not in (None, '') and lines.append(f'{tag}  - {re.sub(r"\s+", " ", str(v)).strip()}')
        add('TY', RIS_TYPE.get(str(csl.get('type') or ''), 'GEN'))
        add('TI', csl.get('title'))
        for n in csl.get('author') or [] if isinstance(csl.get('author'), list) else []:
            add('AU', n.get('literal') or ', '.join(x for x in (n.get('family'), n.get('given')) if x) if isinstance(n, dict) else '')
        for n in csl.get('editor') or [] if isinstance(csl.get('editor'), list) else []:
            add('ED', n.get('literal') or ', '.join(x for x in (n.get('family'), n.get('given')) if x) if isinstance(n, dict) else '')
        add('PY', _year(csl))
        add('T2', csl.get('container-title'))
        add('VL', csl.get('volume')); add('IS', csl.get('issue'))
        page = str(csl.get('page') or '')
        if page:
            sp, _, ep = page.replace('–', '-').partition('-')
            add('SP', sp); add('EP', ep)
        add('PB', csl.get('publisher')); add('DO', csl.get('DOI')); add('UR', csl.get('URL')); add('SN', csl.get('ISSN') or csl.get('ISBN'))
        add('AB', csl.get('abstract'))
        for t in i.get('tags') or []:
            add('KW', t)
        lines.append('ER  - ')
        out.append('\n'.join(lines))
    return '\n\n'.join(out) + '\n'


@app.tool('export', 'Export references of the bibcat library as BibTeX, RIS or CSL-JSON: gives the text, for references by their ids or a whole collection. (내보내기, BibTeX)',
          params={'format': {'type': 'string', 'enum': ['bibtex', 'ris', 'csl-json'], 'description': 'bibtex, ris or csl-json'},
                  'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {LIST_MOST})"},
                  'collection': {'type': 'string', 'description': "Or a collection's name, path or id: all of it, those inside it too"},
                  'to_files': {'type': 'boolean', 'description': "Also put it in the person's files (bibcat's own folder there), as a file to open or download"},
                  'name': {'type': 'string', 'description': 'With to_files: the file name (references.bib if not said)'}},
          optional=('ids', 'collection', 'to_files', 'name'), kind='read', touches=TOUCHES, label={'en': 'Export references', 'ko': '참고문헌 내보내기'})
def export(call):
    text = _exported(call)
    if not call.args.get('to_files'):
        return text
    ext = {'bibtex': 'bib', 'ris': 'ris', 'csl-json': 'json'}[call.args['format']]
    kind = {'bibtex': 'application/x-bibtex', 'ris': 'application/x-research-info-systems', 'csl-json': 'application/json'}[call.args['format']]
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', str(call.args.get('name') or '').strip()).strip() or 'references'
    name = name if '.' in name else f'{name}.{ext}'
    if call.store is None:
        raise ToolError('not-allowed', 'This server keeps no files: the text is given instead.')
    try:
        n = call.store.put_file(call.who, name[:200], text.encode(), kind)
    except Exception as e:
        raise ToolError('failed', f'It could not be put in your files: {str(e)[:160]}') from None
    return Result(data={'file': n.get('name'), 'in_files': True, 'format': call.args['format']},
                  files=[File(n['id'], name=n.get('name') or name, type=kind, size=len(text.encode()))])


def _exported(call) -> str:
    lib, a = _library(call), call.args
    if bool(a.get('ids')) == bool(a.get('collection')):
        raise ToolError('bad-args', 'Give ids, or a collection (one of the two).')
    if a.get('ids'):
        items = [_item(lib, x) for x in dict.fromkeys(a['ids'])]
    else:
        within = _within(lib, _collection_named(lib, a['collection']))
        items = sorted((i for i in _live_items(lib) if within & set(i.get('collections') or [])), key=_rank)
    if len(items) > LIST_MOST:
        raise ToolError('too-big', f'{len(items)} references: at most {LIST_MOST} at once. Give ids from bibcat_list, a page at a time.')
    if a['format'] == 'csl-json':
        return json.dumps([{**(i.get('csl') or {}), 'id': bib_key(i)} for i in items], ensure_ascii=False, indent=1)
    if a['format'] == 'ris':
        return ris(items)
    return bibtex(items)


# Citing in a style: the page's citation-js (its styles: APA, IEEE, MLA, Harvard, Vancouver), so it's a page tool (corecat 1.13): an open
# bibcat page of the account's answers; none open, the tool says so
app.page_tool('cite', "Cite references of the bibcat library in a citation style, as Cite does: the bibliography as text, and the in-text "
              "citation too (in_text). Answered by bibcat open in the person's browser; for BibTeX, RIS or CSL-JSON use bibcat_export. (인용)",
              params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {LIST_MOST})"},
                      'style': {'type': 'string', 'enum': ['apa', 'ieee', 'mla', 'harvard1', 'vancouver'], 'description': 'The style: apa (if not said), ieee, mla, harvard1 (Harvard) or vancouver'},
                      'in_text': {'type': 'boolean', 'description': 'Give the in-text citation too, as (Kol, 2021) or [1]'}},
              optional=('style', 'in_text'), kind='read', touches=TOUCHES, limit=30, label={'en': 'Cite references', 'ko': '인용하기'})


# Related works: OpenAlex asked by the server, with the paper's DOI (or its title) alone, as the page asks it from the browser (related.ts);
# the page's check for two works' records in one (Semantic Scholar's) isn't made here.
OPENALEX = 'https://api.openalex.org'
OA_FIELDS = 'id,doi,display_name,publication_year,type,cited_by_count,primary_location,authorships'


def _get(url: str):
    """JSON asked for, or None: not there"""
    return fetched_json(url)


def _work(w: dict) -> dict:
    src = ((w.get('primary_location') or {}).get('source') or {})
    names = [str((a.get('author') or {}).get('display_name') or '') for a in w.get('authorships') or [] if isinstance(a, dict)]
    return {'openalex': str(w.get('id') or '').rsplit('/', 1)[-1], 'title': str(w.get('display_name') or ''),
            'authors': names[:5] + ([f'and {len(names) - 5} more'] if len(names) > 5 else []), 'year': w.get('publication_year'),
            'venue': str(src.get('display_name') or ''), 'doi': re.sub(r'^https?://doi\.org/', '', str(w.get('doi') or '')).lower(),
            'cited': w.get('cited_by_count') or 0}


@app.tool('related', 'List related works of a reference, from OpenAlex: the works it cites, or those that cite it, by how often cited or by year, 20 a page; gives each one\'s title, authors, year, venue, DOI and citations. These are outside works, NOT in the person\'s bibcat library, except those marked in_library: never present the others as the person\'s references; to cite one, add it first (bibcat_add). 관련 문헌 (서재 밖).',
          params={'id': {'type': 'string', 'description': "The reference's id"},
                  'which': {'type': 'string', 'enum': ['cites', 'cited_by'], 'description': 'cites: the works it cites; cited_by: the works that cite it'},
                  'order': {'type': 'string', 'enum': ['cited', 'year'], 'description': 'cited (most cited first, if not said) or year (newest first)'},
                  'page': {'type': 'integer', 'description': 'Which page, from 1'}},
          optional=('order', 'page'), kind='read', touches=TOUCHES, limit=40, label={'en': 'Find related works', 'ko': '관련 문헌 찾기'})
def related(call):
    from urllib.parse import quote
    lib = _library(call)
    i = _item(lib, call.args.get('id'))
    csl = i.get('csl') or {}
    page = max(1, int(call.args.get('page') or 1))
    try:
        w = None
        if csl.get('DOI'):
            w = _get(f'{OPENALEX}/works/doi:{quote(str(csl["DOI"]).lower(), safe="/")}?select={OA_FIELDS}')
        if not w and csl.get('title'):
            got = _get(f'{OPENALEX}/works?filter=title.search:{quote(str(csl["title"]).replace(",", " "), safe="")}&sort=cited_by_count:desc&per-page=8&select={OA_FIELDS}') or {}
            want, year = _plain(csl['title']), _year(csl)
            w = next((x for x in got.get('results') or [] if re.sub(r'\W', '', _plain(x.get('display_name'))) == re.sub(r'\W', '', want)
                      and (not year or not x.get('publication_year') or abs(x['publication_year'] - year) <= 1)), None)
        if not w:
            raise ToolError('not-found', 'OpenAlex does not know this paper (by its DOI or title). bibcat shows related works from its PDF\'s references in the app.')
        oid = str(w.get('id') or '').rsplit('/', 1)[-1]
        sort = 'cited_by_count:desc' if (call.args.get('order') or 'cited') == 'cited' else 'publication_date:desc'
        got = _get(f'{OPENALEX}/works?filter={"cited_by" if call.args["which"] == "cites" else "cites"}:{oid}&sort={sort}&per-page=20&page={page}&select={OA_FIELDS}') or {}
    except ToolError:
        raise
    except Exception as e:
        raise ToolError('failed', f'Could not ask OpenAlex: {str(e)[:120]}. Try again later.') from None
    have = {k: x['id'] for x in _live_items(lib) if (k := str((x.get('csl') or {}).get('DOI') or '').lower())}
    works = [_work(x) | ({'in_library': have[d]} if (d := _work(x)['doi']) and d in have else {}) for x in got.get('results') or [] if isinstance(x, dict)]
    total = int((got.get('meta') or {}).get('count') or 0)
    inside = sum(1 for x in works if 'in_library' in x)
    out = {'of': _work(w)['title'],
           'note': f'Outside works from OpenAlex: {len(works) - inside} of these {len(works)} are not in the bibcat library (only those with in_library are). '
                   'Say so when showing them, and add one (bibcat_add) before citing it as a library reference.',
           'works': works, 'total': total, 'page': page}
    if page * 20 < total:
        out['more'] = f'{total - page * 20} more: ask for page {page + 1}'
    return out


def _norm(s) -> str:
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    return re.sub(r'[^\w]+|_', ' ', ''.join(c for c in s if not unicodedata.combining(c))).strip()


def _pairs(s: str) -> dict:
    x, out = s.replace(' ', ''), {}
    for k in range(len(x) - 1):
        out[x[k:k + 2]] = out.get(x[k:k + 2], 0) + 1
    return out


def alike(a: str, b: str) -> float:
    """How alike two titles are, 0 to 1, as the page's (tools.tsx): the pairs of letters they share"""
    x, y = _pairs(_norm(a)), _pairs(_norm(b))
    both = sum(min(n, y.get(p, 0)) for p, n in x.items())
    total = sum(x.values()) + sum(y.values())
    return 2 * both / total if total else 0


def _first_author(i) -> str:
    csl = i.get('csl') or {}
    for role in ('author', 'editor'):
        p = csl.get(role)
        if isinstance(p, list) and p and isinstance(p[0], dict):
            return _norm(p[0].get('family') or p[0].get('literal') or '')
    return ''


def duplicate_groups(items) -> list[list[dict]]:
    """As the page's duplicates (tools.tsx): the same DOI; the same title, first author and year; or titles nearly alike (0.8) with the same
    first author and year"""
    up = {}
    def root(x):
        while up.get(x, x) != x:
            up[x] = up.get(up[x], up[x])
            x = up[x]
        return x
    def join(a, b):
        x, y = root(a), root(b)
        if x != y:
            up[x] = y
    first = {}
    for i in items:
        csl = i.get('csl') or {}
        for k in [f'doi {str(csl["DOI"]).lower()}' if csl.get('DOI') else None, f't {_norm(csl["title"])} {_first_author(i)} {_year(csl) or ""}' if csl.get('title') else None]:
            if k:
                if k in first:
                    join(i['id'], first[k])
                else:
                    first[k] = i['id']
    by = {}
    for i in items:
        if (i.get('csl') or {}).get('title') and _first_author(i):
            by.setdefault(f'{_first_author(i)} {_year(i["csl"]) or ""}', []).append(i)
    for same in by.values():
        for a in range(len(same)):
            for b in range(a + 1, len(same)):
                if root(same[a]['id']) != root(same[b]['id']) and alike(same[a]['csl']['title'], same[b]['csl']['title']) >= 0.8:
                    join(same[a]['id'], same[b]['id'])
    groups = {}
    for i in items:
        groups.setdefault(root(i['id']), []).append(i)
    return [sorted(g, key=_rank) for g in groups.values() if len(g) > 1]


@app.tool('duplicates', 'Find references that are in the bibcat library more than once: groups of the same DOI, or the same title, first author and year, or titles nearly alike; gives each group and why; bibcat_merge makes a group one.',
          params={}, kind='read', touches=TOUCHES, label={'en': 'Find duplicates', 'ko': '중복 찾기'})
def duplicates(call):
    lib = _library(call)
    groups, ids = duplicate_groups(_live_items(lib)), short_ids(lib['items'])
    def why(g):
        doi = str((g[0].get('csl') or {}).get('DOI') or '').lower()
        if doi and all(str((x.get('csl') or {}).get('DOI') or '').lower() == doi for x in g):
            return 'same DOI'
        return 'same title, first author and year' if len({_norm((x.get('csl') or {}).get('title')) for x in g}) == 1 else 'titles nearly alike, same first author and year'
    out = {'groups': [{'why': why(g), 'references': [_short(x, ids) for x in g], 'merge_line': f'{ids[g[0]["id"]]}: ' + ', '.join(ids[x["id"]] for x in g[1:])} for g in groups[:50]],
           'total': len(groups)}
    if groups:
        out['then'] = 'To merge them: call bibcat_merge with groups, one merge_line each (the one kept first; keep the one with the most: its DOI, venue, PDF).'
    if len(groups) > 50:
        out['more'] = f'{len(groups) - 50} more groups: merge some (bibcat_merge), then ask again'
    return out


from . import edits, organize, sending, checking, findpdf  # noqa: E402,F401
