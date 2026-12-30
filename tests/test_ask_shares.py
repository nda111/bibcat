"""bibcat's tools and shared collections (corecat 1.11): share_collection shares as the page does (the collection and those inside it,
the references filed only there moved, those filed elsewhere too copied, a stub in the account's own data) and asks people in; the tools
read and change what's shared as its page would (a viewer: nothing changed); send mails references, marked "Sent with askcat"; a share's people (corecat 1.13): who's in it, a role changed (one step),
removed, left, an invite taken back, the share ended; the mailbox read, an invite answered.
Invented papers. Run: uv run python tests/test_ask_shares.py"""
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
assert kinds['share_collection'] == 'lasting' and kinds['send'] == 'lasting', kinds

push(boss, coll('k0', 'Projects', rank=2), coll('k1', 'Thesis', 'k0', rank=5), coll('k2', 'Cats', 'k1'), coll('k3', 'Other'),
     item('r1', 'Whisker Transformers', collections=['k2']), item('r2', 'Purring at Scale', collections=['k2', 'k3']),
     item('r3', 'Kneading Considered Harmful', collections=['k3']), item('r4', 'Tails All the Way Down'))

# share_collection: the card says what goes and who's asked; then as the page does it
args = {'collection': 'Thesis', 'people': ['cat'], 'role': 'editor'}
assert card('share_collection', args).splitlines() == ['Share the collection "Thesis" from your bibcat library: it and 1 collection inside, 2 references (1 also filed elsewhere: copied)',
                                                       "Ask @cat to join as editors: an invite in each one's bibcat mailbox"], card('share_collection', args)
assert card('share_collection', args, 'ko').startswith('bibcat 서재의 "Thesis" 컬렉션 공유하기: 안의 컬렉션 1개와 참고문헌 2개')
fails('share_collection', {'collection': 'Thesis', 'people': ['nobody']}, 'not-found'); fails('share_collection', {'collection': 'Thesis', 'people': ['boss']}, 'bad-args')
done = call('share_collection', args); sid = done['share']
assert done == {'share': sid, 'collection': 'Thesis', 'started': True, 'asked': ['cat'], 'role': 'editor'}, done
mine = own()
assert mine['collections']['k1'] == {'id': 'k1', 'name': 'Thesis', 'parent': 'k0', 'added': 1, 'rank': 5, 'share': sid, 'stub': True}, mine['collections']['k1']
assert 'k2' not in mine['collections'] and 'r1' not in mine['items'] and mine['items']['r2']['collections'] == ['k3'], mine
data = core.share_read(me['id'], 'bibcat', sid); its, cs = tools._fold(data['copy'], data['ops'])
assert cs['k1']['parent'] is None and 'rank' not in cs['k1'] and cs['k2']['parent'] == 'k1' and set(its) - {'r1'} and its['r1']['collections'] == ['k2'], (its, cs)
copy = next(i for i in its.values() if i['id'] != 'r1'); assert copy['csl']['title'] == 'Purring at Scale' and copy['collections'] == ['k2'] and 'share' not in copy, copy

# read as the page shows it: the shared root where the stub puts it, its references found
tree = call('collections', {})
projects = next(c for c in tree['collections'] if c['name'] == 'Projects'); assert projects['inside'][0]['shared'] == {'role': 'owner', 'name': 'Thesis'} and projects['inside'][0]['path'] == 'Projects/Thesis', projects
assert {r['id'] for r in call('list', {'collection': 'Thesis'})['references']} == {'r1', copy['id'][:8]}
assert call('get', {'id': 'r1'})['in_shared_collection'] == 'Thesis'

