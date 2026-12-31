"""bibcat's tools that change the library (task 60), each one undone in the app as a page's own change is: a change in the synced data,
the pages told at once. Each card says exactly what will change (before → after), from the library as it is; the call does that, from
the library as it is then.

- `update` (a field of a reference; text by exact replacement too), `file` (into or out of a collection), `tag`/`untag`, `note` (add to a
  reference's note, or replace a piece of it exactly), `make_collection`, `trash`, `restore`.

A reference or collection in a shared collection is changed there (corecat's share_put), as its page would: filed into a collection of
another bundle, a reference is copied there (or moved, unfiled and the account's own); taken out of the last shared collection it's in,
it comes back to the account's own. A collection shared to view only: nothing changed (not-allowed).

Left out: `attach_pdf` (bibcat's finder runs in the page: the reference check, OpenAlex, CVF's lists, and the PDF kept in the person's
files by the page)."""
import re
import time
import uuid

from corecat import ToolError
from corecat import views as V

from .plugin import app
from . import tools as T
from .tools import unmarked, TOUCHES, is_ko, LIST_MOST, _year, _collection_named, _item, _name, _plain, can_change, file_into, file_out, library_all, where, stepped, write

KINDS = ['article-journal', 'paper-conference', 'article', 'book', 'chapter', 'thesis', 'report', 'webpage', 'dataset', 'software',
         'article-magazine', 'article-newspaper', 'manuscript', 'patent', 'speech', 'post', 'document']
TEXT = ['title', 'title-short', 'container-title', 'container-title-short', 'collection-title', 'event-title', 'event-place', 'volume',
        'issue', 'page', 'number', 'edition', 'publisher', 'publisher-place', 'genre', 'DOI', 'URL', 'ISBN', 'ISSN', 'abstract', 'language']
PEOPLE = ['author', 'editor']
FIELDS = [*TEXT, *PEOPLE, 'year', 'type']
# (what a reference says that its check isn't of, as library.ts's UNCHECKED: another change and its check is gone, to be made again)
UNCHECKED = {'abstract', 'note', 'accessed', 'keyword', 'id', 'citation-key', 'language', 'source'}


def _lib(user) -> dict:
    return library_all(app.core, user['id'])


def _title(i) -> str:
    return str((i.get('csl') or {}).get('title') or i.get('id'))


def _put(call, value: dict, what: str, kind='item'):
    write(call.core, call.user['id'], kind, value, what)


def _changed(i: dict, now: int, **part) -> dict:
    value = {**i, **part, 'modified': now}
    for k, v in part.items():
        if v is None:
            del value[k]
    return value


def _ids(lib, args, most=LIST_MOST) -> list[dict]:
    ids = list(dict.fromkeys(str(x) for x in args.get('ids') or [] if str(x).strip()))
    if not ids:
        raise ToolError('bad-args', 'Give the ids of one or more references (bibcat_find or bibcat_list gives them).')
    if len(ids) > most:
        raise ToolError('too-big', f'At most {most} at once.')
    return [_item(lib, x) for x in ids]


def _ms() -> int:
    return int(time.time() * 1000)


def _lines(ko, head_ko, head_en, items, most=12) -> list[str]:
    out = [head_ko if ko else head_en] + [f'- {_title(i)}' for i in items[:most]]
    if len(items) > most:
        out.append(f'- … 외 {len(items) - most}개' if ko else f'- … and {len(items) - most} more')
    return out


def _refs_card(ko, head_ko, head_en, items) -> V.Card:
    """A card naming each reference, one tick each: the person keeps all, some or none (`_picked` takes the answer)"""
    head = head_ko if ko else head_en
    rows = [{'id': i['id'], 'text': _title(i), **({'aside': str(y)} if (y := _year(i.get('csl') or {})) else {})} for i in items]
    return V.Card('\n'.join(_lines(ko, head_ko, head_en, items)), V.view(V.text(head.rstrip(':')), V.checks('refs', rows), summary=head.rstrip(':')))


def _picked(call, items) -> list:
    """Those the person kept ticked on the card (all, when no card was shown: MCP, the terminal)"""
    if call.answer is None:
        return items
    keep = call.answer.ticked('refs')
    return [i for i in items if i['id'] in keep]


# ---------- update ----------
def _people(text: str) -> list[dict]:
    out = []
    for p in re.split(r'\s*;\s*|\s+and\s+', text.strip()):
        if not p:
            continue
        if ',' in p:
            family, given = (x.strip() for x in p.split(',', 1))
            out.append({'family': family, **({'given': given} if given else {})})
        elif ' ' in p:
            *given, family = p.split()
            out.append({'family': family, 'given': ' '.join(given)})
        else:
            out.append({'literal': p})
    return out


def _shown(field, csl) -> str:
    """A field as a person reads it"""
    if field in PEOPLE:
        return '; '.join(_name(n) for n in csl.get(field) or [] if isinstance(n, dict))
    if field == 'year':
        issued = csl.get('issued') if isinstance(csl.get('issued'), dict) else {}
        parts = (issued.get('date-parts') or [[]])[0] or []
        return '-'.join(str(x) for x in parts) or str(issued.get('literal') or '')
    return str(csl.get(field) or '')


def apply_field(csl: dict, field, value, old=None) -> tuple[dict, str, str]:
    """One field of a CSL record changed as update says: (the record after, the field as it was, as it will be)"""
    if field not in FIELDS:
        raise ToolError('bad-args', f'{field!r} is not a field bibcat changes: one of {", ".join(FIELDS)}.')
    value = str(value if value is not None else '')
    csl = dict(csl)
    before = _shown(field, csl)
    if old is not None:
        if field not in TEXT:
            raise ToolError('bad-args', f'old is for text fields; give {field} whole in value.')
        n = before.count(str(old)) if old else 0
        if n != 1:
            raise ToolError('bad-args', f'old is in {field} {n} times, not once: give more of the text around it' if n else f'old is not in {field} as it is: {before[:300]!r}.')
        value = before.replace(str(old), value, 1)
    value = value.strip() if field != 'abstract' else value
    if field in PEOPLE:
        people = _people(value)
        csl[field] = people
        if not people:
            del csl[field]
    elif field == 'year':
        m = re.fullmatch(r'(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?', value)
        if value and not m:
            raise ToolError('bad-args', 'year is like 2016, 2016-06 or 2016-06-27.')
        if value:
            csl['issued'] = {'date-parts': [[int(x) for x in m.groups() if x]]}
        else:
            csl.pop('issued', None)
    elif field == 'type':
        if value not in KINDS:
            raise ToolError('bad-args', f'type is one of: {", ".join(KINDS)}.')
        csl['type'] = value
    elif value:
        csl[field] = value.lower() if field == 'DOI' else value
    else:
        csl.pop(field, None)
    return csl, before, _shown(field, csl)


