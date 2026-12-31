"""bibcat's reference check for askcat (task 64, verify on the server): `verify` checks references as the page's reference check does
(verify.py, a port of the page's verify/), `correct` puts them right from what was found, as "Use what was found" does (one card, a box for
each field, one step; the check kept with it as the page keeps it), and `search_online` looks for works as the page's online search does
(Crossref and Semantic Scholar). Everything outside is asked through corecat's safe fetch."""
from concurrent.futures import ThreadPoolExecutor

from corecat import ToolError
from corecat import views as V

from . import verify as VF
from .edits import _changes_view, _changed, _cut, _ids, _lib, _ms, _put, _title, field_label
from .plugin import app
from .tools import TOUCHES, _key, can_change, is_ko, library_all, stepped

CHECK_MOST = 20
SAID = {'confirmed': ('as cited', '인용한 대로 있음'), 'differs': ('there, but something differs', '있지만 다른 데가 있음'),
        'retracted': ('retracted or doubted', '철회되었거나 의심받음'), 'missing': ('not found where asked', '물어본 곳에 없음'),
        'unsure': ("can't tell", '알 수 없음')}


def _checked(items) -> list[tuple[dict, dict]]:
    """Each one checked (a few at once: each source is paced on its own); one that failed: said so"""
    def one(i):
        try:
            return i, VF.check_item(i)
        except Exception as e:  # (nothing known of it: as the page says of one whose sources didn't answer)
            return i, {'verdict': 'unsure', 'why': 'failed', 'differences': [], 'asked': [], 'error': str(e)[:200]}
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(one, items))


def _found(f: dict | None) -> dict | None:
    if not f:
        return None
    return {k: v for k, v in {'title': f.get('title'), 'authors': [a.get('name') for a in f.get('authors') or []][:5], 'year': f.get('year'),
                              'venue': f.get('venue'), 'doi': f.get('doi') or None, 'url': f.get('url'), 'source': f.get('source')}.items() if v not in (None, '', [])}


@app.tool('verify', "Check references of the bibcat library as its reference check does: each looked up at Crossref, DataCite, Semantic Scholar and "
          "OpenReview (through the server), and told: confirmed (there as cited), differs (there; what differs is listed), retracted, missing "
          "(not found where asked; that doesn't mean there's none) or unsure (no answer, or a kind seldom there). Gives what was found; "
          "bibcat_correct puts them right from it. Nothing is changed. (서지 확인, 검증)",
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {CHECK_MOST}; bibcat_find or bibcat_list gives them)"}},
          kind='read', touches=TOUCHES, limit=30, label={'en': 'Check references', 'ko': '서지 확인'})
def verify(call):
    lib = library_all(call.core, call.user['id'])
    out = []
    for i, r in _checked(_ids(lib, call.args, CHECK_MOST)):
        out.append({'id': i['id'], 'title': _title(i), 'verdict': r['verdict'], 'says': SAID.get(r['verdict'], ('', ''))[1 if is_ko(call.lang) else 0],
                    **({'differences': [{'field': d.get('field'), 'cited': d.get('cited'), 'found': d.get('found')} for d in r['differences']]} if r.get('differences') else {}),
                    **({'found': _found(r.get('found'))} if r.get('found') else {}),
                    **({'published_as': r['published']} if r.get('published') else {}),
                    **({'wrong_id': r['wrongId']} if r.get('wrongId') else {}),
                    **({'why': r['why']} if r.get('why') else {}),
                    **({'correctable': True} if r.get('found') and VF.off_in(i, r) else {})})
    return {'checked': out}


# ---------- correct: put right from what was found ----------
FIELDS = ('title', 'author', 'issued', 'container-title', 'volume', 'issue', 'page', 'publisher', 'DOI', 'URL', 'type', 'number', 'event-title')


def _shown(k, v) -> str:
    from .tools import _shown as shown
    return shown(k, v)


def correct_plan(user, args) -> tuple[list[dict], list[dict]]:
    """(each field to put right: {item, field, before, after, value}, those left and why), from each one checked now"""
    lib = _lib(user)
    items = _ids(lib, args, CHECK_MOST)
    for i in items:
        can_change(lib, i)
    rows, left = [], []
    for i, r in _checked(items):
        if not r.get('found') or r['verdict'] in ('missing', 'unsure') or not VF.off_in(i, r):
            left.append({'id': i['id'], 'title': _title(i), 'why': 'as found already' if r['verdict'] == 'confirmed' else SAID.get(r['verdict'], ('', ''))[0] or r['verdict']})
            continue
        got = VF.corrected(i, r)
        csl, now = i.get('csl') or {}, got['csl']
        n = 0
        for k in dict.fromkeys([*FIELDS, *now, *csl]):
            if k in ('id', 'citation-key') or now.get(k) == csl.get(k):
                continue
            was, will = _shown(k, csl.get(k)), _shown(k, now.get(k))
            if was == will:
                continue
            rows.append({'item': i, 'field': k, 'before': was, 'after': will, 'value': now.get(k), 'checked': got['checked']})
            n += 1
        if not n:
            left.append({'id': i['id'], 'title': _title(i), 'why': 'as found already'})
    return rows, left