# changes to what's shared go to the share; filing across: moved (unfiled, the account's own) or copied; out of the last shared one: back
call('update', {'id': 'r1', 'field': 'title', 'value': 'Whisker Transformers, Revisited'})
assert tools._fold(*(lambda d: (d['copy'], d['ops']))(core.share_read(me['id'], 'bibcat', sid)))[0]['r1']['csl']['title'] == 'Whisker Transformers, Revisited'
assert '(shared: the others in it see this)' in card('file', {'ids': ['r4'], 'collection': 'Cats'})
got = call('file', {'ids': ['r4', 'r3'], 'collection': 'Cats'}); assert [x.get('how') for x in got['changed']] == ['moved', 'copied'], got
mine, its = own(), tools._fold(*(lambda d: (d['copy'], d['ops']))(core.share_read(me['id'], 'bibcat', sid)))[0]
assert 'r4' not in mine['items'] and its['r4']['collections'] == ['k2'] and mine['items']['r3']['collections'] == ['k3'] and sum(i['csl']['title'] == 'Kneading Considered Harmful' for i in its.values()) == 1
got = call('file', {'ids': ['r4'], 'collection': 'Cats', 'out': True}); assert got['changed'][0]['how'] == 'back in your own library', got
assert own()['items']['r4']['collections'] == [] and 'share' not in own()['items']['r4'] and 'r4' not in tools._fold(*(lambda d: (d['copy'], d['ops']))(core.share_read(me['id'], 'bibcat', sid)))[0]
made = call('make_collection', {'name': 'Kittens', 'inside': 'Cats'}); assert tools._fold(*(lambda d: (d['copy'], d['ops']))(core.share_read(me['id'], 'bibcat', sid)))[1][made['id']]['parent'] == 'k2'

# others: an editor changes it; a viewer reads it only; only the owner asks people in
accept(cat)
assert call('find', {'words': 'revisited'}, who=user('cat'))['references'][0]['id'] == 'r1'
call('tag', {'ids': ['r1'], 'tags': ['cat read']}, who=user('cat'))
fails('share_collection', {'collection': 'Thesis', 'people': ['dog']}, 'not-allowed', who=user('cat'))
fails('share_collection', {'collection': 'Thesis'}, 'bad-args')
assert call('share_collection', {'collection': 'Thesis', 'people': ['dog']}) == {'share': sid, 'collection': 'Thesis', 'asked': ['dog'], 'role': 'viewer'}
accept(dog)
assert call('get', {'id': 'r1'}, who=user('dog'))['tags'] == ['cat read']
assert 'view only' in fails('update', {'id': 'r1', 'field': 'title', 'value': 'Mine'}, 'not-allowed', who=user('dog'))
fails('trash', {'ids': ['r1']}, 'not-allowed', who=user('dog')); fails('make_collection', {'name': 'X', 'inside': 'Thesis'}, 'not-allowed', who=user('dog'))
fails('file', {'ids': ['r1'], 'collection': 'Cats', 'out': True}, 'not-allowed', who=user('dog'))
assert call('share_collection', {'collection': 'Thesis', 'people': ['cat']})['not_asked'][0]['username'] == 'cat'

# send: the card names who and what; the mail carries each one's CSL, marked
args = {'ids': ['r2', 'r3'], 'to': 'dog', 'note': 'For Friday.'}
assert card('send', args).splitlines() == ['Send 2 references to @dog by bibcat mail (marked "Sent with askcat"):', '- Purring at Scale', '- Kneading Considered Harmful', 'Note: For Friday.'], card('send', args)
assert call('send', args)['to'] == 'dog'
m = next(x for x in dog.get('/api/bibcat/mail').json()['mail'] if x['kind'] == 'app')
assert m.get('via') == 'test' and [w['title'] for w in m['body']['works']] == ['Purring at Scale', 'Kneading Considered Harmful'] and m['note'] == 'For Friday.', m
fails('send', {'ids': ['r2'], 'to': 'nobody'}, 'not-found'); fails('send', {'ids': ['r2'], 'to': 'boss'}, 'bad-args'); fails('send', {'ids': [], 'to': 'dog'}, 'bad-args')