def update_plan(user, args) -> tuple[dict, dict, str, str]:
    """(the reference, its CSL after, the field as it was, as it will be)"""
    lib = _lib(user)
    i = _item(lib, args.get('id'))
    can_change(lib, i)
    csl, before, after = apply_field(i.get('csl') or {}, args['field'], args.get('value'), args.get('old'))
    if after == before:
        raise ToolError('bad-args', f'{args["field"]} is that already.')
    return i, csl, before, after


def _cut(s: str, most=300) -> str:
    return s if len(s) <= most else s[:most] + '…'


def _update_card(user, args, lang) -> str:
    i, _, before, after = update_plan(user, args)
    ko = is_ko(lang)
    head = f'bibcat 서재의 "{_title(i)}"에서 {args["field"]} 바꾸기:' if ko else f'Change {args["field"]} of "{_title(i)}" in your bibcat library:'
    empty = '(없음)' if ko else '(none)'
    return f'{head}\n- {_cut(before) or empty}\n→ {_cut(after) or empty}'


@app.tool('update', "Change one field of a reference in the bibcat library: give the whole new value, or old (text in it to replace, exactly once) and value; an empty value takes the field away. Gives the field as it was and as it is. (고치기)",
          params={'id': {'type': 'string', 'description': "The reference's id"},
                  'field': {'type': 'string', 'enum': FIELDS, 'description': 'The field: year is like 2016 or 2016-06-27; author and editor are "Family, Given; Family, Given"'},
                  'value': {'type': 'string', 'description': 'The new value (or, with old, what old becomes)'},
                  'old': {'type': 'string', 'description': 'Text now in the field to replace with value, once (a text field only)'}},
          optional=('old',), kind='change', touches=TOUCHES, card=_update_card, step=True, label={'en': 'Change a field', 'ko': '항목 고치기'})
@stepped({'en': 'Change a reference', 'ko': '참고문헌 고치기'})
def update(call):
    i, csl, before, after = update_plan(call.user, call.args)
    value = _changed(i, _ms(), csl=csl)
    if call.args['field'] not in UNCHECKED:
        value.pop('checked', None)
    _put(call, value, 'update')
    return {'id': i['id'], 'field': call.args['field'], 'before': before, 'after': after}


# ---------- edit: many fields of many references, one card, one step ----------
EDIT_MOST = 500
LABELS = {'title': ('Title', '제목'), 'title-short': ('Short title', '짧은 제목'), 'container-title': ('Venue', '학회·저널'),
          'container-title-short': ('Short venue', '짧은 학회·저널'), 'collection-title': ('Series', '시리즈'), 'event-title': ('Event', '행사'),
          'event-place': ('Event place', '행사 장소'), 'volume': ('Volume', '권'), 'issue': ('Issue', '호'), 'page': ('Pages', '쪽'),
          'number': ('Number', '번호'), 'edition': ('Edition', '판'), 'publisher': ('Publisher', '출판사'), 'publisher-place': ('Publisher place', '출판 장소'),
          'genre': ('Genre', '종류 설명'), 'DOI': ('DOI', 'DOI'), 'URL': ('URL', 'URL'), 'ISBN': ('ISBN', 'ISBN'), 'ISSN': ('ISSN', 'ISSN'),
          'abstract': ('Abstract', '초록'), 'language': ('Language', '언어'), 'author': ('Authors', '저자'), 'editor': ('Editors', '편집자'),
          'year': ('Year', '연도'), 'type': ('Type', '유형')}


def field_label(field, ko) -> str:
    return LABELS.get(field, (field, field))[1 if ko else 0]


def edit_plan(user, args) -> list[dict]:
    """Each change, in order, from the library as it is: {n, item, field, before, after}; a reference's changes one after another, each
    on what the one before it made. One that changes nothing is left out; one that can't be done stops it all, said by its number"""
    changes = edit_changes(args)
    if not changes:
        raise ToolError('bad-args', 'Give changes, one a line: "id | field | value" (bibcat_find or bibcat_list gives the ids).')
    if len(changes) > EDIT_MOST:
        raise ToolError('too-big', f'At most {EDIT_MOST} changes at once: give the rest in another call.')
    lib, now, out, seen = _lib(user), {}, [], set()
    for n, c in enumerate(changes):
        if not c.get('id') or not c.get('field'):
            raise ToolError('bad-args', f'Change {n + 1}: write it "id | field | value".')
        try:
            i = _item(lib, str(c['id']))
            if i['id'] not in now:
                can_change(lib, i)
                now[i['id']] = dict(i.get('csl') or {})
            if (i['id'], c['field']) in seen:
                raise ToolError('bad-args', f'{c["field"]} of this reference is in the changes twice: give it once.')
            seen.add((i['id'], c['field']))
            csl, before, after = apply_field(now[i['id']], c['field'], c['value'])
        except ToolError as e:
            raise ToolError(e.code, f'Change {n + 1} ({c.get("field")} of {c.get("id")}): {e.message}') from None
        if after != before:
            now[i['id']] = csl
            out.append({'n': n, 'item': i, 'field': c['field'], 'value': c['value'], 'before': before, 'after': after})
    if not out:
        raise ToolError('bad-args', 'Every field is that already: nothing to change.')
    return out


def edit_changes(args) -> list[dict]:
    """The changes as lines, "id | field | value" (the value is the rest of the line: it may hold " | " too; empty takes the field away)"""
    out = []
    for line in args.get('changes') or []:
        parts = [x.strip() for x in str(line).split('|', 2)]
        out.append({'id': parts[0], 'field': parts[1] if len(parts) > 1 else '', 'value': parts[2] if len(parts) > 2 else ''})
    return out