LABELS = {'issued': ('Date', '날짜'), 'number': ('Number', '번호'), 'event-title': ('Event', '행사')}


def _label(k):
    en, ko = LABELS.get(k, (field_label(k, False), field_label(k, True)))
    return {'en': en, 'ko': ko}


def _correct_card(user, args, lang):
    rows, left = correct_plan(user, args)
    ko = is_ko(lang)
    if not rows:
        raise ToolError('bad-args', 'Nothing to put right: ' + '; '.join(f'{x["title"]}: {x["why"]}' for x in left))
    empty = '(없음)' if ko else '(none)'
    refs = len({r['item']['id'] for r in rows})
    head = (f'bibcat 서재의 참고문헌 {refs}개를 서지 확인에서 찾은 정보로 고치기:' if ko else
            f'Put {refs} reference{"s" * (refs != 1)} in your bibcat library right from what the reference check found:')
    lines = [head] + [f'- {_title(r["item"])} · {_label(r["field"])["ko" if ko else "en"]}: {_cut(r["before"], 120) or empty} → {_cut(r["after"], 120) or empty}' for r in rows[:12]]
    lines += [f'- … 외 {len(rows) - 12}곳' if ko else f'- … and {len(rows) - 12} more'] if len(rows) > 12 else []
    lines += [(f'그대로: {x["title"]} ({x["why"]})' if ko else f'Left: {x["title"]} ({x["why"]})') for x in left]
    return V.Card('\n'.join(lines), _changes_view(rows, ko, head, label=_label), marks=list(dict.fromkeys(r['item']['id'] for r in rows)))


@app.tool('correct', "Put references of the bibcat library right from what the reference check finds (as its \"Use what was found\"): each is "
          "checked again, and what differs from the record found (title, authors, date, venue, pages, DOI, …) shown as one card, a box for each "
          "field; done as one step, the check kept with those put right in full. Check first with bibcat_verify. (찾은 정보로 고치기)",
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {CHECK_MOST})"}},
          kind='change', touches=TOUCHES, card=_correct_card, limit=60, step=True, label={'en': 'Correct references as found', 'ko': '찾은 대로 서지 고치기'})
@stepped({'en': 'Put references right from what was found', 'ko': '찾은 정보로 고치기'})
def correct(call):
    rows, left = correct_plan(call.user, call.args)
    by, ms, done = {}, _ms(), []
    for r in rows:
        by.setdefault(r['item']['id'], []).append(r)
    for iid, rs in by.items():
        keep = {r['field'] for r in rs} if call.answer is None else call.answer.fields('changes', iid)
        take = [r for r in rs if r['field'] in keep]
        if not take:
            continue
        csl = dict(rs[0]['item'].get('csl') or {})
        for r in take:
            if r['value'] is None:
                csl.pop(r['field'], None)
            else:
                csl[r['field']] = r['value']
        value = _changed(rs[0]['item'], ms, csl=csl)
        # (all of it put right: the check kept with it, as the page keeps it; only some: what it says isn't what was found, so no check)
        if len(take) == len(rs):
            value['checked'] = rs[0]['checked']
        else:
            value.pop('checked', None)
        _put(call, value, 'correct')
        done += [{'id': iid, 'field': r['field'], 'before': r['before'], 'after': r['after']} for r in take]
    return {'changed': done, 'left': [{'id': x['id'], 'why': x['why']} for x in left]}


# ---------- search online ----------
@app.tool('search_online', "Look for works online by words (a title, authors), as bibcat's online search does: Crossref and Semantic Scholar, "
          "the best first; each with its title, authors, year, venue, DOI or address, and in_library (the id) if the library has it already. "
          "Add one with bibcat_add (its DOI or arXiv number). (온라인 검색)",
          params={'words': {'type': 'string', 'description': 'What to look for: a title, or some of its words and an author'}},
          kind='read', touches=TOUCHES, limit=30, label={'en': 'Search for works online', 'ko': '온라인에서 논문 찾기'})
def search_online(call):
    words = str(call.args.get('words') or '').strip()
    if len(words) < 2:
        raise ToolError('bad-args', 'Give some words to look for.')
    got, failed = {}, []
    def one(source):
        try:
            return source, VF.search_at(source, words)
        except Exception:
            return source, None
    with ThreadPoolExecutor(2) as pool:
        for source, found in pool.map(one, ('crossref', 'semantic')):
            got[source] = found or []
            if found is None:
                failed.append(source)
    if len(failed) == 2:
        raise ToolError('failed', "Neither Crossref nor Semantic Scholar answered. Try again later.")
    lib = library_all(call.core, call.user['id'])
    have = {k: i['id'] for i in lib['items'].values() if isinstance(i, dict) and not i.get('trashed') and (k := _key(i.get('csl') or {}))}
    out = []
    for f in VF.together(got['semantic'], got['crossref'])[:15]:
        doi = (f.get('doi') or '').lower()
        mine = have.get(f'doi {doi}') if doi else None
        out.append({**_found(f), **({'in_library': mine} if mine else {})})
    return {'works': out, **({'not_answered': failed} if failed else {})}
