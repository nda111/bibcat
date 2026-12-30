"""bibcat's organize (task 62): a plan of lines, played through first (anything that can't be done refuses it, naming the line); its card is
one view (corecat 1.12): the collections' tree before -> after, each part with a box, tags as rows; done, only what's ticked, what then
can't be skipped and said; shared collections left out. Invented papers. Run: uv run python tests/test_organize.py"""
import os, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
from fastapi.testclient import TestClient
from corecat import ToolError, config as C
from corecat.server import create_app
import bibcat_server.tools as tools

PASSWORD = 'correct horse'
served = create_app(C.load(tempfile.mkdtemp())); core = served.state.core
boss = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50000)); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
def account(name, port):
    boss.post('/api/core/admin/users', json={'username': name, 'password': PASSWORD}).raise_for_status()
    c = TestClient(served, follow_redirects=False, client=('127.0.0.1', port)); c.post('/api/core/login', json={'username': name, 'password': PASSWORD}).raise_for_status(); return c
cat, dog = account('cat', 50001), account('dog', 50002)
user = lambda name: core.db.one('select * from users where username = ?', name)
me = user('boss')
def push(who, *changes): who.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{time.time_ns()}{k}', 'body': c} for k, c in enumerate(changes)]}).raise_for_status()
item = lambda id, title, **k: {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'type': 'article-journal', 'title': title}, 'tags': [], 'collections': [], 'files': [], 'note': '', 'added': 1, 'modified': 1, **k}}
coll = lambda id, name, parent=None, **k: {'kind': 'collection', 'id': id, 'value': {'id': id, 'name': name, 'parent': parent, 'added': 1, **k}}
def call(name, args, who=None, lang='en'):
    with core.tools.call(who or me, 'bibcat', name, args, by='test', lang=lang) as r:
        return r.data if r.data is not None else r.text
def fails(name, args, code, who=None):
    try: call(name, args, who)
    except ToolError as e: assert e.code == code, (e.code, e.message); return e.message
    raise AssertionError(f'{name} {args}: no {code}')
card = lambda name, args, lang='en', who=None: core.tools.card(who or me, 'bibcat', name, args, lang)
own = lambda who='boss': tools.library_of(core, user(who)['id'])
def accept(client):
    m = next(x for x in client.get('/api/bibcat/mail').json()['mail'] if x['kind'] == 'invite' and x.get('answer') is None)
    client.post(f'/api/bibcat/mail/{m["id"]}/answer', json={'accept': True}).raise_for_status()


lib = lambda who='boss': tools.library_all(core, user(who)['id'])
assert {s.name: s.kind for s in core.tools.list(me, apps=['bibcat'])}['organize'] == 'change'
push(boss, coll('v', 'Vision', rank=0), coll('o', 'Old', rank=1), coll('o1', 'Sub', 'o'), coll('e', 'Empty', rank=2),
     item('r1', 'Whisker Diffusion'), item('r2', 'Denoising Kittens'), item('r3', 'Purring at Scale', collections=['o']),
     item('r4', 'Kneading Vision', collections=['v']), item('r5', 'Old Yarn', trashed=5, collections=['e']))
plan = ['new: Vision/Diffusion', 'file: r1, r2 => Vision/Diffusion', 'rename: Old => Archive', 'move: Old/Sub => Vision',
        'remove: Empty', 'tag: r3 => cats', 'out: r4 => Vision', 'file: r4 => Vision/Diffusion']

# the card: words, and the tree after, marked
cv = core.tools.card_view(me, 'bibcat', 'organize', {'plan': plan}, 'en')
assert cv['text'].splitlines()[0] == 'Organize your bibcat library: 1 new collection, 1 renamed, 1 moved, 1 removed, 3 references filed, 1 taken out, 1 tag added', cv['text']
v = cv['view']; assert v and v['summary'].startswith('1 new collection,') and [b['type'] for b in v['blocks']] == ['tree', 'checks'], v
nodes = {n['name']: n for n in (lambda f: f(f, v['blocks'][0]['nodes']))(lambda f, ns: [x for n in ns for x in [n, *f(f, n.get('children') or [])]])}
assert nodes['Diffusion']['change'] == 'added' and {c['name'] for c in nodes['Diffusion']['children']} == {'Whisker Diffusion', 'Denoising Kittens', 'Kneading Vision'}
assert nodes['Sub']['change'] == 'moved' and nodes['Sub']['from'] == 'Old' and nodes['Archive']['change'] == 'renamed' and nodes['Archive']['from'] == 'Old'
assert nodes['Empty']['change'] == 'removed' and nodes['Kneading Vision']['change'] in ('added', 'removed')
assert [c['change'] for c in nodes['Vision']['children'] if c['name'] == 'Kneading Vision'] == ['removed'], nodes['Vision']
assert v['blocks'][1]['rows'] == [{'id': 't5', 'text': 'Tag "cats": Purring at Scale', 'aside': '1'}], v['blocks'][1]
# (in Korean: counted in 편; a tag's row names the references, two and how many more)
kv = core.tools.card_view(me, 'bibcat', 'organize', {'plan': ['tag: r1, r2, r3, r4 => cats', 'file: r1, r2 => Vision']}, 'ko')
assert kv['text'].startswith('bibcat 서재 정리하기: 참고문헌 2편 넣기, 태그 4개 달기'), kv['text']
assert kv['view']['blocks'][1]['rows'] == [{'id': 't0', 'text': '태그 "cats" 달기: Whisker Diffusion, Denoising Kittens 외 2편', 'aside': '4편'}], kv['view']['blocks'][1]
ko = core.tools.card_view(me, 'bibcat', 'organize', {'plan': plan}, 'ko'); assert ko['text'].startswith('bibcat 서재 정리하기: 새 컬렉션 1개'), ko['text']