def _changes_view(plan, ko, head, key='field', label=None, on=None):
    """One changes block (corecat 1.13): a row a reference, a column a field, each change was → now with its own tick"""
    empty = '(없음)' if ko else '(none)'
    keys = list(dict.fromkeys(x[key] for x in plan))
    if len(keys) > 12:
        raise ToolError('too-big', f'{len(keys)} different fields: at most 12 at once. Give the rest in another call.')
    rows, by = [], {}
    for x in plan:
        by.setdefault(x['item']['id'], []).append(x)
    for iid, xs in by.items():
        y = _year(xs[0]['item'].get('csl') or {})
        rows.append({'id': iid, 'title': _title(xs[0]['item']), **({'aside': str(y)} if y else {}),
                     'cells': {x[key]: (_cut(x['before'], 120) or empty, _cut(x['after'], 120) or empty) for x in xs},
                     **({'on': [x[key] for x in xs if on(x)]} if on else {})})
    fields = [{'key': k, 'label': {'en': field_label(k, False), 'ko': field_label(k, True)} if label is None else label(k)} for k in keys]
    return V.view(V.changes('changes', fields, rows, lang='ko' if ko else 'en'), summary=head.rstrip(':'))


def _edit_card(user, args, lang):
    plan, ko = edit_plan(user, args), is_ko(lang)
    empty = '(없음)' if ko else '(none)'
    refs = len({x['item']['id'] for x in plan})
    head = f'bibcat 서재의 참고문헌 {refs}개에서 {len(plan)}곳 고치기:' if ko else f'Change {len(plan)} field{"s" * (len(plan) != 1)} of {refs} reference{"s" * (refs != 1)} in your bibcat library:'
    lines = [head] + [f'- {_title(x["item"])} · {field_label(x["field"], ko)}: {_cut(x["before"], 120) or empty} → {_cut(x["after"], 120) or empty}' for x in plan[:12]]
    lines += [f'- … 외 {len(plan) - 12}곳' if ko else f'- … and {len(plan) - 12} more'] if len(plan) > 12 else []
    return V.Card('\n'.join(lines), _changes_view(plan, ko, head), marks=list(dict.fromkeys(x['item']['id'] for x in plan)))


@app.tool('edit', "Change many fields of many references in the bibcat library at once, shown as one card (a box for each change) and "
          "undone as one step: for fixing or filling the same field across references, or several fields of one. Each change is as "
          "bibcat_update's, with the whole new value; an empty value takes the field away. "
          "Gives each field as it was and as it is. (여러 개 고치기, 한꺼번에 고치기)",
          params={'changes': {'type': 'array', 'items': {'type': 'string'}, 'description': f'The changes, one a line, at most {EDIT_MOST}: "id | field | value", '
                              'field one of: ' + ', '.join(FIELDS) + '; year is like 2016 or 2016-06-27; author and editor are "Family, Given; Family, Given"'}},
          kind='change', touches=TOUCHES, card=_edit_card, limit=120, step=True, label={'en': 'Change references', 'ko': '참고문헌 고치기'})
@stepped({'en': 'Change references', 'ko': '참고문헌 고치기'})
def edit(call):
    plan = edit_plan(call.user, call.args)
    if call.answer is not None:
        plan = [x for x in plan if x['field'] in call.answer.fields('changes', x['item']['id'])]
    by, ms = {}, _ms()
    for x in plan:
        by.setdefault(x['item']['id'], []).append(x)
    done = []
    for iid, xs in by.items():
        i = xs[0]['item']
        csl = dict(i.get('csl') or {})
        for x in xs:  # (again, on what the ones ticked before it made)
            csl, before, after = apply_field(csl, x['field'], x['value'])
            done.append({'id': iid, 'field': x['field'], 'before': before, 'after': after})
        value = _changed(i, ms, csl=csl)
        if any(x['field'] not in UNCHECKED for x in xs):
            value.pop('checked', None)
        _put(call, value, 'edit')
    return {'changed': done, 'references': len(by)}


# ---------- fill: from the DOI or arXiv number, as registered ----------
FILL_MOST = 20
FILL_FIELDS = (*((k, en, kr) for k, en, kr in T.SAME_FIELDS), ('abstract', 'Abstract', '초록'))


def _ident(i, said=None):
    """What a reference is registered by: the identifier given, else its DOI, else its arXiv number"""
    if said:
        return T.identify(said)
    csl = i.get('csl') or {}
    for x in (csl.get('DOI'), csl.get('number'), csl.get('URL')):
        got = T.identify(str(x or '')) if x else None
        if got:
            return got
    return None


def fill_plan(user, args) -> tuple[list[dict], list[dict]]:
    """(each field that can be taken from the registry: {id, item, field, was, now, on}, those left as they are and why). A field the
    reference lacks: ticked; one it has otherwise: offered, not ticked (unless overwrite)"""
    from concurrent.futures import ThreadPoolExecutor
    lib = _lib(user)
    items = _ids(lib, args, FILL_MOST)
    said = str(args.get('from') or '').strip()
    if said and len(items) != 1:
        raise ToolError('bad-args', 'from is for one reference: give one id with it.')
    if said and not T.identify(said):
        raise ToolError('bad-args', f'{said!r} is not a DOI or an arXiv number.')
    for i in items:
        can_change(lib, i)
    idents = [_ident(i, said) for i in items]
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lambda x: T.looked_up(*x) if x else None, idents))
    rows, left = [], []
    for i, ident, got in zip(items, idents, found):
        if not ident:
            left.append({'id': i['id'], 'title': _title(i), 'why': 'no DOI or arXiv number: give one with from'})
            continue
        if not got:
            left.append({'id': i['id'], 'title': _title(i), 'why': f'{ident[1]} is not registered (Crossref, DataCite)'})
            continue
        csl, n = i.get('csl') or {}, 0
        for k, en, kr in FILL_FIELDS:
            was, now = T._shown(k, csl.get(k)), T._shown(k, got.get(k))
            if not now or was.casefold() == now.casefold():
                continue
            rows.append({'id': f'{i["id"]}:{k}', 'item': i, 'field': k, 'label': (en, kr), 'value': got[k], 'was': was, 'now': now,
                         'on': not was or bool(args.get('overwrite'))})
            n += 1
        if not n:
            left.append({'id': i['id'], 'title': _title(i), 'why': 'already as registered'})
    return rows, left


