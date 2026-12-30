"""References read from the text other programs give (BibTeX, RIS, CSL-JSON) into CSL, on the server, as the page's formats.ts reads them
with citation-js: the fields citation styles know, people's names split, LaTeX's accents and braces undone. For bibcat_add's text."""
import json
import re
import unicodedata

# ---------- BibTeX ----------
ACCENTS = {"'": '\u0301', '`': '\u0300', '^': '\u0302', '"': '\u0308', '~': '\u0303', '=': '\u0304', '.': '\u0307', 'u': '\u0306', 'v': '\u030c',
           'H': '\u030b', 'c': '\u0327', 'k': '\u0328', 'r': '\u030a'}
LETTERS = {'ss': 'ß', 'ae': 'æ', 'AE': 'Æ', 'oe': 'œ', 'OE': 'Œ', 'o': 'ø', 'O': 'Ø', 'l': 'ł', 'L': 'Ł', 'aa': 'å', 'AA': 'Å', 'i': 'ı', 'j': 'ȷ'}
MONTHS = {m: n for n, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split(), 1)}
TYPES = {'article': 'article-journal', 'inproceedings': 'paper-conference', 'conference': 'paper-conference', 'proceedings': 'book',
         'book': 'book', 'inbook': 'chapter', 'incollection': 'chapter', 'phdthesis': 'thesis', 'mastersthesis': 'thesis', 'thesis': 'thesis',
         'techreport': 'report', 'report': 'report', 'manual': 'report', 'misc': 'document', 'unpublished': 'manuscript', 'online': 'webpage',
         'software': 'software', 'dataset': 'dataset', 'patent': 'patent', 'booklet': 'book'}


def unlatex(s: str) -> str:
    """LaTeX's accents, letters and braces undone: {\\"o} ö, \\'{e} é, {\\ss} ß, -- –, {NAACL} NAACL"""
    s = re.sub(r'\\([\'`^"~=.uvHckr])\s*\{?\s*\\?([A-Za-z])\s*\}?', lambda m: unicodedata.normalize('NFC', m[2] + ACCENTS[m[1]]), s)
    s = re.sub(r'\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i|j)(?![A-Za-z])\s*', lambda m: LETTERS[m[1]], s)
    s = re.sub(r'\\(?:textit|textbf|emph|textrm|textsc|mathrm|text)\s*', '', s)
    s = s.replace('---', '—').replace('--', '–').replace('\\&', '&').replace('\\%', '%').replace('\\_', '_').replace('\\$', '$').replace('~', ' ')
    s = re.sub(r'(?<!\\)[{}]', '', s)
    return re.sub(r'\s+', ' ', s).strip()


def _value(text: str, k: int, strings: dict) -> tuple[str, int]:
    """A field's value from text[k:]: {…}, "…", a number or a @string name, joined by #"""
    out = []
    while True:
        while k < len(text) and text[k].isspace():
            k += 1
        if k < len(text) and text[k] == '{':
            depth, j = 0, k
            while j < len(text):
                if text[j] == '{' and text[j - 1:j] != '\\':
                    depth += 1
                elif text[j] == '}' and text[j - 1:j] != '\\':
                    depth -= 1
                    if not depth:
                        break
                j += 1
            out.append(text[k + 1:j]); k = j + 1
        elif k < len(text) and text[k] == '"':
            j, depth = k + 1, 0
            while j < len(text) and not (text[j] == '"' and not depth):
                depth += (text[j] == '{') - (text[j] == '}'); j += 1
            out.append(text[k + 1:j]); k = j + 1
        else:
            m = re.match(r'[^\s,#}]+', text[k:])
            word = m[0] if m else ''
            out.append(strings.get(word.lower(), word)); k += len(word)
        while k < len(text) and text[k].isspace():
            k += 1
        if k < len(text) and text[k] == '#':
            k += 1
            continue
        return ''.join(out), k


