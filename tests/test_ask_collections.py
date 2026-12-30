"""bibcat's tools for arranging collections (task 62): rename, move, merge, remove an empty one; cards, refusals, and shared collections
(a shared top moves by the account's own stub; nothing crosses bundles; a viewer changes nothing in it). Invented papers.
Run: uv run python tests/test_ask_collections.py"""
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


kinds = {s.name: s.kind for s in core.tools.list(me, apps=['bibcat'])}
assert all(kinds[n] == 'change' for n in ('rename_collection', 'move_collection', 'merge_collection', 'remove_collection')) and kinds['outline'] == 'read', kinds
lib = lambda who='boss': tools.library_all(core, user(who)['id'])
cols = lambda who='boss': lib(who)['collections']

push(boss, coll('a', 'Naps', rank=0), coll('b', 'Sleep', rank=1), coll('b1', 'Dreams', 'b'), coll('c', 'Empty', rank=2), coll('c1', 'Emptier', 'c'),
     coll('d', 'Dreams', 'a'), item('r1', 'Whisker Transformers', collections=['a']), item('r2', 'Purring at Scale', collections=['a', 'b']),
     item('r3', 'Kneading Considered Harmful', collections=['b']), item('r4', 'Old Yarn', collections=['c1'], trashed=5))

# rename: the card, a clash beside it refused, the same name nothing to change
assert card('rename_collection', {'collection': 'Naps', 'name': 'Long naps'}) == 'Rename the collection "Naps" in your bibcat library to "Long naps"'
assert card('rename_collection', {'collection': 'Naps', 'name': 'Long naps'}, 'ko').startswith('bibcat 서재의 컬렉션 "Naps" 이름을 "Long naps"')
fails('rename_collection', {'collection': 'Naps', 'name': 'sleep'}, 'bad-args'); fails('rename_collection', {'collection': 'Naps', 'name': 'a/b'}, 'bad-args')
assert card('rename_collection', {'collection': 'Naps', 'name': 'Naps'}) == 'Nothing to change'
assert call('rename_collection', {'collection': 'Naps', 'name': 'Long naps'}) == {'id': 'a', 'name': 'Long naps'} and cols()['a']['name'] == 'Long naps'

# move: inside another (last there), to the top; not into itself or one inside it; a clash refused
fails('move_collection', {'collection': 'Sleep', 'inside': 'Sleep/Dreams'}, 'bad-args'); fails('move_collection', {'collection': 'Sleep/Dreams', 'inside': 'Long naps'}, 'bad-args')
assert card('move_collection', {'collection': 'Empty', 'inside': 'Sleep'}) == 'Move the collection "Empty" in your bibcat library inside "Sleep"'
assert call('move_collection', {'collection': 'Empty', 'inside': 'Sleep'}) == {'id': 'c', 'path': 'Sleep/Empty'}
assert cols()['c']['parent'] == 'b' and cols()['c']['rank'] == 0, cols()['c']
assert card('move_collection', {'collection': 'Sleep/Empty'}, 'ko') == 'bibcat 서재의 컬렉션 "Sleep/Empty"을(를) 맨 위로 옮기기'
call('move_collection', {'collection': 'Sleep/Empty'}); assert cols()['c']['parent'] is None and cols()['c']['rank'] == 2, cols()['c']
assert card('move_collection', {'collection': 'Empty'}) == 'Nothing to change'

# remove: only an empty one (those in the trash don't count, and are taken out); one with references refused, saying so
msg = fails('remove_collection', {'collection': 'Sleep'}, 'bad-args'); assert 'not empty: 2 references' in msg and 'merge' in msg, msg
assert card('remove_collection', {'collection': 'Empty'}) == 'Remove the empty collection "Empty" from your bibcat library (and the 1 empty ones inside it)'
assert sorted(call('remove_collection', {'collection': 'Empty'})['removed']) == ['Emptier', 'Empty']
assert 'c' not in cols() and 'c1' not in cols() and lib()['items']['r4']['collections'] == [], lib()['items']['r4']