def _fill_card(user, args, lang):
    rows, left = fill_plan(user, args)
    ko = is_ko(lang)
    if not rows:
        raise ToolError('bad-args', 'Nothing to fill: ' + '; '.join(f'{x["title"]}: {x["why"]}' for x in left))
    empty = '(없음)' if ko else '(none)'
    refs = len({r['item']['id'] for r in rows})
    head = (f'bibcat 서재의 참고문헌 {refs}개를 DOI·arXiv 등록 정보로 채우기 (빈 칸은 체크됨, 다른 값은 골라서):' if ko else
            f'Fill {refs} reference{"s" * (refs != 1)} in your bibcat library from their DOI or arXiv record (empty fields ticked; tick others to overwrite):')
    lines = [head] + [f'- [{"x" if r["on"] else " "}] {_title(r["item"])} · {r["label"][1 if ko else 0]}: {_cut(r["was"], 120) or empty} → {_cut(r["now"], 120)}' for r in rows[:12]]
    lines += [f'- … 외 {len(rows) - 12}곳' if ko else f'- … and {len(rows) - 12} more'] if len(rows) > 12 else []
    lines += [(f'그대로: {x["title"]} ({x["why"]})' if ko else f'Left: {x["title"]} ({x["why"]})') for x in left]
    labels = {r['field']: {'en': r['label'][0], 'ko': r['label'][1]} for r in rows}
    plan = [{**r, 'before': r['was'], 'after': r['now']} for r in rows]
    view = _changes_view(plan, ko, head.split(' (')[0] + ':', label=labels.get, on=lambda r: r['on'])
    return V.Card('\n'.join(lines), view, marks=list(dict.fromkeys(r['item']['id'] for r in rows)))


@app.tool('fill', "Fill references of the bibcat library from their DOI or arXiv number, as Crossref or DataCite has them registered: "
          "shown as one card, a box for each field (those empty ticked, those that differ offered to overwrite), and done as one step. "
          "A reference with neither: give one with from. Gives what changed and what was left as it is. (정보 채우기, DOI로 채우기)",
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {FILL_MOST})"},
                  'from': {'type': 'string', 'description': 'A DOI or arXiv number to fill from (with one id only)'},
                  'overwrite': {'type': 'boolean', 'description': 'Tick the fields that differ too, not only the empty ones'}},
          optional=('from', 'overwrite'), kind='change', touches=TOUCHES, card=_fill_card, limit=30, step=True, label={'en': 'Fill in from DOI', 'ko': 'DOI로 채우기'})
@stepped({'en': 'Fill references', 'ko': '참고문헌 채우기'})
def fill(call):
    rows, left = fill_plan(call.user, call.args)
    keep = {r['id'] for r in rows if (r['field'] in call.answer.fields('changes', r['item']['id']) if call.answer is not None else r['on'])}
    by, ms = {}, _ms()
    for r in rows:
        if r['id'] in keep:
            by.setdefault(r['item']['id'], []).append(r)
    done = []
    for iid, rs in by.items():
        csl = {**(rs[0]['item'].get('csl') or {}), **{r['field']: r['value'] for r in rs}}
        value = _changed(rs[0]['item'], ms, csl=csl)
        if any(r['field'] not in UNCHECKED for r in rs):
            value.pop('checked', None)
        _put(call, value, 'fill')
        done += [{'id': iid, 'field': r['field'], 'before': r['was'], 'after': r['now']} for r in rs]
    return {'changed': done, 'left': [{'id': x['id'], 'why': x['why']} for x in left]}


# ---------- merge: references there twice made one, as Tidy up does ----------
MERGE_MOST = 100


def merge_plan(user, args) -> list[dict]:
    """Each group, from lines "keep: id, id" (the one kept first): {keep, gone: [...]}. One kept takes what those going have that it lacks:
    fields it has empty, tags, collections, PDFs, notes; those going go to the trash. Within one bundle only (the account's own, or one
    shared collection's), as Tidy up: a shared one and the account's own copy are two on purpose"""
    lib, out, seen = _lib(user), [], set()
    lines = [str(x) for x in args.get('groups') or [] if str(x).strip()]
    if not lines:
        raise ToolError('bad-args', 'Give groups, one a line: "keep: id, id" (bibcat_duplicates gives them).')
    for n, line in enumerate(lines):
        head, _, rest = line.partition(':')
        ids = [head.strip(), *(x.strip() for x in rest.split(',') if x.strip())]
        if len(ids) < 2:
            raise ToolError('bad-args', f'Group {n + 1}: write it "keep: id, id", the one kept first.')
        if seen & set(ids) or len(set(ids)) < len(ids):
            raise ToolError('bad-args', f'Group {n + 1}: a reference is in more than one group, or twice in one.')
        seen |= set(ids)
        items = [_item(lib, x, trashed_too=False) for x in ids]
        if len({i.get('share') or '' for i in items}) > 1:
            raise ToolError('bad-args', f'Group {n + 1}: one in a shared collection and one of your own are kept apart on purpose: merge within one only.')
        can_change(lib, *items)
        out.append({'keep': items[0], 'gone': items[1:]})
    if sum(len(g['gone']) for g in out) > MERGE_MOST:
        raise ToolError('too-big', f'At most {MERGE_MOST} to go at once.')
    return out


def merged(keep: dict, rest: list[dict], ms: int) -> dict:
    """The one kept, with what the rest have that it lacks (the page's merge)"""
    csl = dict(keep.get('csl') or {})
    for o in rest:
        for f, v in (o.get('csl') or {}).items():
            if csl.get(f) in (None, '') and v not in (None, ''):
                csl[f] = v
    uniq = lambda xs: list(dict.fromkeys(xs))
    files, hashes = [], set()
    for f in [*(keep.get('files') or []), *(f for o in rest for f in o.get('files') or [])]:
        if isinstance(f, dict) and f.get('hash') not in hashes:
            hashes.add(f.get('hash')); files.append(f)
    value = _changed(keep, ms, csl=csl, tags=uniq([*(keep.get('tags') or []), *(t for o in rest for t in o.get('tags') or [])]),
                     collections=uniq([*(keep.get('collections') or []), *(c for o in rest for c in o.get('collections') or [])]), files=files,
                     note='\n\n'.join(x for x in [keep.get('note') or '', *(o.get('note') or '' for o in rest)] if x))
    if csl != (keep.get('csl') or {}):
        value.pop('checked', None)
    return value


def _merge_card(user, args, lang):
    groups, ko = merge_plan(user, args), is_ko(lang)
    gone = sum(len(g['gone']) for g in groups)
    head = (f'bibcat 서재에서 두 번 들어간 참고문헌 {len(groups)}묶음 합치기: 남는 것이 나머지의 정보·태그·컬렉션·PDF·메모를 받고, 체크한 {gone}개는 휴지통으로:' if ko else
            f'Merge {len(groups)} group{"s" * (len(groups) != 1)} of references there twice in your bibcat library: the one kept takes what the others have that it lacks (fields, tags, collections, PDFs, notes), and the {gone} ticked go to the trash:')
    rows = [{'id': o['id'], 'text': _title(o), 'detail': (f'→ "{_title(g["keep"])}"에 합쳐짐' if ko else f'→ merged into "{_title(g["keep"])}"'),
             **({'aside': str(y)} if (y := _year(o.get('csl') or {})) else {})} for g in groups for o in g['gone']]
    lines = [head] + [f'- {_title(g["keep"])} ← ' + ', '.join(_title(o) for o in g['gone']) for g in groups[:12]]
    lines += [f'- … 외 {len(groups) - 12}묶음' if ko else f'- … and {len(groups) - 12} more groups'] if len(groups) > 12 else []
    return V.Card('\n'.join(lines), V.view(V.text(head.split(':')[0]), V.checks('gone', rows), summary=head.split(':')[0]))


