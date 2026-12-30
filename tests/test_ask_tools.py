"""bibcat's tools for askcat (corecat 1.10's registry): find (words, a collection; the trash and other accounts left out; 20 at most), get
(in full, its PDF read through the result, never another account's), add (its card is what's added; the library as a page has it; one
there already only filed; a collection that isn't: said). Nothing real is asked: the registries' answers are the test's. Invented papers.
Run: uv run python tests/test_ask_tools.py"""
import hashlib, os, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
from fastapi.testclient import TestClient
from corecat import ToolError, config as C
from corecat.server import create_app
import bibcat_server.tools as tools

PASSWORD = 'correct horse'
served = create_app(C.load(tempfile.mkdtemp())); core = served.state.core
boss = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50000)); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
boss.post('/api/core/admin/users', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
cat = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50001)); cat.post('/api/core/login', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
user = lambda name: core.db.one('select * from users where username = ?', name)
me = user('boss')
def push(who, *changes): who.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{time.time_ns()}{k}', 'body': c} for k, c in enumerate(changes)]}).raise_for_status()
item = lambda id, title, **k: {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'type': 'article-journal', 'title': title, **k.pop('csl', {})}, 'tags': [], 'collections': [], 'files': [], 'note': '', 'added': 1, 'modified': 1, **k}}
coll = lambda id, name, parent=None: {'kind': 'collection', 'id': id, 'value': {'id': id, 'name': name, 'parent': parent, 'added': 1}}
def call(name, args, who=None, lang='en'):
    with core.tools.call(who or me, 'bibcat', name, args, by='test', lang=lang) as r:
        return r.data if r.data is not None else r.text, [(f.name, r.open(f).read()) for f in r.files]
def fails(name, args, code):
    try: call(name, args)
    except ToolError as e: assert e.code == code, (e.code, e.message); return e.message
    raise AssertionError(f'{name} {args}: no {code}')

# offered, with what each is
specs = {s.name: s for s in core.tools.list(me, apps=['bibcat'])}
assert {n: s.kind for n, s in specs.items() if n in ('find', 'get', 'add')} == {'find': 'read', 'get': 'read', 'add': 'change'} and specs['find'].public('ko')['touches'] == 'bibcat 서재'

pdf = b'%PDF-1.7 whiskers'; h = hashlib.sha256(pdf).hexdigest(); boss.put(f'/api/bibcat/files/{h}', content=pdf).raise_for_status()
push(boss, coll('k1', 'Thesis'), coll('k2', 'Cats', 'k1'), coll('k3', 'Other'),
     item('r1', 'Self-slimmed Whisker Transformers', csl={'author': [{'given': 'Ilse', 'family': 'Marrow'}], 'issued': {'date-parts': [[2023]]}, 'container-title': 'CVPR', 'DOI': '10.1234/whisk'},
          collections=['k2'], files=[{'hash': h, 'name': 'w.pdf', 'size': len(pdf)}]),
     item('r2', 'Purring at Scale', csl={'author': [{'given': 'Dev', 'family': 'Kol'}], 'issued': {'date-parts': [[2021]]}}, collections=['k3']),
     item('r3', 'Whiskers Forgotten', trashed=5), *(item(f'n{k}', f'Napping study {k}') for k in range(25)))
push(cat, item('c1', 'Whiskers of another account'))

# find: words anywhere, hyphens aside; a collection and those in it; the trash and other accounts not; 20 at most, the rest said
got, _ = call('find', {'words': 'selfslimmed marrow 2023'})
assert got == {'references': [{'title': 'Self-slimmed Whisker Transformers', 'authors': ['Ilse Marrow'], 'year': 2023, 'venue': 'CVPR', 'doi': '10.1234/whisk', 'has_pdf': True, 'id': 'r1', 'matched_in': ['title', 'details']}]} and list(got['references'][0])[0] == 'title', got
assert [r['id'] for r in call('find', {'words': 'whisker'})[0]['references']] == ['r1']
assert [r['id'] for r in call('find', {'words': 'whisker', 'collection': 'thesis'})[0]['references']] == ['r1'] and call('find', {'words': 'whisker', 'collection': 'Other'})[0]['references'] == []
assert 'Thesis' in fails('find', {'words': 'x', 'collection': 'Nope'}, 'not-found')
many = call('find', {'words': 'napping'})[0]; assert len(many['references']) == 20 and many['more'].startswith('5 more'), many
assert call('find', {'words': 'whiskers'}, who=user('cat'))[0]['references'][0]['id'] == 'c1'
# a topic in words of one's own: hyphenated ones by their parts too, the abstract read, the best first; none with every word, said
push(cat, item('c2', 'The Reach of Scale for Parameter-Efficient Purr Tuning', csl={'issued': {'date-parts': [[2021]]}}), item('c3', 'Prefix-Tuning: Kneading Continuous Prompts'),
     item('c4', 'Loaf Positions', csl={'abstract': 'We fine-tune nap models with parameter-efficient adapters.'}), item('c5', 'Fine Whiskers'))
