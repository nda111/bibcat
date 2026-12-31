"""The reference check on the server: the pages' apps/web/src/verify/ (check.ts, compare.ts, lookup.ts, reference.ts, venues.ts, series.ts,
mending.ts, names.ts, correct.ts, and the few helpers they take from ../lookup, ../online, ../pdfrefs/references and ../library) ported
one function to one function, so that askcat's tools check a library's references as a bibcat page does and store what they find as it
does (item['checked']). Each function names the TS one it follows: change both together.

- check_item(item) -> Checked (check.ts's `check(referenceOf(item))`), RULES as the page's
- corrected(item, checked) -> {'csl', 'checked'} (correct.ts's `corrected`: "Use what was found"); corrected_csl(item, checked) its CSL
- off_in(item, checked) -> what in it isn't as found (correct.ts's `offIn`)
- stored(checked, item) -> what the page keeps in item['checked'] for a result (store.ts)

Every request goes through corecat's safe fetch (app.core.fetch: public addresses only, a size cap, a time limit, corecat's User-Agent);
only what's in the address leaves (a DOI, or a title and a name). OpenReview is asked through plugin.py's own (_or_works), as the page
asks it through this server. Each registry is asked one question after another, no faster than lookup.ts's SOURCES allow (a lock each).

Regular expressions: JavaScript's are written here as Python's (`J`): `\\b`, `\\d` and `\\w` are ASCII as in JS, `$` is the end alone, and
`\\p{L}` / `\\p{N}` stand for letters and digits (Python's `re` has no \\p: `[^\\W\\d_]`, `\\d`; `[\\W_]` for "neither"). Lengths are
counted by code points here, by UTF-16 units there: the same but for characters beyond the BMP."""
import json
import logging
import math
import re
import threading
import time
import unicodedata
from functools import cmp_to_key
from urllib.parse import quote, unquote

log = logging.getLogger('bibcat.verify')

# ---------- JavaScript's regular expressions, as Python's ----------
_B = r'(?:(?<![A-Za-z0-9_])(?=[A-Za-z0-9_])|(?<=[A-Za-z0-9_])(?![A-Za-z0-9_]))'
_P = {'L': r'[^\W\d_]', 'N': r'\d'}
L, LN, NOT_LN = r'[^\W\d_]', r'[^\W_]', r'[\W_]'  # (a letter; a letter or a digit; neither)


def J(p: str, flags: int = 0) -> re.Pattern:
    """A JS pattern (no `m`, `s`, `y` flag) as Python's: \\b, \\d, \\w ASCII; $ the end alone; \\p{L}, \\p{N} outside [...]"""
    out, i, cls = [], 0, False
    while i < len(p):
        c = p[i]
        if c == '\\':
            n = p[i + 1]
            if n == 'p':
                end = p.index('}', i)
                assert not cls, p
                out.append(_P[p[i + 3:end]])
                i = end + 1
                continue
            if n == 'b' and not cls:
                out.append(_B)
            elif n == 'd':
                out.append('0-9' if cls else '[0-9]')
            elif n == 'w':
                out.append('A-Za-z0-9_' if cls else '[A-Za-z0-9_]')
            else:
                out.append(p[i:i + 2])
            i += 2
            continue
        if cls:
            if c == ']':
                cls = False
        elif c == '[':
            cls = True
            if p[i + 1:i + 2] == '^':
                out.append('[^')
                i += 2
                continue
        elif c == '$':
            out.append(r'\Z')
            i += 1
            continue
        out.append(c)
        i += 1
    return re.compile(''.join(out), flags)


I = re.I


def _marks(s: str) -> str:
    """Without combining marks (JS: .replace(/\\p{M}/gu, ''))"""
    return ''.join(c for c in s if not unicodedata.category(c).startswith('M'))


def _num(v) -> float:
    """JS's Number(v) for what's here: a string, a number, nothing; NaN where it isn't one"""
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return 0.0
    if re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?', s):
        return float(s)
    return math.nan


def _int(x: float):
    """A number as JSON would have it (2023, not 2023.0)"""
    return int(x) if isinstance(x, float) and x.is_integer() else x


def _str(v) -> str:
    """JS's String(v)"""
    if v is None:
        return 'null'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, list):
        return ','.join('' if x is None else _str(x) for x in v)
    if isinstance(v, dict):
        return '[object Object]'
    return str(v)


def _nn(*vs):
    """JS's a ?? b ?? ...: the first that isn't None"""
    for v in vs:
        if v is not None:
            return v
    return None


def _enc(s: str) -> str:
    """JS's encodeURIComponent"""
    return quote(s, safe="-_.!~*'()")


def _decode_uri_component(s: str) -> str:
    """JS's decodeURIComponent: a malformed escape raises (URIError)"""
    if re.search(r'%(?![0-9A-Fa-f]{2})', s):
        raise ValueError('URI malformed')
    return unquote(s, errors='strict')


def _json(v) -> str:
    """JS's JSON.stringify of what JSON gave"""
    def plain(x):
        if isinstance(x, float) and x.is_integer():
            return int(x)
        if isinstance(x, list):
            return [plain(y) for y in x]
        if isinstance(x, dict):
            return {k: plain(y) for k, y in x.items()}
        return x
    return json.dumps(plain(v), ensure_ascii=False, separators=(',', ':'))


# ---------- library.ts ----------
def _whole_family(n: dict) -> str:  # wholeFamily
    return ' '.join(str(x) for x in (n.get('dropping-particle'), n.get('non-dropping-particle'), n.get('family')) if x)


def name_of(n: dict) -> str:  # nameOf
    return n['literal'] if n.get('literal') is not None else ' '.join(str(x) for x in (n.get('given'), _whole_family(n)) if x)


def family_of_name(n: dict) -> str:  # library.ts familyOf
    if n.get('literal') is not None:
        return n['literal']
    return _whole_family(n) or _nn(n.get('given'), '')


def year_of_csl(csl: dict) -> str:  # yearOf
    issued = csl.get('issued') if isinstance(csl.get('issued'), dict) else None
    parts = (issued or {}).get('date-parts')
    y = parts[0][0] if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0] else None
    if y is None:
        lit = (issued or {}).get('literal')
        m = J(r'\d{4}').search(lit) if isinstance(lit, str) else None
        y = m[0] if m else None
    return _str(y) if y else ''


UNCHECKED = {'abstract', 'note', 'accessed', 'keyword', 'id', 'citation-key', 'language', 'source'}


def check_key(csl: dict) -> str:  # checkKey
    return _json([[k, csl.get(k)] for k in sorted(k for k in csl if k not in UNCHECKED)])


LISTS = {'author', 'editor', 'translator', 'container-author', 'collection-editor', 'composer', 'director', 'editorial-director', 'illustrator', 'interviewer',
         'original-author', 'recipient', 'reviewed-author', 'chair', 'compiler', 'contributor', 'curator', 'executive-producer', 'guest', 'host', 'narrator',
         'organizer', 'performer', 'producer', 'script-writer', 'series-creator', 'categories'}
KINDS_OF = {
    'journal-article': 'article-journal', 'proceedings-article': 'paper-conference', 'posted-content': 'article', 'book-chapter': 'chapter', 'book-section': 'chapter',
    'book-part': 'chapter', 'book-track': 'chapter', 'monograph': 'book', 'edited-book': 'book', 'reference-book': 'book', 'book-set': 'book', 'book-series': 'book',
    'proceedings': 'book', 'proceedings-series': 'book', 'dissertation': 'thesis', 'reference-entry': 'entry', 'report-component': 'report', 'report-series': 'report',
    'journal': 'periodical', 'journal-issue': 'periodical', 'journal-volume': 'periodical', 'peer-review': 'review', 'component': 'document', 'database': 'dataset',
    'other': 'document', 'grant': 'document',
}


def flat(csl: dict) -> dict:  # flat
    out = {**csl, 'type': KINDS_OF[csl.get('type')]} if csl.get('type') in KINDS_OF else None
    for k, v in csl.items():
        if k in LISTS and k != 'categories' and isinstance(v, str) and v.strip():
            out = out if out is not None else {**csl}
            out[k] = [{'literal': v.strip()}]
            continue
        if not isinstance(v, list) or k in LISTS or not all(isinstance(x, (str, int, float)) and not isinstance(x, bool) for x in v):
            continue
        out = out if out is not None else {**csl}
        out[k] = (' and ' if k in ('publisher', 'institution') else '; ').join(_str(x) for x in v)
    return out if out is not None else csl


def clean(csl: dict) -> dict:  # clean
    t = csl.get('type')
    out = {'type': KINDS_OF.get(t) or (t or 'article-journal')}
    for k, v in flat(csl).items():
        if k in ('id', '_graph', 'citation-key') or v is None or v == '' or (isinstance(v, list) and not v):
            continue
        out[k] = v
    return out


# ---------- verify/names.ts ----------
_OF = J(r'^(?:van|von|der|den|de|del|della|di|da|das|dos|du|la|le|ten|ter|zu|zur|bin|ibn|al|el)$')
_CAPITAL = J(r'^(?:Van|Von|Der|Den|De|Del|Della|Di|Da|Dos|Du|La|Le|Ter|El)$')
_VIETNAMESE = J(r'^(?:Nguy[eê]n|Tr[aâ]n|L[eê]|Ph[aạ]m|Ho[aà]ng|Hu[yỳ]nh|Phan|V[uũoõ]|[DĐ][aặ]ng|B[uù]i|[DĐ][oỗ]|H[oồ]|Ng[oô]|D[uư][oơ]ng|L[yý]|Tr[uư][oơ]ng|[DĐ]inh|L[aâ]m)$')


def _bare_word(word: str) -> str:  # names.ts bare
    return re.sub('[đĐ]', lambda m: 'd' if m[0] == 'đ' else 'D', _marks(unicodedata.normalize('NFD', word)))