@app.tool('merge', "Merge references there more than once in the bibcat library, as Tidy up does: in each group the one kept takes what the "
          "others have that it lacks (fields it has empty, tags, collections, PDFs, notes), and the others go to the trash (they can be restored). "
          "Shown as one card, a box for each going; done as one step. Read the groups with bibcat_duplicates first; keep the one with the most "
          "(its DOI, venue, PDF). (중복 합치기)",
          params={'groups': {'type': 'array', 'items': {'type': 'string'}, 'description': 'One group a line: "keep: id, id" (the id kept, then those merged into it)'}},
          kind='change', touches=TOUCHES, card=_merge_card, limit=60, step=True, label={'en': 'Merge duplicates', 'ko': '중복 합치기'})
@stepped({'en': 'Merge references there twice', 'ko': '중복 참고문헌 합치기'})
def merge(call):
    groups, ms = merge_plan(call.user, call.args), _ms()
    keep = call.answer.ticked('gone') if call.answer is not None else None
    done = []
    for g in groups:
        rest = [o for o in g['gone'] if keep is None or o['id'] in keep]
        if not rest:
            continue
        _put(call, merged(g['keep'], rest, ms), 'merge')
        for o in rest:
            _put(call, _changed(o, ms, trashed=ms), 'merge')
        done.append({'kept': g['keep']['id'], 'trashed': [o['id'] for o in rest]})
    return {'merged': done}


# ---------- filing and tags ----------
def _file_plan(user, args):
    lib = _lib(user)
    out = bool(args.get('out'))
    if out and not args.get('collection'):  # (out of every collection: unfiled, as dropped on "Unfiled")
        todo = [i for i in _ids(lib, args) if i.get('collections')]
        can_change(lib, *todo)
        return todo, None, True, todo
    try:
        c = _collection_named(lib, args.get('collection'))
    except ToolError as e:  # (none of that name: made with them in it, in one call)
        raise ToolError(e.code, e.message + f' To make it with these in it at once: bibcat_make_collection with name {args.get("collection")!r} and these ids.') from None
    items = _ids(lib, args)
    todo = [i for i in items if (c['id'] in (i.get('collections') or [])) == out]
    can_change(lib, c, *(todo if out else [i for i in todo if i.get('share') == c.get('share')]))
    return items, c, out, todo


def _file_card(user, args, lang):
    items, c, out, todo = _file_plan(user, args)
    ko = is_ko(lang)
    if not todo:
        return '바꿀 것 없음' if ko else 'Nothing to change'
    if c is None:
        return _refs_card(ko, f'{len(todo)}개를 모든 컬렉션에서 빼기 (서재에는 남음):', f'Take {len(todo)} out of every collection (they stay in the library, unfiled):', todo)
    return _refs_card(ko, f'{where(None, c, True)} 컬렉션에서 {len(todo)}개 빼기 (서재에는 남음):' if out else f'{where(None, c, True)} 컬렉션에 {len(todo)}개 넣기:',
                           f'Take {len(todo)} out of the collection {where(None, c)} (they stay in the library):' if out else f'Put {len(todo)} in the collection {where(None, c)}:', todo)


@app.tool('file', 'Put references in a collection of the bibcat library, or take them out of it (out: true; they stay in the library); gives those changed. (컬렉션에 넣기, 빼기, 옮기기)',
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {LIST_MOST})"},
                  'collection': {'type': 'string', 'description': "The collection's name, path (\"A/B\") or id; with out and no collection: out of every one (unfiled)"},
                  'out': {'type': 'boolean', 'description': 'Take them out of it instead'}},
          optional=('out', 'collection'), kind='change', touches=TOUCHES, card=_file_card, step=True, label={'en': 'Put in a collection', 'ko': '컬렉션에 넣기'})
@stepped({'en': 'File into or out of a collection', 'ko': '컬렉션에 넣기·빼기'})
def file(call):
    _, c, out, todo = _file_plan(call.user, call.args)
    todo, now, done = _picked(call, todo), _ms(), []
    if c is None:
        lib = _lib(call.user)
        for i in todo:
            cur, how = i, None
            for cid in list(i.get('collections') or []):
                got = file_out(call.core, call.user['id'], cur, lib['collections'].get(cid) or {'id': cid}, now)
                if not got:
                    continue
                how = got
                cur = {**unmarked(cur), 'collections': []} if how == 'back in your own library' else {**cur, 'collections': [x for x in cur['collections'] if x != cid]}
            done.append({'id': i['id'], 'title': _title(i), **({'how': how} if how not in ('filed', 'taken out') else {})})
        return {'changed': done, 'out': True, 'unfiled': True}
    for i in todo:
        how = (file_out if out else file_into)(call.core, call.user['id'], i, c, now)
        done.append({'id': i['id'], 'title': _title(i), **({'how': how} if how not in ('filed', 'taken out') else {})})
    return {'changed': done, 'collection': c.get('name'), 'out' if out else 'into': True}


def _tags(args) -> list[str]:
    tags = list(dict.fromkeys(str(t).strip() for t in args.get('tags') or [] if str(t).strip()))
    if not tags:
        raise ToolError('bad-args', 'Give one or more tags.')
    return tags


def _tag_plan(user, args, off):
    lib, tags = _lib(user), _tags(args)
    items = _ids(lib, args)
    can_change(lib, *items)
    if off:
        tags = [t for t in tags if any(t in (i.get('tags') or []) for i in items)]
        return tags, [i for i in items if set(tags) & set(i.get('tags') or [])]
    return tags, [i for i in items if not set(tags) <= set(i.get('tags') or [])]


def _tag_card(off):
    def card(user, args, lang):
        tags, todo = _tag_plan(user, args, off)
        ko, shown = is_ko(lang), ', '.join(f'#{t}' for t in tags)
        if not todo:
            return '바꿀 것 없음' if ko else 'Nothing to change'
        return _refs_card(ko, f'{len(todo)}개에서 태그 {shown} 떼기:' if off else f'{len(todo)}개에 태그 {shown} 달기:',
                               f'Take the tags {shown} off {len(todo)}:' if off else f'Tag {len(todo)} with {shown}:', todo)
    return card