# a share's people: who's in it; a role changed and undone (one step); its card
got = call('share_people', {'collection': 'Thesis'}); assert got['your_role'] == 'owner' and {m['username']: m['role'] for m in got['members']} == {'boss': 'owner', 'cat': 'editor', 'dog': 'viewer'}, got
assert card('share_role', {'collection': 'Thesis', 'person': 'dog', 'role': 'editor'}) == 'Make @dog editor of the shared collection "Thesis" (now: viewer)', card('share_role', {'collection': 'Thesis', 'person': 'dog', 'role': 'editor'})
with core.tools.call(me, 'bibcat', 'share_role', {'collection': 'Thesis', 'person': 'dog', 'role': 'editor'}, by='test') as r: step = r.undo.id; assert r.data['was'] == 'viewer'
assert {m['username']: m['role'] for m in call('share_people', {'collection': 'Thesis'})['members']}['dog'] == 'editor'
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and r.json()['skipped'] == [], r.text
assert {m['username']: m['role'] for m in call('share_people', {'collection': 'Thesis'})['members']}['dog'] == 'viewer'
assert 'only its owner' in fails('share_people_change', {'collection': 'Thesis', 'do': 'end'}, 'not-allowed', who=user('cat')).lower()
# the mailbox: dog's mail (the references sent, an invite answered); a new invite, declined; another, accepted
eel = account('eel', 50003)
call('share_collection', {'collection': 'Thesis', 'people': ['eel']})
mail = call('mailbox', {}, who=user('eel'))['mail']; inv = next(m for m in mail if m['kind'] == 'invite')
assert inv['collection'] == 'Thesis' and inv['answer'] == 'not yet' and inv['from'] == 'boss', inv
refs = next(m for m in call('mailbox', {}, who=user('dog'))['mail'] if m['kind'] == 'references'); assert [x['title'] for x in refs['references']] == ['Purring at Scale', 'Kneading Considered Harmful'] and refs['note'] == 'For Friday.', refs
assert card('answer_invite', {'id': inv['id'], 'accept': False}, who=user('eel')) == 'Decline boss\'s invite to the shared collection "Thesis"', card('answer_invite', {'id': inv['id'], 'accept': False}, who=user('eel'))
call('answer_invite', {'id': inv['id'], 'accept': False}, who=user('eel')); assert 'declined already' in fails('answer_invite', {'id': inv['id'], 'accept': True}, 'bad-args', who=user('eel'))
call('share_collection', {'collection': 'Thesis', 'people': ['eel']})
# (an invite taken back, unanswered)
assert 'eel' in [m['username'] for m in call('share_people', {'collection': 'Thesis'})['invited']]
call('share_people_change', {'collection': 'Thesis', 'do': 'cancel_invite', 'person': 'eel'}); assert call('share_people', {'collection': 'Thesis'})['invited'] == []
# removed; left (gone from their library); ended for everyone (the references stay, the owner's own, unfiled)
call('share_people_change', {'collection': 'Thesis', 'do': 'remove', 'person': 'dog'}); assert 'dog' not in [m['username'] for m in call('share_people', {'collection': 'Thesis'})['members']]
assert 'hand it on first' in fails('share_people_change', {'collection': 'Thesis', 'do': 'leave'}, 'bad-args')
assert card('share_people_change', {'collection': 'Thesis', 'do': 'leave'}, who=user('cat')).startswith('Leave the shared collection "Thesis"')
call('share_people_change', {'collection': 'Thesis', 'do': 'leave'}, who=user('cat')); assert not any(c.get('name') == 'Thesis' or c.get('stub') for c in tools.library_all(core, user('cat')['id'])['collections'].values())
assert card('share_people_change', {'collection': 'Thesis', 'do': 'end'}).startswith('Stop sharing "Thesis" with everyone')
call('share_people_change', {'collection': 'Thesis', 'do': 'end'}); assert [m['username'] for m in call('share_people', {'collection': 'Thesis'})['members']] == ['boss']
assert any(c.get('name') == 'Cats' for c in tools.library_all(core, me['id'])['collections'].values())
print('ok')