def name_parts(name: str) -> dict:  # nameParts
    parts = re.split(r'\s+', name.strip())
    suffix = parts.pop() if len(parts) > 2 and J(r'^(?:jr|sr|ii|iii|iv)\.?$', I).search(parts[-1]) else ''
    vietnamese = any(_VIETNAMESE.search(_bare_word(w)) for w in (parts[0], parts[-1]))
    of = next((i for i, p in enumerate(parts) if 0 < i < len(parts) - 1 and (_OF.search(p) or (not vietnamese and _CAPITAL.search(p)))), -1)
    at = len(parts) - 1 if of < 0 else of
    return {'given': ' '.join(parts[:at]), 'family': ' '.join(parts[at:]), 'suffix': suffix}


def family_of(name: str) -> str:  # names.ts familyOf
    return name_parts(name)['family']


# ---------- verify/series.ts ----------
_SERIES = [J(p) for p in (
    r'^lecture notes (?:in|on|of)\b', r'^(?:lncs|lnai|lnbi|lnbip|lnee|lnicst|ccis|lipics)\b', r'^communications in computer and information science$',
    r'^ifip advances in information and communication technology$', r'^ifip (?:the )?international federation for information processing$',
    r'^advances in intelligent systems and computing$', r'^advances in intelligent and soft computing$',
    r'^advances in (?:computer vision and pattern recognition|experimental medicine and biology|soft computing|information security)$',
    r'^smart innovation systems and technologies$', r'^learning and analytics in intelligent systems$',
    r'^studies in (?:computational intelligence|big data|systems decision and control|fuzziness and soft computing|health technology and informatics|classification data analysis and knowledge organization)$',
    r'^frontiers in artificial intelligence and applications$', r'^intelligent systems reference library$',
    r'^leibniz international proceedings in informatics\b', r'^proceedings in adaptation learning and optimization$', r'^springer (?:proceedings|series|texts|tracts|optimization)\b',
    r'^springerbriefs (?:in|on)\b', r'^(?:the )?(?:springer|kluwer) international series in\b', r'^nato (?:asi|science) series\b',
    r'^(?:acm )?international conference proceeding series$', r'^acs symposium series$', r'^methods in (?:molecular biology|cell biology|enzymology)$',
    r'^(?:mechanisms and machine science|transactions on computational science and computational intelligence|human computer interaction series|undergraduate topics in computer science|texts in computer science)$',
)]


def _plain_name(name: str) -> str:  # series.ts / venues.ts plain
    s = _marks(unicodedata.normalize('NFKD', name)).lower()
    s = re.sub('&amp;|&', ' and ', s)
    return re.sub(NOT_LN + '+', ' ', s).strip()


def is_series(name: str) -> bool:  # isSeries
    return any(one.search(_plain_name(name)) for one in _SERIES)


def book_of(names, type_='') -> str:  # bookOf
    alls = [n for n in (names or []) if n]
    books = [n for n in alls if not is_series(n)]
    of = books or alls
    if not of:
        return ''
    return (of[-1] if J(r'^book-').search(type_ or '') else of[0]) or ''


# ---------- verify/venues.ts ----------
_CONFERENCES = [(J(p), n) for p, n in (
    (r'computer vision and pattern recognition|\bcvprw?\b', 'CVPR'), (r'international conference on computer vision(?! theory)|\biccvw?\b', 'ICCV'),
    (r'european conference on computer vision|\beccvw?\b', 'ECCV'), (r'winter conference on applications of computer vision|\bwacvw?\b', 'WACV'),
    (r'british machine vision conference|\bbmvc\b', 'BMVC'), (r'asian conference on computer vision|\baccv\b', 'ACCV'),
    (r'(?:advances in|conference on) neural information processing systems|\bneurips\b|\bnips\b', 'NeurIPS'), (r'international conference on learning representations|\biclr\b', 'ICLR'),
    (r'international conference on machine learning(?! and)|\bicml\b', 'ICML'), (r'artificial intelligence and statistics|\baistats\b', 'AISTATS'),
    (r'aaai conference on artificial intelligence|\baaai\b(?! acm)', 'AAAI'), (r'international joint conferences? on artificial intelligence|\bijcai\b', 'IJCAI'),
    (r'north american chapter of the association|\bnaacl\b', 'NAACL'), (r'european chapter of the association|\beacl\b', 'EACL'), (r'empirical methods in natural language|\bemnlp\b', 'EMNLP'),
    (r'annual meeting of the association for computational linguistics|\bacl\b', 'ACL'), (r'international conference on computational linguistics|\bcoling\b', 'COLING'),
    (r'\binterspeech\b', 'Interspeech'), (r'conference on acoustics speech|\bicassp\b', 'ICASSP'), (r'international conference on robotics and automation|\bicra\b', 'ICRA'),
    (r'conference on intelligent robots and systems|\biros\b', 'IROS'), (r'sigkdd|\bkdd\b', 'KDD'), (r'medical image computing and computer assisted|\bmiccai\b', 'MICCAI'),
)]
_JOURNALS = [(J(p), n) for p, n in (
    (r'transactions on pattern analysis and machine intelligence|\bt?pami\b', 'TPAMI'), (r'international journal of computer vision|\bijcv\b', 'IJCV'),
    (r'journal of machine learning research|\bjmlr\b', 'JMLR'), (r'transactions on machine learning research|\btmlr\b', 'TMLR'),
    (r'transactions of the association for computational linguistics|\btacl\b', 'TACL'), (r'transactions on image processing|\btip\b', 'TIP'),
)]
_WORKSHOP = J(r'\bworkshops?\b|\b(?:cvpr|iccv|eccv|wacv)w\b')


def known_venue(name: str) -> dict | None:  # knownVenue
    text = _plain_name(name)
    journal = next((n for is_, n in _JOURNALS if is_.search(text)), None)
    conference = None if journal else next((n for is_, n in _CONFERENCES if is_.search(text)), None)
    if not (journal or conference):
        return None
    return {'name': journal or conference, 'journal': bool(journal), 'workshop': bool(_WORKSHOP.search(text))}


_FINDINGS, _EARLY = J(r'\bfindings\b', I), J(r'arxiv|\bcorr\b', I)


def other_venue(cited: str, found: str) -> bool:  # otherVenue
    a, b = known_venue(cited), known_venue(found)
    return (bool(a) and bool(b) and a['journal'] == b['journal'] and not _FINDINGS.search(f'{cited} {found}') and not _EARLY.search(f'{cited} {found}')
            and (a['name'] != b['name'] or a['workshop'] != b['workshop']))


_TOLD = J(r'submitted|submission|withdrawn|reject|under review', I)
_ACCEPTED = J(r'^accepted\s+(?:by|at|to|in|for)\s+', I)
_SHOWN = J(r'(?:[\s,–-]+\(?(?:conference\s+)?(?:oral|spotlight[\s-]?poster|spotlight|poster|talk|accept(?:ed)?|(?:notable[\s-]+)?top[\s-]*\d+\s*%)(?:\s+(?:presentation|paper))?\)?)+$', I)


def venue_alone(venue: str) -> str:  # venueAlone
    told = venue.strip()
    if _TOLD.search(told):
        return told
    alone = _SHOWN.sub('', _ACCEPTED.sub('', told, count=1), count=1).strip()
    return 'Transactions on Machine Learning Research' if J(r'^tmlr$', I).search(alone) else (alone or told)


# ---------- verify/mending.ts ----------
def _plain_m(text: str) -> str:  # mending.ts plain
    return _marks(unicodedata.normalize('NFKD', re.sub('&amp;', '&', re.sub('<[^>]+>', '', text)))).lower()