def _tagged(call, off):
    tags, todo = _tag_plan(call.user, call.args, off)
    todo, now = _picked(call, todo), _ms()
    for i in todo:
        had = list(i.get('tags') or [])
        _put(call, _changed(i, now, tags=[t for t in had if t not in tags] if off else [*had, *(t for t in tags if t not in had)]), 'untag' if off else 'tag')
    return {'changed': [{'id': i['id'], 'title': _title(i)} for i in todo], 'tags': tags}


TAG_PARAMS = {'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {LIST_MOST})"},
              'tags': {'type': 'array', 'items': {'type': 'string'}, 'description': 'The tags'}}


@app.tool('tag', 'Tag references of the bibcat library; gives those changed. (태그 달기)', params=TAG_PARAMS, kind='light', touches=TOUCHES, card=_tag_card(False), step=True, label={'en': 'Add tags', 'ko': '태그 달기'})
@stepped({'en': 'Tag references', 'ko': '태그 달기'})
def tag(call):
    return _tagged(call, False)


@app.tool('untag', 'Take tags off references of the bibcat library; gives those changed. (태그 떼기)', params=TAG_PARAMS, kind='light', touches=TOUCHES, card=_tag_card(True), step=True, label={'en': 'Remove tags', 'ko': '태그 떼기'})
@stepped({'en': 'Take tags off', 'ko': '태그 떼기'})
def untag(call):
    return _tagged(call, True)


# ---------- a tag everywhere: renamed, or taken off every reference (the sidebar's Rename and Delete tag) ----------
def _retag_plan(user, args):
    lib = _lib(user)
    name, to = str(args.get('tag') or '').strip(), str(args.get('to') or '').strip()
    if not name:
        raise ToolError('bad-args', 'Give the tag.')
    items = [i for i in lib['items'].values() if isinstance(i, dict) and i.get('id') and any(_plain(t) == _plain(name) for t in i.get('tags') or [])]
    if not items:
        raise ToolError('not-found', f'No reference has the tag {name!r}.')
    if to == name:
        raise ToolError('bad-args', 'It is named that already.')
    can_change(lib, *items)
    return name, to, items


def _retag_card(user, args, lang):
    name, to, items = _retag_plan(user, args)
    ko = is_ko(lang)
    if to:
        return _refs_card(ko, f'태그 "{name}"을(를) "{to}"(으)로 바꾸기 ({len(items)}개):', f'Rename the tag "{name}" to "{to}" on {len(items)} reference{"s" * (len(items) != 1)}:', items)
    return _refs_card(ko, f'태그 "{name}"을(를) {len(items)}개에서 떼기 (태그가 사라짐):', f'Delete the tag "{name}": taken off {len(items)} reference{"s" * (len(items) != 1)}:', items)


@app.tool('retag', 'Rename a tag on every reference of the bibcat library that has it, or delete it (no to: taken off them all), as the sidebar does; one step. (태그 이름 바꾸기, 태그 지우기)',
          params={'tag': {'type': 'string', 'description': 'The tag'}, 'to': {'type': 'string', 'description': 'Its new name; not said: the tag is deleted'}},
          optional=('to',), kind='change', touches=TOUCHES, card=_retag_card, step=True, label={'en': 'Rename a tag', 'ko': '태그 이름 바꾸기'})
@stepped({'en': 'Rename or delete a tag', 'ko': '태그 바꾸기·지우기'})
def retag(call):
    name, to, items = _retag_plan(call.user, call.args)
    todo, now = _picked(call, items), _ms()
    for i in todo:
        tags = [to if _plain(t) == _plain(name) else t for t in i.get('tags') or []]
        tags = list(dict.fromkeys(t for t in tags if t))
        _put(call, _changed(i, now, tags=tags), 'retag')
    return {'changed': [{'id': i['id'], 'title': _title(i)} for i in todo], 'tag': name, 'to': to or None}


# ---------- erase: out of the trash for good (can't be undone) ----------
def _erase_plan(user, args):
    lib = _lib(user)
    if args.get('all_trash'):
        items = [i for i in lib['items'].values() if isinstance(i, dict) and i.get('id') and i.get('trashed')]
    else:
        items = _ids(lib, args)
        if any(not i.get('trashed') for i in items):
            raise ToolError('bad-args', 'Only references in the trash are erased: move them to the trash first (bibcat_trash).')
    if not items:
        raise ToolError('not-found', 'The trash is empty.')
    can_change(lib, *items)
    return items


def _erase_card(user, args, lang):
    items, ko = _erase_plan(user, args), is_ko(lang)
    return _refs_card(ko, f'휴지통에서 {len(items)}개를 완전히 지우기 (되돌릴 수 없음; 첨부한 PDF 파일은 내 파일에 남음):',
                      f'Erase {len(items)} from the trash for good (this can\'t be undone; attached PDF files stay in your files):', items)


@app.tool('erase', "Erase references in the bibcat library's trash for good, or empty the whole trash (all_trash): they can't be restored. Their PDF files stay in the person's files. (완전히 지우기, 휴지통 비우기)",
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"Ids of references in the trash (at most {LIST_MOST})"},
                  'all_trash': {'type': 'boolean', 'description': 'Empty the whole trash'}},
          optional=('ids', 'all_trash'), kind='lasting', touches=TOUCHES, card=_erase_card, label={'en': 'Erase for good', 'ko': '완전히 지우기'})
def erase(call):
    todo = _picked(call, _erase_plan(call.user, call.args))
    for i in todo:
        write(call.core, call.user['id'], 'item', i, 'erase', gone=True)
    return {'erased': [{'id': i['id'], 'title': _title(i)} for i in todo]}


# ---------- detach: a PDF taken off a reference (the file stays in the person's files) ----------
def _detach_plan(user, args):
    lib = _lib(user)
    i = _item(lib, args.get('id'))
    can_change(lib, i)
    files = [f for f in i.get('files') or [] if isinstance(f, dict)]
    said = str(args.get('file') or '').strip()
    gone = [f for f in files if not said or said in (f.get('name'), f.get('hash'))]
    if not files:
        raise ToolError('not-found', 'It has no attached file.')
    if not gone:
        raise ToolError('not-found', f'No attached file is named {said!r}: its files are ' + ', '.join(repr(str(f.get('name'))) for f in files) + '.')
    return i, gone