pe = lambda w: [r['id'] for r in call('find', {'words': w}, who=user('cat'))[0]['references']]
pe2 = lambda w: [r['id'] for r in call('find', {'words': w, 'in': 'title'}, who=user('cat'))[0]['references']]
assert pe('parameter-efficient fine-tuning')[0] == 'c2' and set(pe('parameter-efficient fine-tuning')) >= {'c2', 'c3', 'c4', 'c5'}, pe('parameter-efficient fine-tuning')
assert set(pe('fine-tuning')) >= {'c2', 'c3', 'c4'}, pe('fine-tuning')
assert 'Give some words' in fails('find', {'words': 'the of for'}, 'bad-args')
got = call('find', {'words': 'fine-tuning'}, who=user('cat'))[0]; assert got['note'].startswith('None has all the words'), got
assert 'note' not in call('find', {'words': 'whiskers'}, who=user('cat'))[0]
# (where each was matched said; in: title, titles only: one that only mentions it in its abstract left out)
got = {r['id']: r['matched_in'] for r in call('find', {'words': 'fine-tuning'}, who=user('cat'))[0]['references']}; assert got['c4'] == ['abstract'] and got['c3'] == ['title'], got
assert 'c4' not in pe2('fine-tuning') and 'c3' in pe2('fine-tuning'), pe2('fine-tuning')

# get: in full, its PDF read through the result; another's not there; in the trash said
data, files = call('get', {'id': 'r1'}); assert data['csl']['DOI'] == '10.1234/whisk' and data['collections'] == ['Cats'] and data['pdfs'] == 1 and files[0][1] == pdf, (data, files)
assert call('get', {'id': 'r3'})[0]['in_trash'] is True
fails('get', {'id': 'c1'}, 'not-found')
assert call('find', {'words': 'selfslimmed'}, who=user('cat'))[0]['references'] == []
# (a common name not in its details: nothing, and said how to look again; the short title, tags and the note looked in too)
got = call('find', {'words': 'whiskernet'})[0]; assert got['references'] == [] and got['note'].startswith('Nothing matched') and 'title' in got['note'], got
push(cat, item('c6', 'Deep Purring Nets', csl={'title-short': 'PurrNet'}, tags=['naps-2025'], note='The one with the loud cats'))
got = {w: call('find', {'words': w}, who=user('cat'))[0]['references'] for w in ('purrnet', 'naps-2025', 'loud cats')}
assert {w: [(r['id'], r['matched_in']) for r in v] for w, v in got.items()} == {'purrnet': [('c6', ['title'])], 'naps-2025': [('c6', ['details'])], 'loud cats': [('c6', ['note'])]}, got

# add: the card says what's added and where; the call adds that, as a page would put it; one there already filed only; asked once
asked = []
ANSWERS = {'https://api.crossref.org/works/10.5555%2Fnew/transform/application/vnd.citationstyles.csl+json': {'type': 'journal-article', 'title': ['Kneading Considered Harmful'], 'author': [{'given': 'Iris', 'family': 'Wren', 'ORCID': 'x', 'affiliation': [{'name': 'Y'}]}], 'issued': {'date-parts': [[2024]]}, 'DOI': '10.5555/NEW', 'reference': [{'k': 1}]},
           'https://api.datacite.org/dois/application/vnd.citationstyles.csl+json/10.48550%2FarXiv.2401.00001': {'type': 'article', 'title': 'Tails All the Way Down', 'issued': {'date-parts': [[2024]]}},
           # (one there already, as the registry has it: another venue, and pages it hasn't)
           'https://api.crossref.org/works/10.1234%2Fwhisk/transform/application/vnd.citationstyles.csl+json': {'type': 'paper-conference', 'title': ['Self-slimmed Whisker Transformers'], 'author': [{'given': 'Ilse', 'family': 'Marrow'}], 'issued': {'date-parts': [[2023]]}, 'container-title': ['CVPR Workshops'], 'page': '1-9', 'DOI': '10.1234/whisk'}}
tools._ask = lambda url: (asked.append(url), ANSWERS.get(url))[1]
args = {'ids': ['https://doi.org/10.5555/new', 'arXiv:2401.00001v2', '10.1234/WHISK', '10.9999/nothing'], 'collection': 'Other'}
cv = core.tools.card_view(me, 'bibcat', 'add', args, 'en'); card = cv['text']; n = len(asked)
assert card.splitlines() == ['Add 2 to the collection "Other" in your bibcat library:', '- Kneading Considered Harmful (2024)', '- Tails All the Way Down (2024)',
                             'Already in the library (put in "Other" too): merge, overwrite or keep each. Its notes, tags, collections and PDFs stay.', '- Self-slimmed Whisker Transformers',
                             '  Venue: CVPR → CVPR Workshops', '  Pages: (none) → 1-9', 'Not found, not added: 10.9999/nothing'], card