def _parts(title: str) -> str:  # mending.ts parts
    s = re.sub('[{}$\\\\\'’‘`´"“”]', '', _plain_m(title))
    s = re.sub('[‐‑‒−]', '-', s)
    s = re.sub(f'({LN})[–—](?={LN})', r'\1-', s)
    s = re.sub(r'(?:(?!-)[\W_])+', ' ', s)
    s = J(r'(?:^|\s)-+|-+(?=\s|$)').sub(' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def parted_as(cited: str, found: str) -> str | None:  # partedAs
    a, b = _parts(cited), _parts(found)
    if not a or a == b or re.sub('[ -]', '', a) != re.sub('[ -]', '', b):
        return None

    def gaps(s):
        out, n = set(), 0
        for c in s:
            if c in ' -':
                out.add(n)
            else:
                n += 1
        return out
    mine, theirs = gaps(a), gaps(b)
    if any(k not in theirs for k in mine):
        return None
    is_letter = lambda c: bool(re.fullmatch(LN, c))
    own = [c for c in cited if is_letter(c)]
    text = re.sub('&amp;', '&', re.sub('<[^>]+>', '', found))
    if len(own) != len([c for c in text if is_letter(c)]):
        return text
    k, out = 0, []
    for c in text:
        if is_letter(c):
            out.append(own[k])
            k += 1
        else:
            out.append(c)
    return ''.join(out)


_PARTICLE = J(r'^(?:van|von|vom|zu|zur|zum|af|de|del|della|dei|der|den|di|da|das|do|dos|du|la|las|le|los|el|al|bin|ibn|ter|ten|te)$')


def is_cut_short(cited: str, found: str) -> bool:  # isCutShort
    a = [w for w in re.split(r'\s+', _plain_m(cited)) if w]
    b = [w for w in re.split(r'\s+', _plain_m(found)) if w]
    more = len(b) - len(a)
    return len(a) > 0 and more > 0 and all(w == b[more + k] for k, w in enumerate(a)) and all(_PARTICLE.search(w) for w in b[:more])


# ---------- verify/compare.ts ----------
_PLAIN = {'ø': 'o', 'ł': 'l', 'ß': 'ss', 'æ': 'ae', 'œ': 'oe', 'ı': 'i', 'đ': 'd', 'ð': 'd', 'þ': 'th'}


def _bare(text: str) -> str:  # compare.ts bare
    s = re.sub('&[a-z]+;', ' ', re.sub('&amp;', '&', re.sub('<[^>]+>', '', text)))
    s = _marks(unicodedata.normalize('NFKD', s)).lower()
    return re.sub('[øłßæœıđðþ]', lambda m: _PLAIN[m[0]], s)


def letters(text: str) -> str:  # letters
    return re.sub(NOT_LN, '', _bare(text))


def _words(text: str) -> list[str]:  # words
    return [w for w in re.split(NOT_LN + '+', _bare(text)) if w]


_RETRACTED = J(r'^\s*(?:\[?retracted(?:\s+article)?\]?|withdrawn|retraction)\s*[:.]\s*', I)


def alike(a: str, b: str) -> float:  # alike
    if a == b:
        return 1
    long = max(len(a), len(b))
    if not a or not b or abs(len(a) - len(b)) > long * 0.5:
        return 0
    row = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        nxt = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            nxt[j] = min(row[j] + 1, nxt[j - 1] + 1, row[j - 1] + (0 if a[i - 1] == b[j - 1] else 1))
        row = nxt
    return 1 - row[len(b)] / long


_HYPHEN_BREAK = re.compile(f'({L})- (?={L})')
_ET_AL_CUT = J(r',?\s*\b(?:et\.?\s*al|and others)\b.*$|\s*외\s*(?:\d+\s*[명인])?\s*\.?$', I)
_NAME_SPLIT = J(r'\s*[;·]\s*|\s*,\s*(?:and\s+|&\s*)?|\s+and\s+|\s*&\s*')
_NOT_NAME = J(r'^(?:jr|sr|ii+|eds?|and|van|von|de|der|den|la|le|di|da)$')


def _names_in(authors: str) -> list[list[str]]:  # namesIn
    s = _ET_AL_CUT.sub('', _HYPHEN_BREAK.sub(r'\1', authors), count=1)
    out = [[w for w in _words(n) if len(w) > 1 and not _NOT_NAME.search(w)] for n in _NAME_SPLIT.split(s)]
    return [n for n in out if n]


_SHORT = J(r'\bet\.?\s*al|and others|외\s*\d*\s*[명인]?\s*\.?$', I)


def _is_short(authors: str) -> bool:  # isShort
    return bool(_SHORT.search(authors))


def script(text: str) -> str:  # script
    if re.search('[가-힣ᄀ-ᇿ]', text):
        return 'ko'
    if re.search('[぀-ヿ]', text):
        return 'ja'
    if re.search('[一-鿿]', text):
        return 'zh'
    return 'la'


def _strays(a: str, b: str) -> bool:  # strays
    there = _words(b)
    run = ''.join(there)
    return any(len(w) > 3 and w not in run and not any(alike(o, w) > 0.6 for o in there) for w in _words(a))


def fits(ref: dict, found: dict) -> dict:  # fits
    own = _RETRACTED.sub('', found['title'], count=1)
    sub = found.get('subtitle')
    cited, plain, full, raw = letters(ref['title']), letters(own), letters(f'{own} {sub if sub is not None else ""}'), letters(ref['text'])
    by = max(alike(cited, plain), alike(cited, full)) if cited else 0
    # ---- who
    known = _words(ref['authors'] or ref['text'][:160])
    run = ''.join(known)

    def has(family):
        alls = _words(family)
        whole = ''.join(alls)
        return len(alls) > 0 and (all(w in known for w in alls) or (len(whole) > 3 and whole in run))
    comparable = len(found['authors']) > 0 and len(known) > 0 and script(found['authors'][0]['family']) == script(ref['authors'] or ref['text'][:40])

    def there(a):
        return has(a['family']) or any(len(w) > 3 and w in known for w in _words(a['name']))
    first = there(found['authors'][0]) if comparable else None
    authors = first
    if first and ref['authors'] and not _is_short(ref['authors']):
        names = _names_in(ref['authors'])
        alls = set()
        for a in found['authors']:
            alls.add(letters(a['family']))
            alls.update(_words(f"{a['family']} {a['name']}"))
        lost = len([a for a in found['authors'] if not there(a)])
        strange = len([n for n in names if ''.join(n) not in alls and not any(
            w in alls or (len(w) > 3 and any(len(o) > 3 and (alike(o, w) > 0.8 or w in o or o in w) for o in alls)) for w in n)])
        few = max(1, len(found['authors']) // 5)
        authors = not (strange >= few and strange > 0) and not (lost > few)
    # ---- when
    years = [y for y in [found.get('year'), *(found.get('years') or [])] if y]
    said = _num(ref['year'])
    early = found['kind'] in ('arxiv', 'preprint')
    was_early = ref['kind'] in ('arxiv', 'preprint')
    edition = (ref['kind'] == 'book' or found['kind'] == 'book') and len(years) > 0 and said > max(years)
    if not said or math.isnan(said) or not years or edition:
        year = None
    else:
        year = any(abs(y - said) <= 1 or (early and said > y and said - y <= 4) or (was_early and said < y and y - said <= 4) for y in years)
    # ---- what
    within = len(plain) >= 15 and plain in raw and len(plain) >= 0.8 * len(cited)
    shortened = (len(cited) >= 12 and full.startswith(cited) and first is True and year is not False
                 and bool(J(r'[:.?–—-]').search(f"{own} {':' if sub else ''}")))
    near = (by >= 0.72 or (len(cited) >= 18 and plain.startswith(cited) and authors is True)) and first is True and year is not False
    title = 'same' if (by >= 0.93 and not _strays(ref['title'], f'{own} {sub if sub is not None else ""}')) or within or shortened else 'near' if near else 'other'
    return {'title': title, 'by': 1 if within else by, 'first': first, 'authors': authors, 'year': year}


def is_good(f: dict) -> bool:  # isGood
    return f['title'] == 'same' and f['authors'] is not False and f['year'] is not False


def is_it(f: dict, ref: dict) -> bool:  # isIt
    return f['title'] != 'other' and (f['first'] is not False or (len(letters(ref['title'])) > 16 and f['by'] > 0.95 and f['year'] is not False))


def score(f: dict) -> float:  # score
    return ((4 if f['title'] == 'same' else 2 if f['title'] == 'near' else 0) + f['by'] + (2 if f['first'] else -2 if f['first'] is False else 0)
            + (1 if f['authors'] else 0) + (1.5 if f['year'] else -1 if f['year'] is False else 0))


def out_in(venue: str, year) -> str:  # outIn
    return ' '.join(str(x) for x in [venue, _str(year) if year and _str(year) not in venue else ''] if x)


def authors_of(found: dict) -> str:  # authorsOf
    return ', '.join(a['name'] or a['family'] for a in found['authors'])


def differences(ref: dict, found: dict, f: dict) -> list[dict]:  # differences
    out = []
    if f['title'] == 'near':
        out.append({'field': 'title', 'cited': ref['title'], 'found': found['title']})
    elif parted_as(ref['title'], found['title']):
        out.append({'field': 'title', 'cited': ref['title'], 'found': found['title']})
    if f['first'] is False or f['authors'] is False:
        out.append({'field': 'authors', 'cited': ref['authors'], 'found': authors_of(found)})
    if f['year'] is False:
        out.append({'field': 'year', 'cited': ref['year'], 'found': _str(found['year']) if found.get('year') is not None else ''})
    if not any(d['field'] == 'authors' for d in out) and _cut_short(ref, found):
        out.append({'field': 'authors', 'cited': ref['authors'], 'found': authors_of(found)})
    if _is_venue_off(ref, found):
        out.append({'field': 'venue', 'cited': ref['venue'], 'found': found['venue']})
    return out


def _cut_short(ref: dict, found: dict) -> bool:  # cutShort
    fams = ref.get('families')
    return found['source'] in ('crossref', 'datacite') and bool(fams) and any(
        is_cut_short(f, found['authors'][k]['family'] if k < len(found['authors']) else '') for k, f in enumerate(fams))


_STATUS = J(r'\((?:Withdrawn|Desk Rejected|Rejected|Submitted)\)', I)


def _came_out(f: dict) -> bool:  # cameOut
    return f['kind'] in ('conference', 'journal')


def _is_venue_off(ref: dict, found: dict) -> bool:  # isVenueOff
    venue = ref['venue']
    if not venue:
        return not ref['arxiv'] and _came_out(found) and not found.get('status') and bool(found['venue'])
    if _EARLY.search(venue):
        return False
    if found.get('status'):
        return found['status'] != 'submitted' and not _STATUS.search(venue)
    if not _came_out(found) and found['kind'] != 'book':
        return False
    return venue_alone(venue) != venue or (is_series(venue) and bool(found['venue']) and not is_series(found['venue'])) or other_venue(venue, found['venue'])


def elsewhere(venue: str, f: dict) -> bool:  # elsewhere: OpenReview's submission of one cited as out in another venue (only its title and authors are gone by)
    if f['source'] != 'openreview' or not venue or _EARLY.search(venue):
        return False
    there = _STATUS.sub('', f['venue']).strip()
    a, b = known_venue(venue), known_venue(there)
    if a and b:
        return a['name'] != b['name']
    x, y = letters(venue), letters(there)
    return not x or not y or not (y in x or x in y)


def is_other_edition(a: str, b: str) -> bool:  # isOtherEdition
    x, y = known_venue(a), known_venue(b)
    return bool(x) and bool(y) and x['journal'] != y['journal']


def same_venue(a: str, b: str, short) -> bool:  # sameVenue
    x, y = letters(a), letters(b)
    if x == y:
        return True
    if (not x or not y or bool(_STATUS.search(a)) != bool(_STATUS.search(b)) or bool(J('workshop', I).search(a)) != bool(J('workshop', I).search(b))
            or is_series(a) != is_series(b) or venue_alone(a) != a):
        return False
    p, q, k, l_ = letters(short(a, '')), letters(short(b, '')), known_venue(a), known_venue(b)
    if k and l_:
        return k['name'] == l_['name'] and k['workshop'] == l_['workshop']
    return y in x or x in y or (len(p) > 1 and p == q)


_GONE = J(r'retract|withdraw|removal|concern', I)


def taken_back(found: dict) -> dict | None:  # takenBack
    u = next((u for u in found['updates'] if _GONE.search(u['type'])), None)
    if u is not None:
        return u
    return {'type': 'retraction', 'doi': ''} if _RETRACTED.search(found['title']) else None


# ---------- ../pdfrefs/references.ts (venueOf, for sameVenue) ----------
_VENUES = [(J(p, I), n) for p, n in (
    (r'arxiv|\bcorr\b', 'arXiv'), (r'computer vision and pattern recognition|\bcvpr', 'CVPR'), (r'international conference on computer vision|\biccv\b', 'ICCV'),
    (r'european conference on computer vision|\beccv\b', 'ECCV'), (r'neural information processing|\bn(eur)?ips\b', 'NeurIPS'), (r'learning representations|\biclr\b', 'ICLR'),
    (r'north american chapter|\bnaacl\b', 'NAACL'), (r'european chapter of the association|\beacl\b', 'EACL'), (r'empirical methods in natural|\bemnlp\b', 'EMNLP'),
    (r'transactions of the association for computational|\btacl\b', 'TACL'), (r'association for computational linguistics|\bacl\b', 'ACL'),
    (r'conference on computational linguistics|\bcoling\b', 'COLING'), (r'conference on machine learning|\bicml\b', 'ICML'), (r'artificial intelligence and statistics|\baistats\b', 'AISTATS'),
    (r'\baaai\b', 'AAAI'), (r'\bijcai\b', 'IJCAI'), (r'\bwacv\b|winter conference on applications', 'WACV'), (r'british machine vision|\bbmvc\b', 'BMVC'), (r'\binterspeech\b', 'Interspeech'),
    (r'acoustics, speech|\bicassp\b', 'ICASSP'), (r'robotics and automation|\bicra\b', 'ICRA'), (r'intelligent robots and systems|\biros\b', 'IROS'),
    (r'pattern analysis and machine|\bt?pami\b', 'TPAMI'), (r'journal of computer vision|\bijcv\b', 'IJCV'), (r'journal of machine learning research|\bjmlr\b', 'JMLR'),
    (r'knowledge discovery|\bkdd\b', 'KDD'), (r'\bsiggraph\b', 'SIGGRAPH'), (r'medical image computing|\bmiccai\b', 'MICCAI'),
)]
_VENUE_HEAD = J(r'^\s*[.,]*\s*(?:in\s*:?\s+)?(?:(?:the\s+)?proc(?:eedings|\.)?\s+(?:of\s+)?(?:the\s+)?)?', I)
_WORKSHOP_I = J(r'\bworkshops?\b|\b(?:cvpr|iccv|eccv|wacv)w\b', I)


def venue_of(rest: str, year: str) -> str:  # venueOf
    known = next((n for p, n in _VENUES if p.search(rest)), None)
    if known:
        venue = f'{known} Workshop' if known != 'arXiv' and _WORKSHOP_I.search(rest) else known
    else:
        venue = J(r'^\d+$').sub('', J(r'[,.(]|\s\d').split(_VENUE_HEAD.sub('', rest, count=1))[0].strip(), count=1)
    return '' if venue == year else venue


# ---------- ../lookup.ts (identify, stampOf, idOf, idKey, tidy, lookUp) ----------
_ID_ARXIV = J(r'(?:arxiv\.org\/(?:abs|pdf)\/|arxiv:\s*)?(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?$', I)
_ID_ARXIV_OLD = J(r'^(?:arxiv:\s*)?([a-z-]+(?:\.[A-Z]{2})?\/\d{7})(?:v\d+)?$', I)
_ID_DOI = J(r'\b(10\.\d{4,9}\/[^\s"<>]+)')


def identify(text: str) -> dict | None:  # identify ({'kind': 'doi', 'doi'} | {'kind': 'arxiv', 'id'}); a malformed %-escape raises
    s = text.strip()
    a = _ID_ARXIV.search(s) or _ID_ARXIV_OLD.search(s)
    if a and (J('arxiv', I).search(s) or J(r'^\d{4}\.\d{4,5}(v\d+)?$').search(s)):
        return {'kind': 'arxiv', 'id': a[1]}
    d = _ID_DOI.search(_decode_uri_component(s))
    if d:
        doi = J(r'[.,;)\]]+$').sub('', d[1], count=1)
        old = J(r'^10\.48550\/arxiv\.(.+)$', I).search(doi)
        return {'kind': 'arxiv', 'id': old[1]} if old else {'kind': 'doi', 'doi': doi}
    return None


_STAMP = J(r'^\s*arxiv\s*:\s*(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?\/\d{7})(?:v\d+)?(?:\s*\[[\w.-]+\])?(?:\s+\d{1,2}\s+\p{L}{3,9}\.?\s+\d{4})?\s*$', I)


def stamp_of(title) -> str | None:  # stampOf
    m = _STAMP.search(title if isinstance(title, str) else '' if title is None else _str(title))
    return m[1] if m else None


def _known(s):
    try:
        return identify(s) if isinstance(s, str) else None
    except Exception:
        return None


def id_of(csl: dict) -> dict | None:  # idOf
    stamp = stamp_of(csl.get('title'))
    got = _known(csl.get('DOI'))
    if got:
        return got
    got = next((i for i in map(_known, (csl.get('number'), csl.get('URL'))) if i and i['kind'] == 'arxiv'), None)
    return got or ({'kind': 'arxiv', 'id': stamp} if stamp else None)


def id_key(csl: dict) -> str | None:  # idKey
    i = id_of(csl)
    return i and (i['doi'] if i['kind'] == 'doi' else f"arxiv {i['id']}").lower()


_FIELDS = {'type', 'title', 'title-short', 'author', 'editor', 'translator', 'issued', 'accessed', 'container-title', 'container-title-short', 'collection-title',
           'volume', 'issue', 'page', 'number', 'edition', 'publisher', 'publisher-place', 'event-title', 'event-place', 'genre', 'DOI', 'URL', 'ISBN', 'ISSN', 'PMID',
           'PMCID', 'abstract', 'language', 'note', 'number-of-pages', 'archive', 'archive_location'}
_PERSON = {'family', 'given', 'literal', 'suffix', 'dropping-particle', 'non-dropping-particle', 'comma-suffix', 'static-ordering', 'parse-names'}
_MEETING = J(r'proceedings|conference|workshop|symposium|lecture notes in (?:computer science|artificial intelligence|bioinformatics)|communications in computer and information', I)


def _in_book(names: list, type_: str) -> dict:  # inBook
    book = book_of(names, type_)
    series = next((n for n in names if n != book), None)
    return {'container-title': book, **({'collection-title': series} if series else {})}


def tidy(csl: dict) -> dict:  # lookup.ts tidy
    out = {k: v for k, v in csl.items() if k in _FIELDS}
    for k in ('ISSN', 'ISBN'):
        if isinstance(out.get(k), list):
            out[k] = out[k][0] if out[k] else None
    if isinstance(out.get('container-title'), list):
        out.update(_in_book(out['container-title'], _str(_nn(out.get('type'), ''))))
    if isinstance(out.get('title'), list):
        out['title'] = out['title'][0] if out['title'] else None
    for k in ('author', 'editor', 'translator'):
        if isinstance(out.get(k), list):
            out[k] = [n if not isinstance(n, dict) else {p: v for p, v in (
                [(p, v) for p, v in n.items() if p in _PERSON] + ([('literal', n['name'])] if 'name' in n and not n.get('family') and not n.get('literal') else []))}
                for n in out[k]]
    if isinstance(out.get('abstract'), str):
        out['abstract'] = re.sub(r'\s+', ' ', re.sub(r'</?jats:[^>]+>', '', out['abstract'])).strip()
    if isinstance(out.get('DOI'), str):
        out['DOI'] = out['DOI'].lower()
    return clean(out)


CSL = 'application/vnd.citationstyles.csl+json'


def _get(url: str, accept: str = 'application/json', seconds: float = 8, most: int = 4 * 1024 * 1024):
    """(status, its JSON or None) through corecat's safe fetch; a fetch refused or not answered: app.core.FetchError raised. (Not tools.py's
    fetched_json: what's done with an answer here depends on its status: 429 and 5xx are asked again, another 4xx isn't)"""
    from .plugin import app
    got = app.core.fetch(url, most=most, seconds=seconds, headers={'Accept': accept}, app='bibcat')
    ok = 200 <= got['status'] < 300
    return got['status'], (json.loads(got['bytes'] or b'null') if ok else None)


def _from_crossref_csl(doi: str) -> dict | None:  # lookup.ts fromCrossref
    status, said = _get(f'https://api.crossref.org/works/{_enc(doi)}/transform/{CSL}', CSL)
    if said is None or not 200 <= status < 300:
        return None
    named = said.get('container-title')
    if isinstance(named, str) and (is_series(named) or J('chapter').search(_str(said.get('type')))):
        try:
            _, full = _get(f'https://api.crossref.org/works/{_enc(doi)}')
        except Exception:
            full = None
        names = ((full or {}).get('message') or {}).get('container-title') if isinstance(full, dict) else None
        if isinstance(names, list) and len(names) > 1:
            said.update(_in_book(names, _nn(full['message'].get('type'), '')))
            if any(_MEETING.search(n) for n in names):
                said['type'] = 'paper-conference'
    return tidy(said)


def _from_datacite_csl(doi: str) -> dict | None:  # lookup.ts fromDatacite
    status, said = _get(f'https://api.datacite.org/dois/{CSL}/{_enc(doi)}', CSL)
    return tidy(said) if said is not None and 200 <= status < 300 else None


def look_up(id_: dict) -> dict | None:  # lookUp
    if id_['kind'] == 'arxiv':
        found = _from_datacite_csl(f"10.48550/arXiv.{id_['id']}")
        return found and {**found, 'type': found.get('type'), 'URL': f"https://arxiv.org/abs/{id_['id']}", 'number': f"arXiv:{id_['id']}", 'publisher': 'arXiv'}
    return _from_crossref_csl(id_['doi']) or _from_datacite_csl(id_['doi'])


# ---------- ../online.tsx (cslOf) ----------
_TYPE = {'journal': 'article-journal', 'conference': 'paper-conference', 'preprint': 'article', 'arxiv': 'article', 'book': 'book', 'thesis': 'thesis', 'report': 'report',
         'data': 'dataset', 'software': 'software'}


def csl_of(f: dict) -> dict:  # cslOf: as its DOI (or arXiv number) has it where it's registered; else as it was found
    id_ = identify(f['url']) or (identify(f['doi']) if f['doi'] else None)
    try:
        looked = id_ and look_up(id_)
    except Exception:
        looked = None
    if looked:
        return looked

    def person(a):
        given = a['name'][:-len(a['family'])].strip() if a['family'] and a['name'].endswith(a['family']) else ''
        return {'family': a['family'], 'given': given} if given else {'literal': a['name'] or a['family']}
    return {
        'type': _TYPE.get(f['kind'], 'article-journal'), 'title': f['title'], 'author': [person(a) for a in f['authors']],
        **({'issued': {'date-parts': [[f['year']]]}} if f.get('year') else {}), **({'container-title': f['venue']} if f['venue'] else {}),
        **({'DOI': f['doi'].lower()} if f['doi'] else {}), **({'number': f"arXiv:{id_['id']}"} if id_ and id_['kind'] == 'arxiv' else {}), 'URL': f['url'],
    }


# ---------- verify/lookup.ts ----------
SOURCES = {
    'crossref': {'name': 'Crossref', 'site': 'https://api.crossref.org', 'every': 1050, 'tries': 3},
    'datacite': {'name': 'DataCite', 'site': 'https://api.datacite.org', 'every': 350, 'tries': 3},
    'semantic': {'name': 'Semantic Scholar', 'site': 'https://api.semanticscholar.org', 'every': 1100, 'tries': 4},
    'openreview': {'name': 'OpenReview', 'site': '/api/bibcat', 'every': 0, 'tries': 3},  # (plugin.py's own, called here; it keeps to OpenReview's limit)
}


class Unanswered(Exception):
    """It didn't answer: nothing is known of what was asked"""


_turns = {s: threading.Lock() for s in SOURCES}  # (each asked one thing after another)
_last = {s: 0.0 for s in SOURCES}
_speed = 1.0
_answers: dict[str, tuple[float, object]] = {}  # (url -> when, its answer; None: there's none. Kept 10 minutes, 2000 at most)
_answers_lock = threading.Lock()
KEEP, MOST_KEPT = 600, 2000


def hurry(times: float):  # hurry (for tests: how many times as fast)
    global _speed
    _speed = times


def forget_answers():  # forgetAnswers
    with _answers_lock:
        _answers.clear()


def _had(url):
    with _answers_lock:
        had = _answers.get(url)
        if had and time.monotonic() - had[0] < KEEP:
            return True, had[1]
    return False, None


def _keep(url, said):
    with _answers_lock:
        now = time.monotonic()
        if len(_answers) >= MOST_KEPT:
            for k in [k for k, (at, _) in _answers.items() if now - at >= KEEP]:
                del _answers[k]
            while len(_answers) >= MOST_KEPT:
                del _answers[next(iter(_answers))]
        _answers[url] = (now, said)


class _Answer:
    def __init__(self, status, body=None, again=None):
        self.status, self.body, self.again = status, body, again


def _through_server(path: str) -> _Answer:  # throughServer: plugin.py's /openreview, called here (its `asked`)
    from urllib.parse import parse_qs, urlsplit
    from fastapi import HTTPException
    from . import plugin
    q = parse_qs(urlsplit(path).query, keep_blank_values=True)
    title = re.sub(r'\s+', ' ', (q.get('title') or [''])[0]).strip()[:300]
    try:
        year = int((q.get('year') or ['0'])[0])
    except ValueError:
        return _Answer(422)
    if len(title) < 4:
        return _Answer(400)

    def same(a):
        return re.sub(r'[\W_]+', '', a.lower())
    try:
        newer = plugin._or_works('newer', title)
        works = newer if year >= plugin._OR_SINCE or any(same(w['title']) == same(title) for w in newer) else plugin._or_works('older', title) + newer
    except HTTPException as e:
        wait = e.detail.get('wait') if isinstance(e.detail, dict) else None
        return _Answer(503 if e.status_code == 502 else e.status_code, again=wait if isinstance(wait, (int, float)) else None)
    except Exception:
        raise Unanswered('openreview') from None
    return _Answer(200, json.loads(json.dumps({'works': works})))


def _sleep(ms: float):
    if ms > 0:
        time.sleep(ms / 1000)


def ask(source: str, path: str):  # ask: what's at an address; None: it has none
    s = SOURCES[source]
    url = s['site'] + path
    had, said = _had(url)
    if had:
        return said
    with _turns[source]:
        had, said = _had(url)
        if had:
            return said
        n = 0
        while True:
            n += 1
            _sleep(max(0.0, _last[source] + s['every'] / _speed - time.monotonic() * 1000))
            _last[source] = time.monotonic() * 1000
            again = 1500 * min(4, n)
            try:
                if source == 'openreview':
                    answer = _through_server(url)
                else:
                    from .plugin import app
                    got = app.core.fetch(url, most=8 * 1024 * 1024, seconds=8, headers={'Accept': 'application/json'}, app='bibcat')
                    ok = 200 <= got['status'] < 300
                    answer = _Answer(got['status'], json.loads(got['bytes'] or b'null') if ok else None)
                    wait = str((got.get('headers') or {}).get('retry-after') or '')
                    if wait.isdigit():  # (corecat 1.13's fetch passes it on: a registry's Retry-After, kept to as OpenReview's wait is)
                        answer.again = int(wait)
                ok = 200 <= answer.status < 300
                if ok or answer.status == 404:
                    said = answer.body if ok else None
                    _keep(url, said)
                    return said
                if answer.status != 429 and answer.status < 500:
                    raise Unanswered(str(answer.status))
                # (how long till it may be asked again: OpenReview's, as this server says, a minute at most; a registry's Retry-After,
                # 15 seconds at most (the page can't read another site's, and waits as it would without one))
                again = min(62 if source == 'openreview' else 15, answer.again or 0) * 1000 or again
            except Unanswered:
                raise
            except Exception:
                pass  # (it didn't answer, or not as JSON: asked again)
            if n >= s['tries']:
                raise Unanswered(source)
            _sleep(again / _speed)


# ---- OpenReview (its notes, as plugin.py passes them on)
_STANDS = [(J(r'withdrawn', I), 'Withdrawn', 'withdrawn'), (J(r'desk[ _]?reject', I), 'Desk Rejected', 'rejected'), (J(r'reject', I), 'Rejected', 'rejected'),
           (J(r'submi(?:ssion|tted)', I), 'Submitted', 'submitted')]
_OR_WORDS = J(r'\b(?:conference|desk|rejected|withdrawn|submission|submitted|to|by|authors?)\b', I)
_OR_JOURNAL = J(r'journal|transactions|tmlr|jmlr', I)
_OR_CONFERENCE = J(r'conf|workshop|iclr|neurips|nips|icml|cvpr|iccv|eccv|aaai|ijcai|acl|emnlp|naacl|colt|aistats|uai|corl|midl|kdd', I)


def from_openreview(n: dict) -> dict:  # fromOpenReview
    venue, venueid = n.get('venue') or '', n.get('venueid') or ''
    where, doi = f'{venue} {venueid}', _nn(n.get('doi'), '')
    stands = next((s for s in _STANDS if s[0].search(where)), None)
    bare = re.sub(r'\s+', ' ', _OR_WORDS.sub(' ', venue)).strip() or J(r'\.\w+$').sub('', venueid.split('/')[0], count=1)
    kind = ('preprint' if stands else 'arxiv' if J(r'corr|arxiv', I).search(where) else 'journal' if _OR_JOURNAL.search(where)
            else 'conference' if _OR_CONFERENCE.search(where) else 'other')
    return {
        'source': 'openreview', 'title': n['title'], 'year': n.get('year'), 'venue': f'{bare} ({stands[1]})' if stands else venue_alone(venue), 'kind': kind, 'doi': doi,
        'url': f"https://openreview.net/forum?id={_enc(str(n['id']))}", 'updates': [], **({'status': stands[2]} if stands else {}),
        'authors': [{'name': name, 'family': family_of(name)} for name in n.get('authors') or []],
    }


# ---- Crossref
SELECT = 'DOI,title,subtitle,author,issued,published-print,published-online,container-title,type,updated-by'
_TYPES = {'journal-article': 'journal', 'proceedings-article': 'conference', 'proceedings': 'conference', 'posted-content': 'preprint', 'dissertation': 'thesis',
          'report': 'report', 'report-component': 'report', 'dataset': 'data'}


def _kind_of(type_=None) -> str:  # kindOf
    type_ = '' if type_ is None else type_
    return _TYPES.get(type_) or ('book' if J('book|monograph|reference|edited').search(type_) else 'other')


def _year_of(d) -> int | None:  # lookup.ts yearOf
    parts = (d or {}).get('date-parts') if isinstance(d, dict) else None
    y = parts[0][0] if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0] else None
    return y


def from_crossref(w: dict) -> dict:  # fromCrossref
    venue = book_of(w.get('container-title'), _nn(w.get('type'), ''))
    sub = (w.get('subtitle') or [None])[0] if isinstance(w.get('subtitle'), list) and w.get('subtitle') else None
    title = (w.get('title') or [None])[0] if isinstance(w.get('title'), list) and w.get('title') else None
    chapter = w.get('type') == 'book-chapter' and bool(J(r'proceedings|conference|workshop|lecture notes', I).search(' '.join(_str(x) if x is not None else '' for x in w.get('container-title') or [])))
    return {
        'source': 'crossref', 'title': _nn(title, ''), **({'subtitle': sub} if sub is not None else {}),
        'authors': [{'family': _nn(a.get('family'), a.get('name'), ''), 'name': ' '.join(str(x) for x in (a.get('given'), _nn(a.get('family'), a.get('name'))) if x)}
                    for a in w.get('author') or []],
        'year': _year_of(w.get('issued')), 'years': [y for y in (_year_of(w.get('published-print')), _year_of(w.get('published-online'))) if y], 'venue': venue,
        'kind': 'conference' if chapter else _kind_of(w.get('type')), 'doi': w['DOI'], 'url': f"https://doi.org/{w['DOI']}",
        'updates': [{'type': u['type'], 'doi': u['DOI']} for u in w.get('updated-by') or []],
    }


# ---- DataCite
_GENERAL = {'Preprint': 'preprint', 'JournalArticle': 'journal', 'ConferencePaper': 'conference', 'ConferenceProceeding': 'conference', 'Book': 'book',
            'BookChapter': 'book', 'Dissertation': 'thesis', 'Report': 'report', 'Dataset': 'data', 'Software': 'software'}


_ARXIV_DOI = J(r'^10\.48550\/arxiv\.', I)


def from_datacite(d: dict) -> dict:  # fromDataCite
    a = d['attributes']
    pub = a.get('publisher')
    publisher = pub if isinstance(pub, str) else _nn((pub or {}).get('name'), '')
    arxiv = bool(J(r'^10\.48550\/arxiv', I).search(a['doi']))
    titles = a.get('titles') or []
    t = next((t for t in titles if not t.get('titleType')), None) or (titles[0] if titles else None)

    def person(c):
        name = _nn(c.get('name'), '')
        split = re.split(r',\s*', name)
        family, given = split[0], split[1] if len(split) > 1 else ''
        return {'family': _nn(c.get('familyName'), family if given else family_of(family)),
                'name': f"{c['givenName']} {_str(c.get('familyName')) if c.get('familyName') is not None else 'undefined'}" if c.get('givenName') else f'{given} {family}' if given else name}
    year = a.get('publicationYear')
    if isinstance(year, str) and year.isdigit():
        year = int(year)
    return {
        'source': 'datacite', 'title': _nn((t or {}).get('title'), ''), 'year': _nn(year, None), 'venue': ((a.get('container') or {}).get('title') or publisher),
        'kind': 'arxiv' if arxiv else _GENERAL.get(_nn((a.get('types') or {}).get('resourceTypeGeneral'), ''), 'other'), 'doi': a['doi'],
        'authors': [person(c) for c in a.get('creators') or []],
        'url': 'https://arxiv.org/abs/' + _ARXIV_DOI.sub('', a['doi'], count=1) if arxiv else f"https://doi.org/{a['doi']}", 'updates': [],
    }


# ---- Semantic Scholar
def from_semantic(p: dict) -> dict:  # fromSemantic
    ids = p.get('externalIds') or {}
    doi, arxiv = _nn(ids.get('DOI'), ''), ids.get('ArXiv')
    venue = p.get('venue') or (p.get('journal') or {}).get('name') or ''
    types = p.get('publicationTypes') or []
    pv = (p.get('publicationVenue') or {}).get('type')
    kind = ('arxiv' if J(r'^arxiv|^corr$', I).search(venue) or (not venue and arxiv) else 'conference' if pv == 'conference' or 'Conference' in types
            else 'book' if 'Book' in types else 'journal' if pv == 'journal' or 'JournalArticle' in types else 'other')
    return {
        'source': 'semantic', 'title': p['title'], 'year': _nn(p.get('year'), None), 'venue': venue, 'kind': kind, 'doi': doi,
        'url': f'https://doi.org/{doi}' if doi else f'https://arxiv.org/abs/{arxiv}' if arxiv else f"https://www.semanticscholar.org/paper/{p['paperId']}", 'updates': [],
        'authors': [{'name': a['name'], 'family': family_of(a['name'])} for a in p.get('authors') or []],
    }


def by_doi(source: str, doi: str) -> dict | None:  # byDoi
    if source == 'crossref':
        a = ask('crossref', f'/works/{_enc(doi)}')
        return a and from_crossref(a['message'])
    a = ask('datacite', f'/dois/{_enc(doi)}')
    return a and from_datacite(a['data'])


_HYPHENED = J(r'^(?:self|multi|pre|non|semi|co|cross|end|fine|low|high|long|short|large|small|data|state|real|well|one|two|three|zero|few|near|anti|inter|intra|meta|class|time|word|object|domain|task|attention|context|memory|human|computer|machine)$', I)
_JOINED = J(r'^(self|multi|semi|cross|non|zero|few|fine|large|small|long|short|high|low|two|three|data|object|attention|context|memory|human|pre|anti|inter|intra|meta)(\p{L}{4,})$', I)
_WHOLE = J(r'^(?:multipl|multitud|selfish|semin|nonet|reali|states|statement|statist|highl|highw|longit|lower|datas|databa|objecti|objects|contextu|memoryl|humani|humano|endo|endl|endors|predic|prese|prefer|prepar|preci|preval|prevent|previ|premi|presum|interp|interac|intern|interest|interf|interv|intermed|intric|antic|metab|metaph|metal|crossov|shortc|oner|finel|cong|cont|conv|cons|comp|comm|comb|corr|coord|coup|cover|coars|coeff|cogn|coher|coll|color|column|conce|cond|conf|conn|copy|count)', I)


def parted(title: str) -> str:  # parted: '' if nothing's parted
    out = re.sub(L + '+', lambda m: m[0] if _WHOLE.search(m[0]) else _JOINED.sub(r'\1-\2', m[0], count=1), title)
    return '' if out == title else out


def _as_written(sought: dict) -> str:  # asWritten
    t = sought['title']
    for a, b in sought['broken']:
        if _HYPHENED.search(a):
            t = t.replace(a + b, f'{a}-{b}', 1)
    return t


def _search_crossref(sought):
    q = (_as_written(sought) + ' ' + sought['name']).strip()
    a = ask('crossref', f'/works?query.bibliographic={_enc(q)}&rows=8&select={SELECT}')
    return [from_crossref(w) for w in ((a or {}).get('message') or {}).get('items') or []] if a else []


def _search_datacite(sought):
    unsure = {''.join(b) for b in sought['broken']}
    words = [w for w in re.split(NOT_LN + '+', unicodedata.normalize('NFC', sought['title'])) if len(w) > 2 and w not in unsure][:12]
    who = re.findall(L + '{2,}', sought['name'])

    def all_(some, how):
        return '(' + f' {how} '.join(f'"{w}"' for w in some) + ')'

    def look(more):
        q = 'titles.title:' + all_(words, 'AND') + more
        a = ask('datacite', f'/dois?query={_enc(q)}&page%5Bsize%5D=8')
        return [from_datacite(d) for d in (a or {}).get('data') or []]
    if not words:
        return []
    theirs = look(f" AND creators.name:{all_(who, 'OR')}") if who else []
    return theirs if theirs or len(words) < 4 else look('')


def _search_openreview(sought):
    y = _num(sought.get('year'))
    y = 0 if math.isnan(y) or not y else _int(y)
    a = ask('openreview', f"/openreview?title={_enc(_as_written(sought))}&year={y}")
    return [from_openreview(n) for n in (a or {}).get('works') or []]


def _search_semantic(sought):
    fields = 'fields=title,year,venue,externalIds,authors,publicationTypes,publicationVenue,journal'
    words = re.sub(NOT_LN + '+', ' ', _as_written(sought)).strip()
    best = [from_semantic(p) for p in (ask('semantic', f'/graph/v1/paper/search/match?query={_enc(words)}&{fields}') or {}).get('data') or []]
    family = [w.lower() for w in re.findall(L + '{2,}', sought['name'])]
    if not family or any(a['family'].lower() in family for f in best for a in f['authors']):
        return best
    q = words + ' ' + sought['name']
    more = ask('semantic', f'/graph/v1/paper/search?query={_enc(q)}&limit=5&{fields}')
    return best + [from_semantic(p) for p in (more or {}).get('data') or []]


BY_SEARCH = {'crossref': _search_crossref, 'datacite': _search_datacite, 'semantic': _search_semantic, 'openreview': _search_openreview}  # bySearch


# ---------- verify/reference.ts ----------
_KIND_OF = {'article-journal': 'journal', 'paper-conference': 'conference', 'book': 'book', 'chapter': 'book', 'thesis': 'thesis', 'report': 'report', 'dataset': 'data',
            'software': 'software', 'webpage': 'web', 'post-weblog': 'web'}


def reference_of(i: dict) -> dict:  # referenceOf: a reference as the check takes it
    csl = i['csl']
    stamp = stamp_of(csl.get('title'))
    c = {**csl, 'title': ''} if stamp else csl
    doi = _str(_nn(c.get('DOI'), '')).strip()
    m1 = J(r'10\.48550\/arxiv\.(\S+)', I).search(doi)
    m2 = J(r'arxiv\.org\/(?:abs|pdf)\/([\w.\-/]+?)(?:v\d+)?(?:\.pdf)?$', I).search(_str(_nn(c.get('URL'), '')))
    arxiv = (m1[1] if m1 else None) or (m2[1] if m2 else None) or stamp or ''
    people = c.get('author') or []
    authors, year, venue = ', '.join(name_of(n) for n in people), year_of_csl(c), _str(_nn(c.get('container-title'), ''))
    if arxiv and not c.get('container-title'):
        kind = 'arxiv'
    elif c.get('type') in _KIND_OF:
        kind = _KIND_OF[c['type']]
    elif c.get('URL') and not doi and not c.get('container-title') and not c.get('publisher'):
        kind = 'software' if J(r'github\.com|gitlab\.|pypi\.org|npmjs\.', I).search(_str(c['URL'])) else 'web'
    else:
        kind = 'other'
    text = '. '.join(_str(x) for x in (authors, year, c.get('title'), venue, doi) if x)
    return {'id': i.get('id'), 'families': [family_of_name(n) for n in people], 'title': _str(_nn(c.get('title'), '')), 'authors': authors, 'year': year, 'venue': venue,
            'doi': '' if arxiv and J(r'10\.48550', I).search(doi) else doi, 'arxiv': arxiv, 'kind': kind, 'broken': [], 'text': text}


# ---------- verify/check.ts ----------
VERDICTS = ('retracted', 'differs', 'missing', 'unsure', 'confirmed')
SELDOM = ('web', 'software', 'thesis', 'report')
FROM_DATACITE = J(r'^10\.(?:48550|5281|6084|17605|5061|7910)\/')
RULES = 3  # (as check.ts's: counted up as a check says something else of the same reference)


def check(ref: dict) -> dict:  # check
    return {**_look_into(ref), 'rules': RULES}


def check_item(item: dict) -> dict:
    """One library item checked as a page checks it (check(referenceOf(item))): its Checked"""
    return check(reference_of(item))


def _drop(d: dict) -> dict:
    """Without what's undefined in the TS (JSON leaves those out)"""
    return {k: v for k, v in d.items() if v is not None}


def _look_into(ref: dict) -> dict:  # lookInto
    if ref['kind'] in ('web', 'software') and not ref['doi'] and not ref['arxiv']:
        return {'verdict': 'unsure', 'why': 'web', 'differences': [], 'asked': [], 'kind': ref['kind']}
    asked: dict[str, str] = {}
    could: list[dict] = []
    wrong_id, other = None, None
    rank = {'none': 0, 'failed': 1, 'found': 2}

    def note(source, answer):
        if rank[answer] >= rank[asked.get(source, 'none')]:
            asked[source] = answer

    def take(source, some):
        mine = [c for c in ({'found': f, 'fit': fits(ref, f)} for f in some) if is_it(c['fit'], ref)]
        could.extend(mine)
        note(source, 'found' if mine else 'none')
        return mine

    def from_(source, work):
        try:
            return work()
        except Exception as e:
            if not isinstance(e, Unanswered):
                log.warning('verify: %s answered as it should not: %r', source, e)
            note(source, 'failed')
            return Ellipsis  # (undefined: it failed)

    def good():
        return any(is_good(c['fit']) for c in could)

    # By its number, if it has one: what that's of has to be it
    id_ = ref['doi'] or (ref['arxiv'] and f"10.48550/arXiv.{ref['arxiv']}")
    if id_:
        order = ('datacite',) if FROM_DATACITE.search(id_) else ('crossref', 'datacite')
        there, sure = None, True
        for source in order:
            there = from_(source, lambda: by_doi(source, id_))
            if there is Ellipsis:
                sure = False
                there = None
                continue
            if there:
                fit = fits(ref, there)
                if not ref['title'] and there['title']:
                    could.append({'found': there, 'fit': {**fit, 'title': 'near', 'by': 1}})
                    note(source, 'found')
                elif not is_it(fit, ref) and fit['first'] and fit['authors'] and fit['year']:
                    could.append({'found': there, 'fit': {**fit, 'title': 'near'}})
                    note(source, 'found')
                elif ref['title'] and there['title'] and script(ref['title']) != script(there['title']) and fit['year'] is not False:
                    note(source, 'found')
                    other = there
                elif not take(source, [there]):
                    wrong_id = {'id': ref['doi'] or f"arXiv:{ref['arxiv']}", 'title': there['title'], 'url': there['url']}
                break
        if not there and sure:
            wrong_id = {'id': ref['doi'] or f"arXiv:{ref['arxiv']}"}
    # By its title
    title = ref['title']
    name = _NAME_CUT.split(ref['authors'])[0].strip()
    if len(letters(title)) > 3:
        for source in ('crossref', 'datacite', 'semantic', 'openreview'):
            if source in ('semantic', 'openreview') and ref['kind'] in ('web', 'software'):
                break
            if good() or any(c['fit']['title'] == 'near' and id_ and c['fit']['by'] < 0.72 for c in could):
                break
            some = from_(source, lambda: BY_SEARCH[source]({'title': title, 'name': name, 'broken': ref['broken'], 'year': ref['year']}))
            if some is not Ellipsis and some is not None:
                take(source, some)
    # (nothing by the title as it's written: its words run together, parted)
    apart = '' if could else parted(title)
    if apart:
        for source in ('crossref', 'semantic', 'datacite', 'openreview'):
            if could:
                break
            some = from_(source, lambda: BY_SEARCH[source]({'title': apart, 'name': name, 'broken': [], 'year': ref['year']}))
            if some is not Ellipsis and some is not None:
                take(source, some)
    # (cited as out somewhere, and found only as a preprint: OpenReview may know how it went there)
    if ('openreview' not in asked and could and all(c['found']['kind'] in ('arxiv', 'preprint') for c in could) and ref['venue']
            and not J(r'arxiv|\bcorr\b', I).search(ref['venue'])):
        some = from_('openreview', lambda: BY_SEARCH['openreview']({'title': could[0]['found']['title'], 'name': name, 'broken': [], 'year': ref['year']}))
        if some is not Ellipsis and some is not None:
            take('openreview', [f for f in some if f['kind'] != 'arxiv'])

    def early(f):
        return f['kind'] in ('arxiv', 'preprint') and not f.get('status')

    def is_out(f):
        return f['kind'] in ('conference', 'journal')
    # (found only as a preprint: whether it came out somewhere)
    if could and all(early(c['found']) for c in could) and len(letters(could[0]['found']['title'])) > 7:
        for source in ('crossref', 'semantic'):
            some = from_(source, lambda: BY_SEARCH[source]({'title': could[0]['found']['title'], 'name': name, 'broken': [], 'year': ref['year']}))

            def came(f):
                fit = fits(ref, f)
                return is_out(f) and is_good(fit) and fit['first'] is True
            if some is not Ellipsis and some is not None and take(source, [f for f in some if came(f)]):
                break

    # (of two as good: one that came out, the earliest; then one that's said how it went, then a preprint)
    def told(f):
        return 0.2 if f.get('status') else 0 if f['kind'] in ('arxiv', 'preprint') else 0.3 - max(0, _nn(f.get('year'), 2100) - 1900) * 0.0004
    could.sort(key=cmp_to_key(lambda a, b: _sign(score(b['fit']) + told(b['found']) - score(a['fit']) - told(a['found']))))
    best = could[0] if could else None
    if best and early(best['found']):
        best = next((c for c in could if is_out(c['found']) and is_good(c['fit'])), None) or best

    def listed():
        return [{'source': s, 'answer': a} for s, a in asked.items()]
    there_ = None
    if best and other_venue(ref['venue'], best['found']['venue']):
        kv = known_venue(ref['venue'])
        there_ = next((c for c in could if is_out(c['found']) and is_good(c['fit']) and (known_venue(c['found']['venue']) or {}).get('name') == (kv or {}).get('name')
                       and not other_venue(ref['venue'], c['found']['venue'])), None)
    by_its_doi = bool(there_) and bool(ref['doi']) and best['found']['doi'].lower() == ref['doi'].lower()
    if there_ and not by_its_doi:
        best = there_
    if not best and other:
        return {'verdict': 'retracted' if taken_back(other) else 'unsure', 'why': 'language', 'found': other, 'differences': [], 'asked': listed(), 'kind': ref['kind']}
    if not best:
        failed = any(a['answer'] == 'failed' for a in listed())
        seldom = ref['kind'] in SELDOM or (ref['kind'] == 'book' and not id_)
        why = 'failed' if failed else 'kind' if seldom else None if title else 'untitled'
        return _drop({'verdict': 'unsure' if failed or seldom or not title else 'missing', 'why': why, 'wrongId': wrong_id,
                      'differences': _id_wrong(ref, wrong_id), 'asked': listed(), 'kind': ref['kind']})
    found = best['found']
    # (what's become of it is known at Crossref; another version of it that's there may have been taken back)
    if found['source'] != 'crossref' and found['doi'] and not FROM_DATACITE.search(found['doi']):
        same = from_('crossref', lambda: by_doi('crossref', found['doi']))
        if same is not Ellipsis and same and is_it(fits(ref, same), ref):
            found = {**found, 'updates': same['updates'], 'title': same['title'] if taken_back(same) else found['title']}
    gone = taken_back(found) or next((g for g in (taken_back(c['found']) for c in could if is_good(c['fit'])) if g), None)
    # (years and names may be another version's of the same work)
    fit = {**best['fit'],
           'year': True if any(c['fit']['title'] == 'same' and c['fit']['first'] is not False and c['fit']['year'] for c in could) else best['fit']['year'],
           'authors': True if any(c['fit']['title'] == 'same' and c['fit']['authors'] for c in could) else best['fit']['authors']}
    away = elsewhere(ref['venue'], found)  # (OpenReview's submission of one cited as out elsewhere: only its title and authors are gone by)
    different = [d for d in differences(ref, found, fit) if (d['field'] != 'venue' or not by_its_doi) and (not away or d['field'] in ('title', 'authors'))] + _id_wrong(ref, wrong_id, found)
    out = {
        'verdict': 'retracted' if gone else 'differs' if different else 'confirmed', 'found': found, 'differences': different, 'wrongId': wrong_id,
        'corrected': any(J(r'correct|errat|corrig', I).search(u['type']) for u in found['updates']), 'asked': listed(),
        'kind': found['kind'] if ref['kind'] == 'other' else ref['kind'],
    }
    if ref['arxiv'] and is_out(found) and (not ref['venue'] or J(r'arxiv|\bcorr\b', I).search(ref['venue'])):
        out['published'] = out_in(found['venue'], found.get('year'))
    if fit['year'] is None and found.get('year') and ref['year'] and _num(ref['year']) > found['year'] + 1:
        out['edition'] = found['year']
    return _drop(out)


_NAME_CUT = J(r',|;|&|\band\b|\bet al')


def _sign(x: float) -> int:
    return (x > 0) - (x < 0)


def _id_wrong(ref: dict, wrong: dict | None, found: dict | None = None) -> list[dict]:  # idWrong
    return [{'field': 'doi', 'cited': ref['doi'] or wrong['id'], 'found': found['doi'] if found else ''}] if wrong else []


# ---------- verify/store.ts ----------
def stored(checked: dict, item: dict, at: int | None = None) -> dict:
    """What a page keeps in item['checked'] for a result (store.ts's setChecked(id, {result, of: checkKey(csl), at})): it's of the reference as it is
    now; changed, it's no longer of it"""
    return {'result': checked, 'of': check_key(item['csl']), 'at': int(time.time() * 1000) if at is None else at}


def is_old(c: dict) -> bool:  # isOld: found by an older check, but for what was said by hand
    return not c.get('own') and (c['result'].get('rules') or 0) < RULES


def checked_of(item: dict) -> dict | None:  # checkedOf: what's known of one, if what it says is as it was then
    c = item.get('checked')
    return c if c and c.get('of') == check_key(item['csl']) and not is_old(c) else None


# ---------- verify/correct.ts ----------
def _only_preprint(venue: str, f: dict) -> bool:  # onlyPreprint
    return is_other_edition(venue, f['venue']) or (f['kind'] == 'arxiv' and bool(venue) and not J(r'arxiv|\bcorr\b', I).search(venue)) or elsewhere(venue, f)


def _plain_url(u: str) -> str:  # plainUrl
    s = J(r'^https?:\/\/(?:www\.|dx\.)?').sub('', u.strip().lower(), count=1)
    s = J(r'(arxiv\.org\/)(?:abs|pdf)\/').sub(r'\1', s, count=1)
    s = J(r'v\d+(?:\.pdf)?$|\.pdf$').sub('', s, count=1)
    return J(r'\/+$').sub('', s, count=1)


def _key_of_url(u: str) -> str | None:  # keyOfUrl
    try:
        i = identify(u)
        return i and (i['doi'] if i['kind'] == 'doi' else f"10.48550/arxiv.{i['id']}").lower()
    except Exception:
        return None


def off_in(item: dict, r: dict) -> list[str]:  # offIn: what in it isn't as found (in the order the TS's Set has them)
    out = list(dict.fromkeys(d['field'] for d in r['differences']))
    add = lambda k: out.append(k) if k not in out else None
    f, csl = r.get('found'), item['csl']
    if not f:
        return out
    ref = reference_of(item)
    doi = f['doi'].lower()
    if _only_preprint(ref['venue'], f):
        return out
    if f['venue'] and not (f['kind'] == 'arxiv' and not ref['venue']) and not same_venue(ref['venue'], f['venue'], venue_of):
        add('venue')
    # (Semantic Scholar has a paper's venue with its preprint's year)
    if f.get('year') and _str(f['year']) != ref['year'] and not (f['source'] == 'semantic' and abs(f['year'] - _num(ref['year'])) < 3) and r.get('edition') is None:
        add('year')
    if doi and not ref['doi'] and not J(r'^10\.48550\/').search(doi):
        add('doi')
    url = _str(_nn(csl.get('URL'), ''))
    at = _key_of_url(url)
    if f['url'] and ((_plain_url(url) != _plain_url(f['url']) and not (doi and (at == doi or (not at and _str(_nn(csl.get('DOI'), '')).lower() == doi
                                                                                          and not J(r'semanticscholar\.org', I).search(url)))))
                     if url else (not id_key(csl) and not doi)):
        add('url')
    return out


WHERE = ('volume', 'issue', 'page', 'publisher', 'ISSN', 'ISBN', 'event-title', 'collection-title', 'number')


def corrected(item: dict, r: dict, at: int | None = None) -> dict:
    """"Use what was found" (correct.ts's corrected, applied to the item as it is): {'csl': the reference put right from the record found (looked up
    here), 'checked': what's then kept with it (confirmed, or still retracted)}"""
    f = r['found']
    off = set(off_in(item, r))
    found = csl_of(f)
    ref = reference_of(item)
    venue, arxiv = ref['venue'], ref['arxiv']
    keeps = _only_preprint(venue, f)
    kind = 'paper-conference' if f['kind'] == 'conference' else 'article-journal' if f['kind'] == 'journal' else None
    early = bool(kind) and found.get('type') == 'article'
    csl = {**item['csl']}

    def set_(k, v):
        if v is not None and v != '':
            csl[k] = v
    if 'title' in off:
        set_('title', parted_as(_str(_nn(csl.get('title'), '')), f['title']) or f['title'])
    if 'authors' in off and f['authors']:
        set_('author', found['author'] if found.get('author') else None)
    if 'doi' in off:
        if f['doi']:
            set_('DOI', f['doi'])
        else:
            csl.pop('DOI', None)
    if not keeps or 'year' in off:
        if 'year' in off or not csl.get('issued'):
            set_('issued', _nn(None if early and f.get('year') else found.get('issued'), {'date-parts': [[f['year']]]} if f.get('year') else None))
    if not keeps:
        if 'venue' in off:
            set_('container-title', f['venue'] if f.get('status') else _nn(found.get('container-title'), f['venue']))
            if not f.get('status') and found.get('type'):
                csl['type'] = kind if early else found['type']
            for k in WHERE:
                if k != 'number' or not J('arxiv', I).search(_str(_nn(csl.get('number'), ''))):
                    csl.pop(k, None)
        for k in WHERE:
            if (k != 'number' or not csl.get('number')) and not (early and k == 'publisher'):
                set_(k, found.get(k))
        if 'url' in off or csl.get('URL') or not csl.get('DOI'):
            set_('URL', f['url'] if f['doi'] else (found.get('URL') or f['url']))
        if arxiv and not csl.get('number'):
            set_('number', f'arXiv:{arxiv}')
        if not csl.get('DOI') and f['doi']:
            set_('DOI', f['doi'])
    y = _num(year_of_csl(csl))
    now = {**f, 'venue': f['venue'] if keeps else _str(_nn(csl.get('container-title'), f['venue'])),
           'year': f.get('year') if keeps else (_int(y) if y and not math.isnan(y) else f.get('year')), 'url': f['url'] if keeps else _str(_nn(csl.get('URL'), f['url']))}
    result = {k: v for k, v in r.items() if k not in ('wrongId', 'published')}
    result.update(found=now, verdict='retracted' if r['verdict'] == 'retracted' else 'confirmed', differences=[])
    return {'csl': csl, 'checked': {'result': result, 'of': check_key(csl), 'at': int(time.time() * 1000) if at is None else at}}


def corrected_csl(item: dict, checked: dict) -> dict:
    """The CSL after "Use what was found" (correct.ts), as the page writes it"""
    return corrected(item, checked)['csl']


def is_to_correct(item: dict) -> bool:  # isToCorrect: put right with the rest, all at once (not where a person said what was found isn't it)
    k = checked_of(item)
    return bool(k and k['result'].get('found') and k.get('own') not in ('missing', 'unsure') and off_in(item, k['result']))


# ---------- the page's online search (lookup.ts's searchAt, together): for bibcat_search_online ----------
WORKS = ','.join(f'type:{t}' for t in ('journal-article', 'proceedings-article', 'posted-content', 'book', 'book-chapter', 'monograph', 'edited-book',
                                       'reference-book', 'dissertation', 'report'))
PART = re.compile(r'^\s*(?:table|figure|fig\.?|supplementary(?: material)?|appendix|data from|additional file)\s*[\dA-Z.]{0,5}\s*[:.]', re.I)


def search_at(source: str, text: str) -> list[dict]:  # searchAt
    q = _enc(text.strip())
    if source == 'crossref':
        a = ask('crossref', f'/works?query.bibliographic={q}&rows=10&select={SELECT}&filter={WORKS}')
        found = [from_crossref(w) for w in ((a or {}).get('message') or {}).get('items') or []]
    else:
        a = ask('semantic', f'/graph/v1/paper/search?query={q}&limit=10&fields=title,year,venue,externalIds,authors,publicationTypes,publicationVenue,journal')
        found = [from_semantic(p) for p in (a or {}).get('data') or []]
    out, other, said = [f for f in found if not PART.search(f.get('title') or '')], parted(text), letters(text)
    return together(search_at(source, other), out) if other and not any(said in letters(f.get('title') or '') for f in out) else out


def together(a: list[dict], b: list[dict]) -> list[dict]:  # together
    seen, out = set(), []
    for k in range(max(len(a), len(b))):
        for f in (a[k] if k < len(a) else None, b[k] if k < len(b) else None):
            if not f or not f.get('title'):
                continue
            keys = [x for x in ((f.get('doi') or '').lower(), re.sub(NOT_LN, '', (f.get('title') or '').lower())) if x]
            if any(x in seen for x in keys):
                continue
            seen.update(keys); out.append(f)
    return out