def _entries(text: str):
    """Each entry: (type, key, {field: raw value}); @string kept for those after it, @comment and @preamble left out"""
    strings, k = {m: m for m in MONTHS}, 0
    while True:
        at = text.find('@', k)
        if at < 0:
            return
        m = re.match(r'@\s*([A-Za-z]+)\s*([{(])', text[at:])
        if not m:
            k = at + 1
            continue
        kind, k = m[1].lower(), at + m.end()
        close = '}' if m[2] == '{' else ')'
        if kind in ('comment', 'preamble'):
            depth = 1
            while k < len(text) and depth:
                depth += (text[k] == m[2]) - (text[k] == close); k += 1
            continue
        fields, key = {}, ''
        if kind != 'string':
            km = re.match(r'\s*([^,\s]*)\s*,', text[k:])
            if km:
                key, k = km[1], k + km.end()
        while k < len(text):
            fm = re.match(r'\s*([A-Za-z][\w\-:.+]*)\s*=', text[k:])
            if not fm:
                break
            name, k = fm[1].lower(), k + fm.end()
            v, k = _value(text, k, strings)
            fields[name] = v
            while k < len(text) and text[k] in ' \t\r\n,':
                k += 1
        while k < len(text) and text[k] != close:
            k += 1
        k += 1
        if kind == 'string':
            strings.update({n: v for n, v in fields.items()})
            continue
        yield kind, key, fields


def people(s: str) -> list[dict]:
    """BibTeX's names, "and" between them: "Family, Given", "Given Family", "von Family, Jr, Given", or {An Organization}"""
    out = []
    for raw in re.split(r'\s+and\s+(?![^{]*\})', s.strip()):
        if not raw.strip():
            continue
        if raw.strip().startswith('{') and raw.strip().endswith('}') and raw.count('{') == 1:
            out.append({'literal': unlatex(raw)})
            continue
        if raw.strip().lower() == 'others':
            continue
        parts = [unlatex(p) for p in re.split(r',(?![^{]*\})', raw)]
        if len(parts) >= 2:
            family, given = parts[0], parts[-1]
            n = {'family': family, **({'given': given} if given else {})}
            if len(parts) == 3:
                n['suffix'] = parts[1]
        else:
            words = parts[0].split()
            low = next((j for j, w in enumerate(words[:-1]) if w[:1].islower()), None)
            if low is not None:
                n = {'given': ' '.join(words[:low]), 'non-dropping-particle': ' '.join(w for w in words[low:-1] if w[:1].islower()), 'family': words[-1]}
                n = {k: v for k, v in n.items() if v}
            elif len(words) > 1:
                n = {'given': ' '.join(words[:-1]), 'family': words[-1]}
            else:
                n = {'literal': parts[0]}
        out.append(n)
    return out


def from_bibtex(text: str) -> list[dict]:
    out = []
    for kind, key, f in _entries(text):
        t = {k: unlatex(v) for k, v in f.items() if k not in ('author', 'editor')}
        csl = {'type': TYPES.get(kind, 'article')}
        if t.get('title'):
            csl['title'] = t['title']
        for who in ('author', 'editor'):
            if f.get(who):
                csl[who] = people(f[who])
        venue = t.get('journal') or t.get('journaltitle') or t.get('booktitle')
        if venue:
            csl['container-title'] = venue
        y = re.search(r'\d{4}', t.get('year') or t.get('date') or '')
        if y:
            parts = [int(y[0])]
            mon = (t.get('month') or '').strip().lower()[:3]
            mn = MONTHS.get(mon) or (int(mon) if mon.isdigit() and 1 <= int(mon) <= 12 else None)
            if not t.get('year') and re.match(r'\d{4}-(\d{2})', t.get('date') or ''):
                mn = int(re.match(r'\d{4}-(\d{2})', t['date'])[1])
            csl['issued'] = {'date-parts': [parts + ([mn] if mn else [])]}
        simple = {'volume': 'volume', 'number': 'issue', 'issue': 'issue', 'publisher': 'publisher', 'address': 'publisher-place',
                  'edition': 'edition', 'abstract': 'abstract', 'url': 'URL', 'isbn': 'ISBN', 'issn': 'ISSN', 'series': 'collection-title',
                  'note': 'note', 'language': 'language'}
        for b, c in simple.items():
            if t.get(b) and c not in csl:
                csl[c] = t[b]
        if t.get('organization') and not csl.get('publisher'):
            csl['publisher'] = t['organization']
        if t.get('school') or t.get('institution'):
            csl.setdefault('publisher', t.get('school') or t.get('institution'))
        if t.get('pages'):
            csl['page'] = t['pages'].replace('–', '-').replace('—', '-')
        if t.get('doi'):
            csl['DOI'] = re.sub(r'^https?://(dx\.)?doi\.org/', '', t['doi'], flags=re.I).lower()
        if (t.get('eprinttype') or t.get('archiveprefix') or '').lower() == 'arxiv' and t.get('eprint'):
            csl['number'] = f'arXiv:{t["eprint"]}'
            csl.setdefault('URL', f'https://arxiv.org/abs/{t["eprint"]}')
            csl.setdefault('publisher', 'arXiv')
            if csl['type'] == 'document':
                csl['type'] = 'article'
        if key:
            csl['citation-key'] = key
        if t.get('keywords'):
            csl['keyword'] = t['keywords']
        out.append(csl)
    return out