# (a choice for all of those there, merged to begin with; and each its own, as for all to begin with)
assert [(b['id'], b.get('value'), [o['id'] for o in b['options']]) for b in cv['view']['blocks']] == [('all', 'merge', ['merge', 'overwrite', 'keep', 'apart']), ('r0', 'all', ['all', 'merge', 'overwrite', 'keep', 'apart'])], cv['view']
assert core.tools.card(me, 'bibcat', 'add', args, 'ko').startswith('bibcat 서재의 "Other" 컬렉션에 참고문헌 2개 추가:')
done, _ = call('add', args); assert len(asked) == n, asked[n:]  # (the same as the card: not asked again)
assert [a['title'] for a in done['added']] == ['Kneading Considered Harmful', 'Tails All the Way Down'] and done['already_there'][0]['id'] == 'r1' and done['not_found'] == ['10.9999/nothing'], done
state = boss.get('/api/bibcat/sync/state').json(); lib = tools.library_of(core, me['id'])['items']
new = lib[done['added'][0]['id']]; assert new['collections'] == ['k3'] and new['csl'] == {'type': 'article-journal', 'title': 'Kneading Considered Harmful', 'author': [{'given': 'Iris', 'family': 'Wren'}], 'issued': {'date-parts': [[2024]]}, 'DOI': '10.5555/new'}, new
arx = lib[done['added'][1]['id']]['csl']; assert arx['number'] == 'arXiv:2401.00001' and arx['URL'] == 'https://arxiv.org/abs/2401.00001', arx
assert lib['r1']['collections'] == ['k2', 'k3'] and state['ops'][-1]['device'] == 'bibcat-server'
# (merged, as nothing said otherwise: what it had kept, what it hadn't filled in from the registry; its PDF and collections as they were)
r1 = lib['r1']; assert r1['csl']['container-title'] == 'CVPR' and r1['csl']['page'] == '1-9' and r1['files'][0]['hash'] == h and done['already_there'][0]['done'] == 'merge', (r1, done)
again = call('add', {'ids': ['10.5555/new']})[0]; assert again == {'added': [], 'already_there': [{'id': done['added'][0]['id'], 'title': 'Kneading Considered Harmful', 'done': 'merge'}]}, again
# (overwritten, chosen for that one on the card: the registry's details over its own; its collections and PDF still)
v = core.tools.card_view(me, 'bibcat', 'add', {'ids': ['10.1234/whisk']}, 'en')['view']
with core.tools.call(me, 'bibcat', 'add', {'ids': ['10.1234/whisk']}, by='test', view=v, answer={'all': 'merge', 'r0': 'overwrite'}) as r: assert r.data['already_there'][0]['done'] == 'overwrite', r.data
r1 = tools.library_of(core, me['id'])['items']['r1']; assert r1['csl']['container-title'] == 'CVPR Workshops' and r1['collections'] == ['k2', 'k3'] and r1['files'][0]['hash'] == h, r1
# (kept, as the call says with no card: as it was)
push(boss, {**item('r1', 'x'), 'value': {**r1, 'csl': {**r1['csl'], 'container-title': 'CVPR'}}}); call('add', {'ids': ['10.1234/whisk'], 'already': 'keep'})
assert tools.library_of(core, me['id'])['items']['r1']['csl']['container-title'] == 'CVPR'
# (added apart, as another edition: one of its own beside it, that one as it was)
apart = call('add', {'ids': ['10.1234/whisk'], 'already': 'apart'})[0]; assert len(apart['added']) == 1 and 'already_there' not in apart, apart
assert tools.library_of(core, me['id'])['items'][apart['added'][0]['id']]['csl']['container-title'] == 'CVPR Workshops'
# one step to undo, as bibcat's Undo and askcat's do it: the two added taken away at once, added again by Redo
plainly = lambda: {k: {i: {f: x for f, x in v.items() if f != 'modified'} for i, v in tools.library_of(core, me['id'])[k].items()} for k in ('items', 'collections')}
was = plainly()
with core.tools.call(me, 'bibcat', 'add', {'ids': ['10.1234/whisk', '10.5555/new'], 'already': 'apart'}, by='askcat') as r: step, got = r.undo, r.data
assert step and core.steps.get(me, 'bibcat', step.id)['label'] == {'en': 'askcat: Add references', 'ko': 'askcat: 참고문헌 추가'}, step
now = plainly(); assert now != was
u = boss.post(f'/api/bibcat/_steps/{step.id}/undo'); assert u.status_code == 200 and u.json()['skipped'] == [], u.text; assert plainly() == was
u = boss.post(f'/api/bibcat/_steps/{step.id}/redo'); assert u.status_code == 200 and u.json()['skipped'] == [], u.text; assert plainly() == now
fails('add', {'ids': ['no identifier here']}, 'bad-args'); fails('add', {'ids': ['10.5555/new'], 'collection': 'Nope'}, 'not-found'); fails('add', {'ids': [f'10.1/{k}' for k in range(11)]}, 'too-big')
def down(url): raise OSError('no network')
tools._ask = down; tools._looked.clear(); assert 'Could not look up' in fails('add', {'ids': ['10.7777/x']}, 'failed')
print('ok')