# merge: its references into the other (once), the ones inside it moved there, it gone; nothing out of the library
msg = fails('merge_collection', {'collection': 'Sleep', 'into': 'Long naps'}, 'bad-args'); assert "'Dreams'" in msg, msg
call('rename_collection', {'collection': 'Long naps/Dreams', 'name': 'Daydreams'})
text = card('merge_collection', {'collection': 'Sleep', 'into': 'Long naps'})
assert text.splitlines() == ['Merge the collection "Sleep" into "Long naps" in your bibcat library:', '- Put its 2 references in "Long naps" (1 there already)',
                             '- Move the 1 collections inside it into "Long naps": "Dreams"', '- Then remove "Sleep" (its references stay in the library)'], text
fails('merge_collection', {'collection': 'Sleep', 'into': 'Sleep/Dreams'}, 'bad-args'); fails('merge_collection', {'collection': 'Sleep', 'into': 'Sleep'}, 'bad-args')
done = call('merge_collection', {'collection': 'Sleep', 'into': 'Long naps'})
assert done == {'merged': 'Sleep', 'into': 'Long naps', 'references': 2, 'collections_moved': ['Dreams']}, done
l = lib(); assert 'b' not in l['collections'] and l['collections']['b1']['parent'] == 'a', l['collections']
assert l['items']['r2']['collections'] == ['a'] and l['items']['r3']['collections'] == ['a'] and len([i for i in l['items'].values() if not i.get('trashed')]) == 3

# shared: a collection's top moves by the stub, among one's own only; nothing moves across bundles; a viewer changes nothing inside
push(boss, coll('s', 'Shared cats', rank=3), coll('s1', 'Kittens', 's'), item('r5', 'Tails All the Way Down', collections=['s1']))
sid = call('share_collection', {'collection': 'Shared cats', 'people': ['dog'], 'role': 'viewer'})['share']
accept(dog)
call('move_collection', {'collection': 'Shared cats', 'inside': 'Long naps'})
assert own()['collections']['s']['parent'] == 'a' and own()['collections']['s']['stub'] and own()['collections']['s']['share'] == sid, own()['collections']['s']
assert cols()['s']['parent'] == 'a'
fails('move_collection', {'collection': 'Long naps/Dreams', 'inside': 'Shared cats'}, 'not-allowed')
fails('move_collection', {'collection': 'Kittens'}, 'not-allowed'); fails('move_collection', {'collection': 'Kittens', 'inside': 'Long naps'}, 'not-allowed')
fails('merge_collection', {'collection': 'Shared cats', 'into': 'Long naps'}, 'not-allowed'); fails('remove_collection', {'collection': 'Shared cats'}, 'not-allowed')
fails('merge_collection', {'collection': 'Kittens', 'into': 'Long naps'}, 'not-allowed')
call('rename_collection', {'collection': 'Kittens', 'name': 'Kits'}); assert cols('dog')['s1']['name'] == 'Kits', cols('dog')
fails('rename_collection', {'collection': 'Kits', 'name': 'Cubs'}, 'not-allowed', who=user('dog'))
call('move_collection', {'collection': 'Shared cats'}, who=user('dog')); assert cols('dog')['s']['parent'] is None

# outline: the tree on the first page, each reference in brief, by pages; the trash left out
o = call('outline', {})
assert o['total'] == 4 and 'more' not in o and o['unfiled'] == 0, o
assert {c['path']: c['references'] for c in o['collections']} == {'Long naps': 3, 'Long naps/Daydreams': 0, 'Long naps/Dreams': 0, 'Long naps/Shared cats': 0, 'Long naps/Shared cats/Kits': 1}, o['collections']
assert next(c for c in o['collections'] if c['path'] == 'Long naps/Shared cats')['shared'] == 'owner'
r = next(x for x in o['references'] if 'Purring at Scale' in x); assert r == 'Purring at Scale | in: Long naps | id: r2', r
assert 'bibcat_organize' in o['now'], o
two = call('outline', {'offset': 1, 'limit': 2}); assert len(two['references']) == 2 and 'collections' not in two and two['more'].startswith('1 more') and 'now' not in two, two
print('all passed')
