"""bibcat's plugin (apps/plugin) in a CSW Studio server (corecat-server, the release pinned in pyproject.toml): found by its entry point as
the server starts, as hubcat's is; known to the server with what it answers (`add`) and the repository's version; the account's library
synced (/api/bibcat/sync); the PDFs kept as sent (only if they're the file they're named for), each account's apart, deleted; bibcat's
pages, for a server's own site, once built; and a bibcat-server 0.1's data moved in (corecat's migrate: its accounts and library, and the
plugin's from_1x: its PDFs, and what the library holds, for the report). Run: uv run python tests/test_plugin.py"""
import hashlib, json, os, pathlib, sqlite3, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
from fastapi.testclient import TestClient
from corecat import auth, config as C, migrate as M
from corecat.server import create_app
import bibcat_server.plugin as plugin

ROOT = pathlib.Path(__file__).resolve().parents[1]
version = json.loads((ROOT / 'package.json').read_text())['version']
PASSWORD = 'correct horse'

data = tempfile.mkdtemp()
c = TestClient(create_app(C.load(data)), follow_redirects=False, client=('127.0.0.1', 50000))  # (the apps installed: by entry point)
said = c.get('/api/core/hello').json(); assert said['apps'].get('bibcat') == ['add'], said
assert plugin.app.name == 'bibcat' and list(plugin.app.caps) == ['add']
assert len(plugin.app.steps) == 2  # (the messages table made, then dropped: corecat's mail has them)
assert plugin.app.version in (version, version.replace('-', '.')), (plugin.app.version, version)  # (2.0.0-dev as Python writes it: 2.0.0.dev0)
c.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD})
apps = {a['name']: a for a in c.get('/api/core/admin/info').json()['apps']}; assert apps.get('bibcat', {}).get('on'), apps
assert c.get('/api/bibcat/anything').status_code == 404
# the library, synced by the server's engine
assert c.get('/api/bibcat/sync/state').status_code == 200
# the PDFs: kept as sent, if they're what they're named for; listed; the same one again left as it is; deleted; no one else's
pdf = b'%PDF-1.7 a paper'; h = hashlib.sha256(pdf).hexdigest()
assert c.put(f'/api/bibcat/files/{h}', content=pdf).json() == {'hash': h, 'bytes': len(pdf)}
assert c.get(f'/api/bibcat/files/{h}').content == pdf
assert c.put(f'/api/bibcat/files/{h}', content=pdf).json() == {'hash': h, 'bytes': len(pdf)}
assert c.get('/api/bibcat/files').json() == {'files': [{'hash': h, 'bytes': len(pdf)}]}
assert c.put('/api/bibcat/files/' + 'a' * 64, content=pdf).status_code == 400  # (not the file it's named for)
assert c.put('/api/bibcat/files/not-a-hash', content=pdf).status_code == 400
assert (pathlib.Path(data) / 'bibcat' / 'files' / '1' / h).is_file()
c.post('/api/core/admin/users', json={'username': 'cat', 'password': PASSWORD})
other = TestClient(c.app, follow_redirects=False, client=('127.0.0.1', 50001)); other.post('/api/core/login', json={'username': 'cat', 'password': PASSWORD})
assert other.get(f'/api/bibcat/files/{h}').status_code == 404 and other.get('/api/bibcat/files').json() == {'files': []}
assert c.delete(f'/api/bibcat/files/{h}').json() == {'ok': True} and c.get(f'/api/bibcat/files/{h}').status_code == 404 and c.get('/api/bibcat/files').json() == {'files': []}
# a PDF in a shared collection: the others in it may have it (the share's data names it), no one else may, hash or not
shared = b'%PDF-1.7 shared paper'; sh = hashlib.sha256(shared).hexdigest()
assert c.put(f'/api/bibcat/files/{sh}', content=shared).status_code == 200
assert other.get(f'/api/bibcat/files/{sh}').status_code == 404  # (not shared yet)
body = {'items': [{'id': 'r1', 'csl': {'title': 'Shared'}, 'collections': ['k1'], 'files': [{'hash': sh, 'name': 'shared.pdf', 'size': len(shared)}]}],
        'collections': [{'id': 'k1', 'name': 'Together', 'parent': None}]}