# refused as a whole, naming the line
def refused(lines, code, has):
    try: core.tools.card_view(me, 'bibcat', 'organize', {'plan': lines}, 'en')
    except ToolError as e: assert e.code == code and has in e.message, (e.code, e.message); return
    raise AssertionError(lines)
refused(['make A'], 'bad-args', 'Line 1'); refused(['file: nope => Vision'], 'not-found', "'nope'")
refused(['file: r5 => Vision'], 'not-found', 'trash'); refused(['remove: Old'], 'bad-args', 'Line 1')
text = lambda lines: core.tools.card_view(me, 'bibcat', 'organize', {'plan': lines}, 'en')['text']
assert 'nothing to change' in text(['new: Vision']).splitlines()[0]  # (one there already: used, not refused)
assert 'Left out: line 1' in text(['move: Vision => Vision/Diffusion', 'new: Vision/Diffusion\x00', 'file: r1 => Vision/Diffusion'])

# lenient, as a small model writes it: "new:" of one there is used; the short form "Name: ids" (made if there's none); a renamed one
# found by its new name later; ids that aren't right, and lines that aren't steps, left out and said, the rest done
t = text(['new: Vision', 'Speech: r1, nope, r5', 'rename: Old => Archive', 'file: r4 => Archive', 'Vision: r2', 'ref037(skipped)'])
assert t.splitlines()[0] == 'Organize your bibcat library: 1 new collection, 1 renamed, 3 references filed', t
assert "Left out: line 2, no reference has the id 'nope'" in t and "id 'r5'" in t and 'Left out: line 6, ' in t, t
refused(['new: X', 'move: Vision => X', 'move: X => Vision'], 'bad-args', 'Line 3')
# ids made up (copied from an example): refused as a whole, no card, even with a step that could be done; on an empty library said so
refused(['new: Reasoning & Logic', 'Reasoning & Logic: 1c2c…, 41b0…'], 'not-found', "None of these ids are in the bibcat library ('1c2c…', '41b0…'): call bibcat_outline")
account('owl', 50003); owl = user('owl')
try: core.tools.card_view(owl, 'bibcat', 'organize', {'plan': ['Reasoning & Logic: 1c2c, 41b0']}, 'ko'); raise AssertionError('owl')
except ToolError as e: assert e.code == 'not-found' and 'it has no references yet' in e.message, e.message
# Korean however it's spelt
for lang in ('ko-KR', 'ko_KR', 'KO'): assert core.tools.card_view(me, 'bibcat', 'organize', {'plan': ['new: X', 'X: r1']}, lang)['text'].startswith('bibcat 서재 정리하기'), lang
assert core.tools.card_view(me, 'bibcat', 'organize', {'plan': ['new: X', 'rename: X => Y', 'move: X => Vision']}, 'en')['text'].startswith('Organize your bibcat library: 1 new collection, 1 renamed, 1 moved'); refused(['rename: Old => Vision'], 'bad-args', 'beside it')

# done with a part unticked: the new collection (and so what's filed in it) left out, the rest done
ticked = [n['id'] for n in nodes.values() if n['name'] not in ('Diffusion', 'Whisker Diffusion', 'Denoising Kittens') and not (n['name'] == 'Kneading Vision' and n.get('change') == 'added')]
with core.tools.call(me, 'bibcat', 'organize', {'plan': plan}, by='test', view=v, answer={'plan': ticked}) as r: done, partial = r.data, r.undo.id
# (its step said as what was done, not as the plan was)
assert core.steps.get(me, 'bibcat', partial)['label'] == {'en': 'Organize the library: 1 renamed, 1 moved, 1 removed, 3 references', 'ko': '서재 정리: 이름 바꾸기 1개, 옮기기 1개, 지우기 1개, 참고문헌 3편'}, core.steps.get(me, 'bibcat', partial)
assert done['done'] == {'collections_made': 0, 'collections_moved': 1, 'collections_renamed': 1, 'collections_removed': 1, 'references_changed': 3}, done
assert 'left_as_it_was' in done and 'skipped' not in done, done
l = lib(); cs = {c['name']: c for c in l['collections'].values()}
assert 'Diffusion' not in cs and 'Empty' not in cs and cs['Archive']['id'] == 'o' and cs['Sub']['parent'] == 'v', cs
assert l['items']['r1']['collections'] == [] and l['items']['r4']['collections'] == [] and l['items']['r3']['tags'] == ['cats'] and l['items']['r5']['collections'] == [], l['items']