# ---------- RIS ----------
RIS_TYPES = {'JOUR': 'article-journal', 'JFULL': 'article-journal', 'CPAPER': 'paper-conference', 'CONF': 'paper-conference', 'BOOK': 'book',
             'EBOOK': 'book', 'CHAP': 'chapter', 'ECHAP': 'chapter', 'THES': 'thesis', 'RPRT': 'report', 'ELEC': 'webpage', 'WEB': 'webpage',
             'DATA': 'dataset', 'COMP': 'software', 'MGZN': 'article-magazine', 'NEWS': 'article-newspaper', 'UNPB': 'manuscript', 'PAT': 'patent'}


def from_ris(text: str) -> list[dict]:
    out, cur = [], None
    for line in text.splitlines():
        m = re.match(r'^([A-Z][A-Z0-9])  -\s?(.*)$', line.rstrip())
        if not m:
            continue
        tag, v = m[1], m[2].strip()
        if tag == 'TY':
            cur = {'type': RIS_TYPES.get(v, 'article'), '_': {}}
            continue
        if cur is None:
            continue
        if tag == 'ER':
            raw = cur.pop('_')
            if raw.get('sp'):
                cur['page'] = raw['sp'] + (f'-{raw["ep"]}' if raw.get('ep') else '')
            out.append(cur); cur = None
            continue
        if tag in ('AU', 'A1', 'ED', 'A3'):
            who = 'editor' if tag in ('ED', 'A3') else 'author'
            fam, _, given = v.partition(',')
            cur.setdefault(who, []).append({'family': fam.strip(), **({'given': given.strip()} if given.strip() else {})} if given or ',' in v else ({'literal': v} if ' ' not in v else {'given': v.rsplit(' ', 1)[0], 'family': v.rsplit(' ', 1)[1]}))
        elif tag in ('TI', 'T1') and v:
            cur.setdefault('title', v)
        elif tag in ('T2', 'JO', 'JF', 'BT') and v:
            cur.setdefault('container-title', v)
        elif tag in ('PY', 'Y1', 'DA') and v and 'issued' not in cur:
            d = re.match(r'(\d{4})(?:[/-](\d{1,2}))?', v)
            if d:
                cur['issued'] = {'date-parts': [[int(d[1])] + ([int(d[2])] if d[2] and 1 <= int(d[2]) <= 12 else [])]}
        elif tag == 'SP':
            cur['_']['sp'] = v
        elif tag == 'EP':
            cur['_']['ep'] = v
        elif tag == 'DO' and v:
            cur['DOI'] = re.sub(r'^https?://(dx\.)?doi\.org/', '', v, flags=re.I).lower()
        elif tag in ('VL', 'IS', 'PB', 'UR', 'AB', 'N2', 'SN', 'CY', 'LA') and v:
            c = {'VL': 'volume', 'IS': 'issue', 'PB': 'publisher', 'UR': 'URL', 'AB': 'abstract', 'N2': 'abstract', 'SN': 'ISSN', 'CY': 'publisher-place', 'LA': 'language'}[tag]
            cur.setdefault(c, v)
        elif tag == 'KW' and v:
            cur['keyword'] = f'{cur["keyword"]}, {v}' if cur.get('keyword') else v
    return out


# ---------- any of them ----------
def parse(text: str) -> tuple[str, list[dict]]:
    """(the format it was read as: bibtex, ris or csl-json; its references as CSL). Nothing read: (None, [])"""
    s = str(text or '').strip()
    if s[:1] in '[{':
        try:
            got = json.loads(s)
            got = got if isinstance(got, list) else [got]
            return 'csl-json', [{k: v for k, v in x.items() if k not in ('id', '_graph')} for x in got if isinstance(x, dict) and (x.get('title') or x.get('DOI'))]
        except ValueError:
            pass
    if re.search(r'^\s*@[A-Za-z]+\s*[{(]', s, re.M):
        return 'bibtex', [x for x in from_bibtex(s) if x.get('title') or x.get('DOI')]
    if re.search(r'^TY  - ', s, re.M):
        return 'ris', [x for x in from_ris(s) if x.get('title') or x.get('DOI')]
    return None, []