sid = c.post('/api/bibcat/sync/shares', json={'root': 'k1', 'body': body, 'name': 'Together'}).json()['id']
c.post(f'/api/bibcat/shares/{sid}/invites', json={'username': 'cat', 'role': 'viewer'}).raise_for_status()
invite = [m for m in other.get('/api/bibcat/mail').json()['mail'] if m['kind'] == 'invite'][0]
other.post(f"/api/bibcat/mail/{invite['id']}/answer", json={'accept': True}).raise_for_status()
assert other.get(f'/api/bibcat/files/{sh}').content == shared
c.post('/api/core/admin/users', json={'username': 'dog', 'password': 'correct horse'})
stranger = TestClient(c.app, follow_redirects=False, client=('127.0.0.1', 50003)); stranger.post('/api/core/login', json={'username': 'dog', 'password': 'correct horse'})
assert stranger.get(f'/api/bibcat/files/{sh}').status_code == 404
# references sent to another account: corecat's app mail, in their mailbox (not anyone else's), answered 'added' as they add them
works = [{'type': 'article-journal', 'title': 'Attention Is All You Need', 'DOI': '10.5555/3295222.3295349'}]
assert c.post('/api/bibcat/mail/send', json={'to': 'nobody', 'body': {'works': works}}).status_code == 404
said = c.post('/api/bibcat/mail/send', json={'to': 'cat', 'body': {'works': works}, 'note': '읽어 보세요'}).json(); assert said['ok'], said
assert [m for m in c.get('/api/bibcat/mail').json()['mail'] if m['kind'] == 'app'] == []
m = [m for m in other.get('/api/bibcat/mail').json()['mail'] if m['kind'] == 'app'][0]
assert m['from']['username'] == 'boss' and m['body'] == {'works': works} and m['note'] == '읽어 보세요' and m['answer'] is None, m
assert other.post(f"/api/bibcat/mail/{m['id']}/answer", json={'answer': 'added'}).json()['answer'] == 'added'
web = plugin._web(); assert web is None or (web / 'index.html').is_file(), web

# a bibcat-server 0.1's data folder (its database, as its schema was, in part; its PDFs beside it), moved into a new server
old = pathlib.Path(tempfile.mkdtemp()) / '.bibcat'; (old / 'files' / '7').mkdir(parents=True)
db = sqlite3.connect(old / 'bibcat.db')
db.executescript('''
create table users (id integer primary key, username text not null unique collate nocase, password text not null, admin integer not null default 0,
  disabled integer not null default 0, created_at real not null, last_seen real, space text, name text);
create table sync_ops (user_id integer not null, seq integer not null, op_id text not null, device text, at real not null, body text not null,
  primary key (user_id, seq), unique (user_id, op_id));
create table sync_snapshots (user_id integer primary key, seq integer not null, at real not null, body text not null);
''')
db.execute('insert into users (id, username, password, admin, created_at, space) values (7, ?, ?, 1, ?, ?)', ('erin', auth.hash_password(PASSWORD), time.time(), 'sp-erin'))
db.execute('insert into sync_snapshots values (7, 1, 0, ?)', (json.dumps({'items': [
    {'id': 'r1', 'csl': {'title': 'One'}, 'files': [{'hash': h, 'name': 'one.pdf', 'size': len(pdf)}]}, {'id': 'r2', 'csl': {'title': 'Two'}, 'files': []},
    {'id': 'r3', 'csl': {'title': 'Gone'}, 'trashed': 5, 'files': []}], 'collections': [{'id': 'k1', 'name': 'Thesis', 'parent': None}]}),))
db.execute('insert into sync_ops values (7, 2, ?, ?, 0, ?)', ('o2', 'd', json.dumps({'kind': 'item', 'id': 'r2', 'value': None})))
db.execute('insert into sync_ops values (7, 3, ?, ?, 0, ?)', ('o3', 'd', json.dumps({'kind': 'collection', 'id': 'k2', 'value': {'id': 'k2', 'name': 'Reading', 'parent': None}})))
db.commit(); db.close()
(old / 'files' / '7' / h).write_bytes(pdf)
(old / 'files' / '9').mkdir(); (old / 'files' / '9' / h).write_bytes(pdf)  # (an account the database hasn't: left)
new = pathlib.Path(tempfile.mkdtemp())
dry = M.run(new / 'corecat.db', [('bibcat', old)], [plugin.app], dry=True)
assert dry['holds']['bibcat'] == {'references': 1, 'in the trash': 1, 'collections': 2, 'attached PDFs': 1}, dry['holds']
assert dry['moved'].get('bibcat: files') == 1 and not (new / 'bibcat').exists(), dry['moved']  # (only looked at)
rep = M.run(new / 'corecat.db', [('bibcat', old)], [plugin.app])
assert rep['accounts'] == 1 and rep['moved'].get('bibcat: files') == 1, rep
moved = TestClient(create_app(C.load(str(new))), follow_redirects=False, client=('127.0.0.1', 50002))
moved.post('/api/core/login', json={'username': 'erin', 'password': PASSWORD}).raise_for_status()
s = moved.get('/api/bibcat/sync/state').json(); assert s['snapshot']['body']['collections'][0]['name'] == 'Thesis' and len(s['ops']) == 2, s
assert moved.get('/api/bibcat/files').json()['files'] == [{'hash': h, 'bytes': len(pdf)}] and moved.get(f'/api/bibcat/files/{h}').content == pdf
print('all passed')