# no view shown (MCP, the terminal): as the plan says; a later line needing an unticked one is skipped, said
before = lib()
with core.tools.call(me, 'bibcat', 'organize', {'plan': ['new: Reading/Now', 'file: r1, r2 => Reading/Now', 'merge: Archive => Reading', 'zzz']}, by='test') as r: done, step, told = r.data, r.undo.id, r.for_model()
assert [x['line'] for x in done['skipped']] == [4], done
l = lib(); cs = {c['name']: c for c in l['collections'].values()}
assert done['done']['collections_made'] == 2 and 'Archive' not in cs and cs['Now']['parent'] == cs['Reading']['id'], (done, cs)
assert l['items']['r1']['collections'] == [cs['Now']['id']] and l['items']['r3']['collections'] == [cs['Reading']['id']], l['items']
after = l

# done as one step (corecat 1.12): the model told of it; undone at once (a second undo: 409), done again, as it was each time
assert f'bibcat_undo(step="{step}")' in told, told
assert core.steps.get(me, 'bibcat', step)['label']['en'].startswith('Organize the library: 2 new collections'), core.steps.get(me, 'bibcat', step)
same = lambda a, b: {k: {i: {f: x for f, x in v.items() if f != 'modified'} for i, v in a[k].items()} for k in ('items', 'collections')} == \
                    {k: {i: {f: x for f, x in v.items() if f != 'modified'} for i, v in b[k].items()} for k in ('items', 'collections')}
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and r.json()['skipped'] == [] and r.json()['state'] == 'undone', r.text
assert same(lib(), before), 'not as before'
assert boss.post(f'/api/bibcat/_steps/{step}/undo').status_code == 409
r = boss.post(f'/api/bibcat/_steps/{step}/redo'); assert r.status_code == 200 and r.json()['skipped'] == [], r.text
assert same(lib(), after), 'not as after'
# (changed since, by hand, in what the step didn't change (a note, a tag, another collection): kept, and the step's own changes undone,
# field by field; a collection the step made, renamed since by hand, left; one still holding a reference filed by hand, left too)
other = next(c['id'] for c in after['collections'].values() if c['name'] == 'Vision')
push(boss, {**item('r1', 'Purrs'), 'value': {**after['items']['r1'], 'note': 'mine', 'tags': ['cozy'], 'collections': [*after['items']['r1']['collections'], other], 'modified': 99}})
r = boss.post(f'/api/bibcat/_steps/{step}/undo').json(); assert r['skipped'] == [], r
l = lib(); r1 = l['items']['r1']
assert r1['note'] == 'mine' and r1['tags'] == ['cozy'] and sorted(r1['collections']) == sorted({*before['items']['r1']['collections'], other}), r1
assert 'Archive' in {c['name'] for c in l['collections'].values()} and l['items']['r2']['collections'] == before['items']['r2']['collections'], l
assert boss.post(f'/api/bibcat/_steps/{step}/redo').status_code == 200
l = lib(); assert l['items']['r1']['note'] == 'mine' and set(after['items']['r1']['collections']) <= set(l['items']['r1']['collections']), l['items']['r1']
push(boss, {'kind': 'collection', 'id': cs['Now']['id'], 'value': {**l['collections'][cs['Now']['id']], 'name': 'Now!'}})
r = boss.post(f'/api/bibcat/_steps/{step}/undo').json(); whys = {x['id']: x['why'] for x in r['skipped']}
assert whys == {cs['Now']['id']: 'changed since'}, r
assert lib()['collections'][cs['Now']['id']]['name'] == 'Now!' and cs['Now']['id'] not in lib()['items']['r1']['collections'], lib()

# bibcat's skill, listed for askcat
sk = core.tools.skills(me); assert any((x.get('app'), x.get('name')) == ('bibcat', 'organize-bibcat-library') for x in sk), sk
p2 = ['new: Talks', 'file: r2 => Talks', 'move: Vision => Talks']
v2 = core.tools.card_view(me, 'bibcat', 'organize', {'plan': p2}, 'en')['view']
keep = [n for n in (lambda f: f(f, v2['blocks'][0]['nodes']))(lambda f, ns: [x for n in ns for x in [n['id'], *f(f, n.get('children') or [])]]) if not n.startswith('n')]
with core.tools.call(me, 'bibcat', 'organize', {'plan': p2}, by='test', view=v2, answer={'plan': keep}) as r: done = r.data
assert done['done']['collections_made'] == 0, done

