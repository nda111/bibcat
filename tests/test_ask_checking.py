"""bibcat's reference check as askcat's tools (task 64): verify (each verdict, what differs, what was found; nothing changed), correct (one
card, a box for each field put right; one step; the check kept with one put right in full, none with one put right in part), search_online
(Crossref and Semantic Scholar, those in the library said). Nothing real is asked: the answers are test_verify's CASES (invented papers).
Run: uv run python tests/test_ask_checking.py"""
import json, os, sys, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
sys.path.insert(0, os.path.dirname(__file__))
from fastapi.testclient import TestClient
from corecat import ToolError, config as C
from corecat.server import create_app
import bibcat_server.plugin as plugin
import bibcat_server.tools as tools
import bibcat_server.verify as verify
from test_verify import CASES, Core

served = create_app(C.load(tempfile.mkdtemp())); core = served.state.core
boss = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50000)); boss.post('/api/core/setup', json={'username': 'boss', 'password': 'correct horse'}).raise_for_status()
me = core.db.one('select * from users where username = ?', 'boss')
def push(*changes): boss.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{time.time_ns()}{k}', 'body': c} for k, c in enumerate(changes)]}).raise_for_status()
def call(name, args, answer=None, lang='en'):
    view = core.tools.card_view(me, 'bibcat', name, args, lang)['view'] if answer is not None else None
    with core.tools.call(me, 'bibcat', name, args, by='test', lang=lang, view=view, answer=answer) as r:
        return r.data, (r.undo.id if r.undo else None)
lib = lambda: tools.library_of(core, me['id'])['items']

# the outside world: every case's answers at once (their addresses are their own), OpenReview as the cases have it
world = Core(); world.case = {'answers': {u: a for c in CASES.values() for u, a in c['answers'].items()}}
core.fetch = world.fetch
def or_works(which, title):
    got = next((c['openreview'][title] for c in CASES.values() if title in c.get('openreview', {})), [])
    if got == 'fail':
        from fastapi import HTTPException
        raise HTTPException(502, 'openreview')
    return json.loads(json.dumps(got)) if which == 'newer' else []
plugin._or_works = or_works; verify.hurry(1000)
push(*({'kind': 'item', 'id': c['item']['id'], 'value': c['item']} for c in CASES.values()))
ids = {name: c['item']['id'] for name, c in CASES.items()}

# verify: each verdict; what differs and what was found; nothing changed
was = lib()
got, step = call('verify', {'ids': [ids['confirmed'], ids['differs'], ids['missing']]}); by = {x['id']: x for x in got['checked']}
assert by[ids['confirmed']]['verdict'] == 'confirmed' and 'correctable' not in by[ids['confirmed']] and step is None, got
d = by[ids['differs']]; assert d['verdict'] == 'differs' and {x['field'] for x in d['differences']} >= {'year'} and d['found']['doi'] == '10.5555/purr.2022' and d['correctable'], d
assert by[ids['missing']]['verdict'] == 'missing' and 'found' not in by[ids['missing']], got
assert lib() == was

# correct: the card, a row a reference, a box a field; one there as found already, said; done in part: no check kept; undone at once
cv = core.tools.card_view(me, 'bibcat', 'correct', {'ids': [ids['differs'], ids['confirmed']]}, 'en')
[row] = cv['view']['blocks'][0]['rows']; assert row['id'] == ids['differs'] and {'issued', 'container-title'} <= set(row['cells']) and cv['view']['blocks'][0]['type'] == 'changes', row
assert cv['text'].splitlines()[0] == 'Put 1 reference in your bibcat library right from what the reference check found:' and 'Left: Whisker Dynamics in Sleeping Felines (as found already)' in cv['text'], cv['text']
done, step = call('correct', {'ids': [ids['differs']]}, answer={'changes': {ids['differs']: ['issued']}})
now = lib()[ids['differs']]; assert now['csl']['issued']['date-parts'][0][0] == 2022 and now['csl']['container-title'] == 'CVPR' and 'checked' not in now, now
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and lib()[ids['differs']]['csl'] == CASES['differs']['item']['csl'], r.text
# (in full, as no card asks: the check kept as the page keeps it, of the reference as it is now)
done, _ = call('correct', {'ids': [ids['differs']]}); now = lib()[ids['differs']]
assert now['checked']['of'] == verify.check_key(now['csl']) and now['checked']['result']['verdict'] == 'confirmed' and verify.checked_of(now), now['checked']
try: core.tools.card_view(me, 'bibcat', 'correct', {'ids': [ids['missing']]}, 'en'); raise AssertionError('no error')
except ToolError as e: assert e.code == 'bad-args' and 'not found where asked' in e.message, e.message

# search_online: Crossref and Semantic Scholar together; one in the library said
q = 'Purring Networks for Low-Light Detection'
SEL = 'DOI,title,subtitle,author,issued,published-print,published-online,container-title,type,updated-by'
WORKS = ','.join(f'type:{t}' for t in ('journal-article', 'proceedings-article', 'posted-content', 'book', 'book-chapter', 'monograph', 'edited-book', 'reference-book', 'dissertation', 'report'))
from urllib.parse import quote
enc = lambda s: quote(s, safe="-_.!~*'()")
world.case['answers'][f'https://api.crossref.org/works?query.bibliographic={enc(q)}&rows=10&select={SEL}&filter={WORKS}'] = [200, {'message': {'items': [
    {'DOI': '10.5555/purr.2022', 'title': [q], 'author': [{'given': 'Dev', 'family': 'Kol'}], 'issued': {'date-parts': [[2022]]}, 'container-title': ['Computer Vision – ECCV 2022'], 'type': 'proceedings-article'}]}}]
world.case['answers'][f'https://api.semanticscholar.org/graph/v1/paper/search?query={enc(q)}&limit=10&fields=title,year,venue,externalIds,authors,publicationTypes,publicationVenue,journal'] = [200, {'data': [
    {'paperId': 'p1', 'title': 'Purring Networks, Revisited', 'year': 2024, 'venue': 'Purr Letters', 'externalIds': {}, 'authors': [{'name': 'Noor Haddad'}]}]}]
got, _ = call('search_online', {'words': q})
assert [w['title'] for w in got['works']] == ['Purring Networks, Revisited', q] and got['works'][1]['in_library'] == ids['differs'] and 'in_library' not in got['works'][0], got
print('ok')