def _detach_card(user, args, lang):
    i, gone = _detach_plan(user, args)
    ko = is_ko(lang)
    names = ', '.join(str(f.get('name') or f.get('hash', '')[:8]) for f in gone)
    return (f'"{_title(i)}"에서 첨부 {names} 떼기 (파일은 내 파일에 남음)' if ko else f'Detach {names} from "{_title(i)}" (the file stays in your files)')


@app.tool('detach', "Detach a PDF (or every file, if none is named) from a reference of the bibcat library; the file itself stays in the person's files. (첨부 떼기)",
          params={'id': {'type': 'string', 'description': "The reference's id"}, 'file': {'type': 'string', 'description': "The file's name, as bibcat_get gives it; not said: all its files"}},
          optional=('file',), kind='change', touches=TOUCHES, card=_detach_card, step=True, label={'en': 'Detach a file', 'ko': '첨부 떼기'})
@stepped({'en': 'Detach a file', 'ko': '첨부 떼기'})
def detach(call):
    i, gone = _detach_plan(call.user, call.args)
    left = [f for f in i.get('files') or [] if f not in gone]
    _put(call, _changed(i, _ms(), files=left), 'detach')
    return {'id': i['id'], 'detached': [f.get('name') for f in gone], 'left': [f.get('name') for f in left]}


# ---------- attach: a file of the person's (My files) attached to a reference, as "Attach from My files" does ----------
def file_node(call, said: str, type: str = 'application/pdf') -> dict:
    """A file of the person's, by its id (a file part's, as askcat's window attaches it) or by its name in My files: its node"""
    said = str(said or '').strip()
    if not said:
        raise ToolError('bad-args', 'Give the file: its id, or its name in your files.')
    if call.store is None:
        raise ToolError('not-allowed', 'This server keeps no files.')
    try:
        n = call.store.node(said)
        if n and n['kind'] == 'file' and call.store.may(call.who, n, 'look') and not call.store.in_trash(n):
            return dict(n)
    except Exception:
        pass
    found = [x for x in call.store.find(call.who, said, type, limit=10) if x.get('kind') == 'file']
    if not found:
        raise ToolError('not-found', f'No file in your files is named like {said!r}.')
    exact = [x for x in found if str(x.get('name')).lower() == said.lower()]
    if len(exact) == 1 or len(found) == 1:
        return dict(call.store.node((exact or found)[0]['id']))
    raise ToolError('bad-args', 'Several files are named like that: ' + '; '.join('/'.join(str(c.get('name')) for c in x.get('path') or []) + '/' + str(x.get('name')) for x in found[:8]) + '. Give its whole name.')


def _attach_plan(call):
    lib = _lib(call.user)
    i = _item(lib, call.args.get('id'))
    can_change(lib, i)
    n = file_node(call, call.args.get('file'))
    try:
        o = call.store.object_of(call.who, n['id']) if call.store.may(call.who, n) else None
    except Exception:
        o = None
    if o is not None and o['locked']:
        raise ToolError('not-allowed', "It's locked (in a vault): bibcat can't read what's in it.")
    if any(f.get('node') == n['id'] or (o and f.get('hash') == o['sha256']) for f in i.get('files') or [] if isinstance(f, dict)):
        raise ToolError('bad-args', 'It is attached to it already.')
    return i, n, o


def _attach_card(user, args, lang):
    from types import SimpleNamespace
    from corecat.storage.store import Who
    call = SimpleNamespace(user=user, args=args, store=getattr(app.core, 'store', None), who=Who(user, 'bibcat', picks=True))
    i, n, _ = _attach_plan(call)
    return (f'"{_title(i)}"에 내 파일의 {n["name"]} 첨부하기' if is_ko(lang) else f'Attach {n["name"]} from your files to "{_title(i)}"')


@app.tool('attach', "Attach a file of the person's (a PDF in their files: by its id, as an attached file part has it, or by its name) to a reference "
          "of the bibcat library, as \"Attach from My files\" does; one step. (첨부)",
          params={'id': {'type': 'string', 'description': "The reference's id"}, 'file': {'type': 'string', 'description': "The file's id, or its name in the person's files"}},
          kind='change', touches=TOUCHES, card=_attach_card, step=True, label={'en': 'Attach a file', 'ko': '파일 첨부'})
@stepped({'en': 'Attach a file', 'ko': '파일 첨부'})
def attach(call):
    i, n, o = _attach_plan(call)
    if o is None:  # (the person's own, not yet bibcat's to read: as picking it in the page grants)
        call.store.pick(call.who, n['id'])
        o = call.store.object_of(call.who, n['id'])
    _put(call, _changed(i, _ms(), files=[*(i.get('files') or []), {'hash': o['sha256'], 'name': n['name'], 'size': o['size'], 'node': n['id']}]), 'attach')
    try:
        call.store.use(call.who, n['id'], i['id'], _title(i))
    except Exception:
        pass  # (where it's used is said for My files' sake; attached all the same)
    return {'id': i['id'], 'attached': n['name']}


# ---------- the note ----------
NOTE_MOST = 100_000


def note_plan(user, args) -> tuple[dict, str, str]:
    lib = _lib(user)
    i = _item(lib, args.get('id'))
    can_change(lib, i)
    before, text, old = str(i.get('note') or ''), str(args.get('text') or ''), args.get('old')
    if old is not None:
        n = before.count(str(old)) if old else 0
        if n != 1:
            raise ToolError('bad-args', f'old is in the note {n} times, not once: give more of the text around it.' if n else 'old is not in the note as it is: read it with bibcat_notes.')
        after = before.replace(str(old), text, 1)
    else:
        if not text.strip():
            raise ToolError('bad-args', 'Give the text to add (or old and text, to replace a piece of the note).')
        after = f'{before.rstrip()}\n\n{text.strip()}' if before.strip() else text.strip()
    if len(after) > NOTE_MOST:
        raise ToolError('too-big', f'A note has at most {NOTE_MOST} characters.')
    if after == before:
        raise ToolError('bad-args', 'The note is that already.')
    return i, before, after


def _note_card(user, args, lang) -> str:
    i, before, after = note_plan(user, args)
    ko, empty = is_ko(lang), '(없음)' if is_ko(lang) else '(none)'
    if args.get('old') is not None:
        return (f'bibcat 서재의 "{_title(i)}" 노트 고치기:' if ko else f'Edit the note of "{_title(i)}" in your bibcat library:') + f'\n- {_cut(str(args["old"]))}\n→ {_cut(str(args.get("text") or "")) or empty}'
    return (f'bibcat 서재의 "{_title(i)}" 노트에 더하기:' if ko else f'Add to the note of "{_title(i)}" in your bibcat library:') + f'\n+ {_cut(str(args["text"]).strip(), 600)}'