# shared collections left out
push(boss, coll('s', 'Shared', rank=9), item('r9', 'Tails', collections=['s']))
call('share_collection', {'collection': 'Shared', 'people': ['cat']})
refused(['rename: Shared => X'], 'not-allowed', 'shared'); refused(['file: r9 => Vision'], 'not-allowed', 'shared')
# a tag named where a collection goes (a small model mixes them up): said so
push(boss, item('t9', 'Nap Theory', tags=['to-read']))
said = fails('organize', {'plan': ['out: t9 => to-read']}, 'not-found'); assert "'to-read' is a tag, not a collection: a \"tag: id, id => word\"" in said, said
said = fails('list', {'collection': 'To-read'}, 'not-found'); assert "'To-read' is a tag, not a collection: bibcat_tag" in said, said
assert 'is a tag' not in fails('list', {'collection': 'Nowhere'}, 'not-found')

# one collection split into collections inside it: outline given the collection reads only its references (46 fit one page), each with
# a few words of its abstract; the plan makes collections inside it and moves them there
topics = ['Whisker', 'Purring', 'Napping']
push(boss, coll('m', 'Mixed', rank=10), coll('m0', 'Kept', 'm'), *[item(f'mx{k:02}', f'{topics[k % 3]} Study {k}', collections=['m0' if k == 45 else 'm'],
     csl={'type': 'article-journal', 'title': f'{topics[k % 3]} Study {k}', 'abstract': f'We look at {topics[k % 3].lower()} in house cats. ' * 6}) for k in range(46)])
o = call('outline', {'collection': 'Mixed'})
assert o['total'] == 46 and len(o['references']) == 46 and 'more' not in o and 'unfiled' not in o, (o['total'], o.get('more'))
assert [c['path'] for c in o['collections']] == ['Mixed', 'Mixed/Kept'] and o['collections'][0]['references'] == 45, o['collections']
r0 = o['references'][0]; assert '| about: We look at ' in r0 and r0.endswith('id: mx00') and '…' in r0, r0
assert 'new: Mixed/Topic one' in o['then'] and 'each moves out of "Mixed"' in o['now'], o
# (filed into one inside it: moved, no "out:" needed; the card says so, a box each; what's left in it is counted for the answer)
ws = [f'mx{k:02}' for k in range(0, 45, 3)]
sp = ['new: Mixed/Whiskers', f'Mixed/Whiskers: {", ".join(ws)}', 'Mixed/Kept: mx01']
kv = core.tools.card_view(me, 'bibcat', 'organize', {'plan': sp}, 'ko'); assert kv['text'].startswith('bibcat 서재 정리하기: 새 컬렉션 1개, 참고문헌 16편 옮기기'), kv['text']
names = [c['name'] for n in kv['view']['blocks'][0]['nodes'] if n['name'] == 'Mixed' for x in n['children'] if x['name'] == 'Whiskers' for c in x['children']]
assert len(names) == 15 and names[0].endswith(' (Mixed에서 옮김)'), names
done = call('organize', {'plan': sp}, lang='ko')
assert done['not_sorted'] == {'Mixed': 29} and '"Mixed"에 29편은 그대로 두었어요' in done['say'], done
cs = own()['collections']; wid = next(c['id'] for c in cs.values() if isinstance(c, dict) and c.get('name') == 'Whiskers')
assert cs[wid]['parent'] == 'm' and all(own()['items'][x]['collections'] == [wid] for x in ws), [own()['items'][x]['collections'] for x in ws[:2]]
assert kv['text'].splitlines()[0].endswith(', "Mixed"에 29편은 그대로'), kv['text']
# (a plan of names only is refused, not shown as empty collections; "# comments" skipped; ids in quotes or brackets taken)
said = fails('organize', {'plan': ['new: Mixed/A', 'new: Mixed/B']}, 'bad-args'); assert 'only makes empty collections' in said, said
lines = core.tools.card_view(me, 'bibcat', 'organize', {'plan': ['# split Mixed', 'new: Mixed/Naps', '["Mixed/Naps: \"mx02\", [mx05]"', '"Mixed/Naps: \'mx08\'"]']}, 'en')['text']
assert lines.splitlines()[0].startswith('Organize your bibcat library: 1 new collection, 3 references moved'), lines
assert own()['items']['mx01']['collections'] == ['m0'] and own()['items']['mx02']['collections'] == ['m'] and call('outline', {'collection': 'Mixed'})['total'] == 46

print('all passed')