# (adding to a note is done at once; replacing what the person wrote asks first, though it can be undone: their own words are rewritten)
_rewrites = lambda user, args: args.get('old') is not None


@app.tool('note', "Add to a reference's note in the bibcat library (after what's there), or replace a piece of it: old (exactly once in it) becomes text. Gives the note as it is. (노트, 메모)",
          params={'id': {'type': 'string', 'description': "The reference's id"},
                  'text': {'type': 'string', 'description': 'The text to add (or, with old, what old becomes; empty to take old away)'},
                  'old': {'type': 'string', 'description': 'Text now in the note to replace, once'}},
          optional=('old',), kind='light', asks=_rewrites, touches=TOUCHES, card=_note_card, step=True, label={'en': 'Edit a note', 'ko': '노트 쓰기'})
@stepped({'en': 'Edit a note', 'ko': '노트 고치기'})
def note(call):
    i, _, after = note_plan(call.user, call.args)
    _put(call, _changed(i, _ms(), note=after), 'note')
    return {'id': i['id'], 'note': after}


# ---------- collections ----------
def _make_plan(user, args):
    lib = _lib(user)
    name = re.sub(r'\s+', ' ', str(args.get('name') or '')).strip()
    if not name or len(name) > 200 or '/' in name:
        raise ToolError('bad-args', 'Give a name (no "/", at most 200 characters).')
    up = _collection_named(lib, args['inside']) if args.get('inside') else None
    can_change(lib, up)
    there = next((c for c in lib['collections'].values() if isinstance(c, dict) and not c.get('stub') and c.get('parent') == (up['id'] if up else None)
                  and _plain(c.get('name')) == _plain(name)), None)
    if there:
        raise ToolError('bad-args', f'There is a collection {name!r} there already (id {there["id"]}): put them in it with bibcat_file.')
    items = _ids(lib, args) if args.get('ids') else []
    if items:
        can_change(lib, *[i for i in items if i.get('share') == (up or {}).get('share')])
    return name, up, items


def _make_card(user, args, lang):
    name, up, items = _make_plan(user, args)
    ko = is_ko(lang)
    head = (f'bibcat 서재에 컬렉션 "{name}" 만들기' + (f' ("{up.get("name")}" 안에)' if up else '')) if ko else \
           (f'Make the collection "{name}" in your bibcat library' + (f' (inside "{up.get("name")}")' if up else ''))
    if not items:
        return head
    return _refs_card(ko, f'{head}, 참고문헌 {len(items)}개를 넣어서:', f'{head}, with {len(items)} reference{"s" * (len(items) != 1)} in it:', items)


@app.tool('make_collection', 'Make a collection in the bibcat library, at the top or inside another, and put references in it at once (ids), '
          'all as one card and one step; gives its id. (컬렉션 만들기)',
          params={'name': {'type': 'string', 'description': 'Its name'},
                  'inside': {'type': 'string', 'description': "The collection to make it in (name, path or id); at the top if not said"},
                  'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f'References to put in it: their ids (or the start of one, or their titles), at most {LIST_MOST}'}},
          optional=('inside', 'ids'), kind='change', touches=TOUCHES, card=_make_card, step=True, label={'en': 'Make a collection', 'ko': '컬렉션 만들기'})
@stepped({'en': 'Make a collection', 'ko': '컬렉션 만들기'})
def make_collection(call):
    name, up, items = _make_plan(call.user, call.args)
    value = {'id': str(uuid.uuid4()), 'name': name, 'parent': up['id'] if up else None, 'added': _ms(), **({'share': up['share']} if up and up.get('share') else {})}
    _put(call, value, 'collection', kind='collection')
    filed, now = [], _ms()
    for i in _picked(call, items) if items else []:
        file_into(call.core, call.user['id'], i, value, now)
        filed.append({'id': i['id'], 'title': _title(i)})
    return {'id': value['id'], 'name': name, **({'inside': up.get('name')} if up else {}), **({'filed': filed} if items else {
        'next': f'It is empty. To put references in it, call bibcat_file with their ids (as bibcat_find or bibcat_list gave them) and collection "{name}".'})}


# ---------- the trash ----------
def _trash_plan(user, args, back):
    lib = _lib(user)
    items = _ids(lib, args)
    can_change(lib, *items)
    return [i for i in items if bool(i.get('trashed')) == back]


def _trash_card(back):
    def card(user, args, lang):
        todo = _trash_plan(user, args, back)
        ko = is_ko(lang)
        if not todo:
            return '바꿀 것 없음' if ko else 'Nothing to change'
        return _refs_card(ko, f'휴지통에서 {len(todo)}개 되살리기:' if back else f'{len(todo)}개를 휴지통으로 (bibcat에서 되살릴 수 있음):',
                               f'Restore {len(todo)} from the trash:' if back else f'Move {len(todo)} to the trash (they can be restored in bibcat):', todo)
    return card


IDS = {'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {LIST_MOST})"}}


@app.tool('trash', 'Move references of the bibcat library to its trash (they can be restored); gives those moved. (휴지통, 지우기)', params=IDS, kind='change',
          touches=TOUCHES, card=_trash_card(False), step=True, label={'en': 'Move to the trash', 'ko': '휴지통으로 옮기기'})
@stepped({'en': 'Move to the trash', 'ko': '휴지통으로 옮기기'})
def trash(call):
    todo, now = _picked(call, _trash_plan(call.user, call.args, False)), _ms()
    for i in todo:
        _put(call, _changed(i, now, trashed=now), 'trash')
    return {'trashed': [{'id': i['id'], 'title': _title(i)} for i in todo]}


@app.tool('restore', "Restore references from the bibcat library's trash; gives those restored. (되살리기)", params=IDS, kind='change', touches=TOUCHES,
          card=_trash_card(True), step=True, label={'en': 'Restore from the trash', 'ko': '휴지통에서 되살리기'})
@stepped({'en': 'Restore from the trash', 'ko': '휴지통에서 되살리기'})
def restore(call):
    todo, now = _picked(call, _trash_plan(call.user, call.args, True)), _ms()
    for i in todo:
        _put(call, _changed(i, now, trashed=None), 'restore')
    return {'restored': [{'id': i['id'], 'title': _title(i)} for i in todo]}

