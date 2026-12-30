"""bibcat's plugin (apps/plugin) in a CSW Studio server (corecat-server, the release pinned in pyproject.toml): found by its entry point as
the server starts, as hubcat's is; known to the server with what it answers (`add`) and the repository's version; the account's library
synced (/api/bibcat/sync); the PDFs kept as sent (only if they're the file they're named for), each account's apart, deleted; bibcat's
pages, for a server's own site, once built; and a bibcat-server 0.1's data moved in (corecat's migrate: its accounts and library, and the
plugin's from_1x: its PDFs, and what the library holds, for the report). Run: uv run python tests/test_plugin.py"""
import hashlib, json, os, pathlib, sqlite3, tempfile, time
from concurrent.futures import ThreadPoolExecutor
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
said = c.get('/api/core/hello').json(); assert said['apps'].get('bibcat') == ['add', 'add-once', 'collections'], said
assert plugin.app.name == 'bibcat' and list(plugin.app.caps) == ['add', 'add-once', 'collections']
assert len(plugin.app.steps) == 3  # (the messages table made, then dropped: corecat's mail has them; bibcat_moved (2.1))
assert plugin.app.version in (version, version.replace('-', '.')), (plugin.app.version, version)  # (2.0.0-dev as Python writes it: 2.0.0.dev0)
c.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD})
apps = {a['name']: a for a in c.get('/api/core/admin/info').json()['apps']}; assert apps.get('bibcat', {}).get('on'), apps
assert c.get('/api/bibcat/anything').status_code == 404
# the library, synced by the server's engine
assert c.get('/api/bibcat/sync/state').status_code == 200
# OpenReview asked for a title, for the reference check: only the title sent, its notes as the check reads them, kept a while; a signed-in
# account only; nothing real asked (the search's answer is the test's)
sent = []
NOTE = {'id': 'n1', 'forum': 'f1', 'pdate': 1700000000000, 'content': {'title': {'value': 'Counting Whiskers at Scale'}, 'authors': {'value': ['Ilse Marrow', 'Dev Kol']}, 'venue': {'value': 'ICLR 2024 poster'}, 'venueid': {'value': 'ICLR.cc/2024/Conference'}}}
real = plugin._or_get; ask_for = lambda title, **more: c.get('/api/bibcat/openreview', params={'title': title, **more})
OLD = {'id': 'n0', 'forum': 'f0', 'content': {'title': 'Older Whiskers', 'authors': ['Iris Wren'], 'venue': 'ICLR 2021 Poster', 'venueid': 'ICLR.cc/2021/Conference'}}  # (as the older search has it: plain values)
plugin._or_get = lambda which, params: (sent.append((which, dict(params))), (200, {'notes': [NOTE, {'content': {}}] if which == 'newer' else [OLD]}))[1]
try:
    W = {'id': 'f1', 'title': 'Counting Whiskers at Scale', 'authors': ['Ilse Marrow', 'Dev Kol'], 'year': 2024, 'venue': 'ICLR 2024 poster', 'venueid': 'ICLR.cc/2024/Conference', 'doi': ''}
    got = ask_for('Counting  Whiskers at Scale', year=2023).json(); assert got == {'works': [W]}, got
    assert len(sent) == 1 and sent[0][0] == 'newer' and sent[0][1]['term'] == 'Counting Whiskers at Scale' and set(sent[0][1]) == {'term', 'type', 'content', 'source', 'limit'}, sent
    assert ask_for('counting whiskers at scale').json() == got and len(sent) == 1  # (kept)
    assert ask_for('ab').status_code == 400
    # none called so in the newer: the older asked too, and first; not for a work from after it
    got = ask_for('Older whiskers', year=2021).json()['works']; assert [w['title'] for w in got] == ['Older Whiskers', 'Counting Whiskers at Scale'] and got[0]['year'] == 2021 and got[0]['authors'] == ['Iris Wren'], got
    n = len(sent); ask_for('Newest whiskers', year=2025); assert [w for w, _ in sent[n:]] == ['newer'], sent[n:]
    # no more than it allows in a minute: how long to wait, said
    said = [ask_for(f'Whisker matter {k}', year=2020) for k in range(6)]; assert [r.status_code for r in said] == [200] * 4 + [429] * 2 and 0 < said[-1].json()['detail']['wait'] <= 62, [r.status_code for r in said]
    plugin._or_asked['newer'].clear(); plugin._or_get = lambda which, params: (503, {})
    assert ask_for('Another paper entirely').status_code == 502
    def down(which, params): raise OSError('no network')
    plugin._or_get = down; assert ask_for('Yet another paper').status_code == 502
    nobody = TestClient(c.app, follow_redirects=False, client=('127.0.0.1', 50009)); assert nobody.get('/api/bibcat/openreview', params={'title': 'Counting Whiskers at Scale'}).status_code == 401
finally:
    plugin._or_get = real
# a paper's PDF as published, for Find PDF: from a few sites only, each redirect checked too, only a PDF, so many a minute, signed in only;
# CVF's found by title and first author in the year's list, on one page or day by day (nothing real asked: the sites are the test's)
import io
LIST = lambda *of: ''.join(f'<dt class="ptitle"><br><a href="content/html/{n}.html">{t}</a></dt><dd><input type="hidden" name="{q}" value="{who}"></dd><dd>[<a href="content/papers/{n}_paper.pdf">pdf</a>]</dd>' for t, who, q, n in of)
CVF, seen = 'https://openaccess.thecvf.com', []
WEB = {f'{CVF}/CVPR2016': (200, '', LIST(('Deep Purring &amp; Napping', 'Ilse Márrow', 'query', 'a'), ('Deep Purring &amp; Napping', 'Dev Kol', 'query', 'b')).encode()),
       f'{CVF}/CVPR2018': (200, '', b'<a href="CVPR2018.py?day=2018-06-19">x</a><a href="CVPR2018.py?day=2018-06-20">y</a>'), f'{CVF}/CVPR2018.py?day=2018-06-19': (200, '', LIST(('One', 'A B', 'query', 'c')).encode()), f'{CVF}/CVPR2018.py?day=2018-06-20': (200, '', LIST(('Twofold Tails', 'Oren Vale', 'query', 'd')).encode()),
       f'{CVF}/CVPR2022': (200, '', b'<a href="/CVPR2022?day=all">all</a>'), f'{CVF}/CVPR2022?day=all': (200, '', LIST(('Wide Whiskers', 'Iris Wren', 'query_author', 'e')).encode()), f'{CVF}/CVPR2023': (503, '', b''),
       f'{CVF}/a.pdf': (200, '', b'%PDF-1.5 as published'), f'{CVF}/page.pdf': (200, '', b'<html>not one'), f'{CVF}/moved.pdf': (302, '/a.pdf', b''), f'{CVF}/away.pdf': (302, 'http://127.0.0.1:8080/x.pdf', b''), f'{CVF}/off.pdf': (301, 'https://elsewhere.example.org/x.pdf', b''), f'{CVF}/round.pdf': (302, '/round.pdf', b'')}
opened = plugin._paper_open; plugin._paper_open = lambda url, timeout: (seen.append(url), (lambda w: (w[0], w[1], io.BytesIO(w[2])))(WEB.get(url, (404, '', b''))))[1]
try:
    at = lambda title, first, year, conf='CVPR': c.get('/api/bibcat/cvf', params={'title': title, 'first': first, 'conf': conf, 'year': year})
    assert at('Deep purring & napping', 'Marrow', 2016).json() == {'pdf': f'{CVF}/content/papers/a_paper.pdf'} and at('Deep Purring & Napping', 'Kol', 2016).json() == {'pdf': f'{CVF}/content/papers/b_paper.pdf'}
    assert seen == [f'{CVF}/CVPR2016'] and at('Deep Purring & Napping', 'Nobody', 2016).json() == at('Deep Purring', 'Kol', 2016).json() == {'pdf': None}, seen  # (the list kept)
    assert at('Twofold Tails', 'Vale', 2018).json() == {'pdf': f'{CVF}/content/papers/d_paper.pdf'} and at('Wide Whiskers', 'Wren', 2022).json() == {'pdf': f'{CVF}/content/papers/e_paper.pdf'}
    assert at('Wide Whiskers', 'Wren', 2023).status_code == 502 and at('Wide Whiskers', 'Wren', 2021).json() == {'pdf': None}
    n = len(seen); assert at('Wide Whiskers', 'Wren', 2022, '../x').json() == at('Wide Whiskers', 'Wren', 1999).json() == {'pdf': None} and len(seen) == n
    plugin._paper_asked.clear(); get = lambda url: c.get('/api/bibcat/paper', params={'url': url})
    r = get(f'{CVF}/a.pdf'); assert r.status_code == 200 and r.content == b'%PDF-1.5 as published' and r.headers['content-type'] == 'application/pdf' and 'attachment' in r.headers['content-disposition'], r.headers
    assert get(f'{CVF}/moved.pdf').content == r.content
    n = len(seen); bad = ['http://openaccess.thecvf.com/a.pdf', 'https://elsewhere.example.org/a.pdf', 'https://openaccess.thecvf.com.example.org/a.pdf', 'https://openaccess.thecvf.com:8080/a.pdf', 'https://openaccess.thecvf.com@127.0.0.1/a.pdf', 'https://me@openaccess.thecvf.com/a.pdf', 'file:///etc/passwd', 'https://127.0.0.1/a.pdf', '']
    assert [get(u).status_code for u in bad] == [400] * len(bad) and len(seen) == n, seen[n:]
    assert [get(f'{CVF}/{p}.pdf').status_code for p in ('away', 'off', 'page', 'round', 'none')] == [502] * 4 + [404] and all(u.startswith(CVF) for u in seen), seen
    limit, plugin.MAX_PAPER = plugin.MAX_PAPER, 8; assert get(f'{CVF}/a.pdf').status_code == 502; plugin.MAX_PAPER = limit
    assert 429 in [get(f'{CVF}/a.pdf').status_code for _ in range(21)]
    assert nobody.get('/api/bibcat/paper', params={'url': f'{CVF}/a.pdf'}).status_code == nobody.get('/api/bibcat/cvf').status_code == 401
finally:
    plugin._paper_open = opened; plugin._paper_asked.clear(); plugin._cvf_known.clear()
# the PDFs: kept as sent, if they're what they're named for; listed; the same one again left as it is; deleted; no one else's
pdf = b'%PDF-1.7 a paper'; h = hashlib.sha256(pdf).hexdigest()
assert c.put(f'/api/bibcat/files/{h}', content=pdf).json() == {'hash': h, 'bytes': len(pdf)}
assert c.get(f'/api/bibcat/files/{h}').content == pdf
assert c.put(f'/api/bibcat/files/{h}', content=pdf).json() == {'hash': h, 'bytes': len(pdf)}
# (kept in the storage too (2.1), in the person's files: as no reference names it yet, by its hash, in AppData/bibcat/Not linked)
listed = c.get('/api/bibcat/files').json()['files']; assert [{k: v for k, v in f.items() if k != 'node'} for f in listed] == [{'hash': h, 'bytes': len(pdf)}], listed
node = c.get(f"/api/bibcat/store/{listed[0]['node']}").json(); assert node['name'] == f'{h[:12]}.pdf' and [x['name'] for x in node['path']][-3:] == ['AppData', 'bibcat', 'Not linked'], node
assert c.put('/api/bibcat/files/' + 'a' * 64, content=pdf).status_code == 400  # (not the file it's named for)
assert c.put('/api/bibcat/files/not-a-hash', content=pdf).status_code == 400
assert (pathlib.Path(data) / 'bibcat' / 'files' / '1' / h).is_file()
c.post('/api/core/admin/users', json={'username': 'cat', 'password': PASSWORD})
other = TestClient(c.app, follow_redirects=False, client=('127.0.0.1', 50001)); other.post('/api/core/login', json={'username': 'cat', 'password': PASSWORD})
assert other.get(f'/api/bibcat/files/{h}').status_code == 404 and other.get('/api/bibcat/files').json() == {'files': []}
# (deleted the 2.0 way: that copy only; the file in the storage stays, not even in the trash: it may be the person's own)
assert c.delete(f'/api/bibcat/files/{h}').json() == {'ok': True} and not (pathlib.Path(data) / 'bibcat' / 'files' / '1' / h).exists()
assert c.get(f'/api/bibcat/files/{h}').content == pdf
assert c.get('/api/bibcat/store/trash').json()['nodes'] == [] and c.get(f"/api/bibcat/store/{listed[0]['node']}").status_code == 200
# one only in the storage (uploaded by a 2.1 page): read by the old route too, as 2.0 pages and the extension ask
up = b'%PDF-1.7 uploaded by 2.1'; uh = hashlib.sha256(up).hexdigest()
store = c.app.state.core.store; un = store.ingest(1, 'bibcat', up, 'From 2.1.pdf', type='application/pdf')
assert c.get(f'/api/bibcat/files/{uh}').content == up and {'hash': uh, 'bytes': len(up), 'node': un['id']} in c.get('/api/bibcat/files').json()['files']
assert other.get(f'/api/bibcat/files/{uh}').status_code == 404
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
# (and one boss has only in the storage, named in the share: cat has it too)
body2 = {**body, 'items': [*body['items'], {'id': 'r2', 'csl': {'title': 'Only stored'}, 'collections': ['k1'], 'files': [{'hash': uh, 'name': 'u.pdf', 'size': len(up)}]}]}
c.post(f'/api/bibcat/sync/shares/{sid}/ops', json={'ops': [{'id': 'op-r2', 'body': {'kind': 'item', 'id': 'r2', 'value': body2['items'][1]}}]}).raise_for_status()
assert other.get(f'/api/bibcat/files/{uh}').content == up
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
assert moved.get(f'/api/bibcat/files/{h}').content == pdf

# 2.0's PDFs copied into the storage as the server starts (2.1): named by their references' titles, in PDFs (one no reference has: by its
# hash, in Not linked); each once (started again: nothing twice); a stop midway goes on next time; the old files stay where they were
def until(f, ok, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        v = f()
        if ok(v): return v
        time.sleep(0.1)
    raise AssertionError(f'never: {v!r}')
mdb = sqlite3.connect(new / 'corecat.db')
rows = lambda: mdb.execute('select sha256, node from bibcat_moved').fetchall()
until(rows, lambda r: len(r) == 1)
erin = moved.get('/api/bibcat/files').json()['files']; assert erin == [{'hash': h, 'bytes': len(pdf), 'node': rows()[0][1]}], erin
one = moved.get(f'/api/bibcat/store/{rows()[0][1]}').json(); assert one['name'] == 'One.pdf' and [x['name'] for x in one['path']][-3:] == ['AppData', 'bibcat', 'PDFs'], one
until(lambda: moved.get('/api/bibcat/store/uses').json()['uses'], lambda u: [(x['node'], x['ref'], x['label'], x['state']) for x in u] == [(rows()[0][1], 'r1', 'One', 'ok')])  # (and where it's used, told)
assert (new / 'bibcat' / 'files' / str(rows and mdb.execute("select id from users where username = 'erin'").fetchone()[0]) / h).is_file()
uid = mdb.execute("select id from users where username = 'erin'").fetchone()[0]
more = [b'%PDF-1.7 left by 2.0, ' + bytes([65 + k]) for k in range(3)]
# (one of them the person has in their files already: that one it is, under the person's name for it, no second)
for b in more: (new / 'bibcat' / 'files' / str(uid) / hashlib.sha256(b).hexdigest()).write_bytes(b)
from corecat.storage.store import Who
def put(app_, content, name):  # (a file of the person's, put at My files' top as the files app does)
    st, who = app_.state.core.store, Who(app_.state.core.db.one('select * from users where id = ?', uid), 'dbcat', drive=True)
    hh = hashlib.sha256(content).hexdigest(); u = st.begin(who, name=name, size=len(content), type='application/pdf', sha256=hh, blocks=[[hh, len(content)]])
    if u['missing']: st.put_block(who, u['upload'], hh, content)
    return st.finish(who, u['upload'])
elsewhere = put(moved.app, more[0], 'my own copy.pdf')
from corecat.storage.store import Store
real, calls = Store.ingest, []
def stops(self, *a, **kw):  # (the server stopped after the first: the second never copied)
    calls.append(1)
    if len(calls) > 1: raise RuntimeError('stopped')
    return real(self, *a, **kw)
Store.ingest = stops
TestClient(create_app(C.load(str(new))), follow_redirects=False, client=('127.0.0.1', 50004))
until(rows, lambda r: len(r) == 2); time.sleep(0.5); assert len(rows()) == 2  # (one, then the rest failed: tried again next time)
Store.ingest = real
again = TestClient(create_app(C.load(str(new))), follow_redirects=False, client=('127.0.0.1', 50005))
until(rows, lambda r: len(r) == 4)
TestClient(create_app(C.load(str(new))), follow_redirects=False, client=('127.0.0.1', 50006)); time.sleep(1.5)
assert len(rows()) == 4 and mdb.execute("select count(*) from store_nodes where kind = 'file' and account = ?", (uid,)).fetchone()[0] == 4  # (nothing twice)
again.post('/api/core/login', json={'username': 'erin', 'password': PASSWORD}).raise_for_status()
named = {n: mdb.execute('select name from store_nodes where id = ?', (n,)).fetchone()[0] for _, n in rows()}
assert sorted(named.values()) == sorted(['One.pdf', 'my own copy.pdf', *(f'{hashlib.sha256(b).hexdigest()[:12]}.pdf' for b in more[1:])]), named
assert all((new / 'bibcat' / 'files' / str(uid) / hashlib.sha256(b).hexdigest()).is_file() for b in more)
assert elsewhere['id'] in named
# (and bibcat reads only its own: the person's own file of other bytes, known by its hash, isn't served)
own = b'%PDF-1.7 only in their own files'; oh = hashlib.sha256(own).hexdigest()
mine = put(again.app, own, 'mine.pdf')
assert again.get(f'/api/bibcat/files/{oh}').status_code == 404 and oh not in [f['hash'] for f in again.get('/api/bibcat/files').json()['files']]

# where each file is used, told from the library as the server has it (settle): one attached by its node, picked in dbcat
push = lambda who, *ch: who.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'op{time.time_ns()}{k}', 'body': b} for k, b in enumerate(ch)]}).raise_for_status()
item = lambda id, title, files, **k: {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'title': title}, 'collections': [], 'files': files, **k}}
settle = lambda who=again: who.post('/api/bibcat/files/settle').json()
uses = lambda who=again: {(u['node'], u['ref']): (u['label'], u['state']) for u in who.get('/api/bibcat/store/uses').json()['uses']}
at = lambda hash, node, name='x.pdf': {'hash': hash, 'name': name, 'size': 1, 'node': node}
first = {n: s_ for s_, n in rows()}; one_id = next(n for n, name in named.items() if name == 'One.pdf')
push(again, item('m1', 'Mine', [at(oh, mine['id'])]))
got = settle(); assert got['files'][mine['id']] == {'node': mine['id'], 'state': 'ok', 'hash': oh, 'size': len(own), 'name': 'mine.pdf'}, got
assert got['nodes'] == {h: one_id}, got  # (attached in 2.0, with no node: which it is)
assert uses() == {(one_id, 'r1'): ('One', 'ok'), (mine['id'], 'm1'): ('Mine', 'ok')}, uses()
push(again, item('m1', 'Mine, renamed', [at(oh, mine['id'])])); settle(); assert uses()[(mine['id'], 'm1')] == ('Mine, renamed', 'ok')
# a new version of it, saved by another app: the same node, its hash told, for the library to follow
st = again.app.state.core.store; drive = Who(again.app.state.core.db.one('select * from users where id = ?', uid), 'dbcat', drive=True)
st.pick(Who(drive.user, 'pdfcat', picks=True), mine['id'], 'write'); v2 = own + b' v2'; st.ingest(uid, 'pdfcat', v2, 'mine.pdf', type='application/pdf', replace=mine['id'])
assert settle()['files'][mine['id']]['hash'] == hashlib.sha256(v2).hexdigest()
# in the trash: said, and brought back by bibcat; deleted for good: said till the library has let go of it
st.trash(drive, mine['id']); got = settle()['files'][mine['id']]; assert got['state'] == 'trash' and got['goes'] == st.goes(st.node(mine['id'])) and abs(got['goes'] - time.time() - 30 * 86400) < 60 and uses()[(mine['id'], 'm1')][1] == 'trash'
assert again.post(f"/api/bibcat/store/{mine['id']}/restore").status_code == 200 and settle()['files'][mine['id']]['state'] == 'ok' and 'goes' not in settle()['files'][mine['id']]
st.trash(drive, mine['id']); st.purge(uid, mine['id']); assert settle()['files'][mine['id']] == {'node': mine['id'], 'state': 'gone'} and uses()[(mine['id'], 'm1')][1] == 'gone'
push(again, item('m1', 'Mine, renamed', [])); settle(); assert uses() == {(one_id, 'r1'): ('One', 'ok')}, uses()
# taken off: no longer used, the file where it was
push(again, item('r1', 'One', [])); settle(); assert uses() == {} and not mdb.execute('select trashed from store_nodes where id = ?', (one_id,)).fetchone()[0]

# a shared collection's PDF its owner trashed: not read on by the others (nor from its 2.0 copy), and they're told why
assert other.get(f'/api/bibcat/files/{sh}/state').json() == {'state': 'ok'} and stranger.get(f'/api/bibcat/files/{sh}/state').json() == {'state': 'none'}
cst = c.app.state.core.store; boss = Who(c.app.state.core.db.one('select * from users where id = 1'), 'dbcat', drive=True)
snode = next(f['node'] for f in c.get('/api/bibcat/files').json()['files'] if f['hash'] == sh); cst.trash(boss, snode)
assert other.get(f'/api/bibcat/files/{sh}/state').json() == {'state': 'trash'} and other.get(f'/api/bibcat/files/{sh}').status_code == 404
assert c.get(f'/api/bibcat/files/{sh}').content == shared
cst.restore(boss, snode); assert other.get(f'/api/bibcat/files/{sh}').content == shared
# a file of boss's only named in the shared collection's data (anyone in it writes that) isn't given to bibcat for it
secret = b'%PDF-1.7 not for anyone'; hh = hashlib.sha256(secret).hexdigest(); uid = 1; sec = put(c.app, secret, 'secret.pdf')
c.post(f'/api/bibcat/sync/shares/{sid}/ops', json={'ops': [{'id': 'op-x', 'body': {'kind': 'item', 'id': 'x1', 'value': {'id': 'x1', 'csl': {'title': 'X'}, 'collections': ['k1'], 'files': [at(hh, sec['id'])]}}}]}).raise_for_status()
assert sec['id'] not in settle(c)['files'] and other.get(f'/api/bibcat/files/{hh}').status_code == 404

# from 2.1's dev builds (its files in a space of bibcat's own): into My files as the server starts, the ids the library has still good
dev = pathlib.Path(tempfile.mkdtemp()); plugin.app.picks = False
d = TestClient(create_app(C.load(str(dev))), follow_redirects=False, client=('127.0.0.1', 50008)); d.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD})
uid = 1; a1, a2 = b'%PDF-1.7 dev one', b'%PDF-1.7 dev two'; ha, hb = (hashlib.sha256(x).hexdigest() for x in (a1, a2))
for b in (a1, a2): assert d.put(f'/api/bibcat/files/{hashlib.sha256(b).hexdigest()}', content=b).status_code == 200
ids = {s_: n for s_, n in sqlite3.connect(dev / 'corecat.db').execute('select sha256, node from bibcat_moved')}
twin = put(d.app, a1, 'the same, mine.pdf')
push(d, item('p1', 'Dev one', [at(ha, ids[ha])]), item('p2', 'Dev two', [at(hb, ids[hb])]))
plugin.app.picks = True
d = TestClient(create_app(C.load(str(dev))), follow_redirects=False, client=('127.0.0.1', 50009)); d.post('/api/core/login', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
until(lambda: uses(d), lambda u: len(u) == 2)
assert uses(d) == {(twin['id'], 'p1'): ('Dev one', 'ok'), (ids[hb], 'p2'): ('Dev two', 'ok')}, (uses(d), ids, twin['id'])
name, where = plugin.named(plugin.titled(c.app.state.core, 1), sh); assert (name, where) == ('Shared.pdf', ('PDFs',)), (name, where)  # (one only in a shared collection: by its title there)
got = settle(d); assert got['files'][ids[ha]]['node'] == twin['id'] and got['files'][ids[hb]]['node'] == ids[hb], got
con = sqlite3.connect(dev / 'corecat.db'); assert dict(con.execute('select sha256, node from bibcat_moved')) == {ha: twin['id'], hb: ids[hb]}
assert con.execute("select count(*) from store_nodes where space = 'apps/bibcat' and kind = 'file'").fetchone()[0] == 0 and con.execute("select count(*) from store_nodes where kind = 'file'").fetchone()[0] == 2

# what's given back is a PDF to read or download, whatever was sent and whatever it was said to be: never a page at the server's own address
q = TestClient(create_app(C.load(tempfile.mkdtemp())), follow_redirects=False, client=('127.0.0.1', 50010)); q.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD})
core = q.app.state.core; store = core.store; folder = plugin.files_of(core, 1); sha = lambda b: hashlib.sha256(b).hexdigest()
page = b'<!doctype html><script>fetch("/api/core/admin/info")</script>'; p = sha(page)
for said in ('text/html', 'Text/html', 'x/y, text/html', 'text/xml', 'image/svg+xml'):
    assert q.put(f'/api/bibcat/files/{p}', content=page, headers={'content-type': said}).status_code == 200
    for both in (True, False):  # (the copy kept the 2.0 way; and, without it, the storage's)
        assert (folder / p).is_file() == both; r = q.get(f'/api/bibcat/files/{p}'); hd = r.headers
        assert r.content == page and hd['content-type'] == 'application/pdf' and hd['content-disposition'].startswith('attachment') and hd['x-content-type-options'] == 'nosniff' and 'sandbox' in hd['content-security-policy'] and 'immutable' in hd['cache-control'], (said, dict(hd))
        if both: (folder / p).unlink()
# no room: refused before a byte is kept, its length said or not; and not listed as kept
MB = 1 << 20
def quota(n): core.db.run('update users set store_quota = ? where id = 1', n)
def here(): return sum(f.stat().st_size for f in folder.iterdir() if f.name != ".owner")  # (whose it is: 2.3.1)
def send(b, chunked=False): return q.put(f'/api/bibcat/files/{sha(b)}', content=iter([b[i:i + 65536] for i in range(0, len(b), 65536)]) if chunked else b)
def kept(b): return sha(b) in [f['hash'] for f in q.get('/api/bibcat/files').json()['files']]
quota(store.used(1) + 3 * MB); big = os.urandom(4 * MB)
for chunked in (False, True): r = send(big, chunked); assert r.status_code == 507 and r.json()['detail'] and not here() and not kept(big), (r.status_code, r.text, here())
# (one within the quota isn't counted twice for being in the storage and kept the 2.0 way: more than half of it can be used)
one, two = os.urandom(2 * MB), os.urandom(MB // 2); assert send(one, True).status_code == 200 and send(two).status_code == 200 and here() == 2 * MB + MB // 2
assert send(os.urandom(MB)).status_code == 507
# (but one only in the 2.0 folder, not in the storage yet, is counted)
quota(store.used(1) + 2 * MB); left = os.urandom(MB + MB // 2); (folder / sha(left)).write_bytes(left); assert send(os.urandom(MB)).status_code == 507; (folder / sha(left)).unlink()
# (several at once don't each take the same room; the same one at once is one)
quota(store.used(1) + 3 * MB); six = [os.urandom(MB) for _ in range(6)]
with ThreadPoolExecutor(6) as pool: codes = list(pool.map(lambda b: send(b).status_code, six))
assert set(codes) == {200, 507} and codes.count(200) <= 3 and not list(folder.glob('*.part')) and not store._holding, (codes, store._holding)
quota(-1); same = os.urandom(MB)
with ThreadPoolExecutor(4) as pool: assert set(pool.map(lambda _: send(same).status_code, range(4))) == {200}
assert core.db.one("select count(*) n from store_nodes n join store_objects o on o.id = n.object where o.sha256 = ?", sha(same))['n'] == 1
# the storage not taking it: not kept the 2.0 way either, so the page doesn't think it's there, and sends it again
from corecat.storage.store import StoreError
def full(*a, **k): raise StoreError(507, 'the server is low on disk space')
Store.ingest = full; late = os.urandom(MB); r = send(late); Store.ingest = real
assert r.status_code == 507 and not (folder / sha(late)).exists() and not kept(late), r.status_code; assert send(late).status_code == 200 and kept(late)
# (the disk nearly full: refused, whatever the quota)
floor = store.setting('store_floor'); core.db.set_setting('store_floor', str(1 << 60)); assert send(b'%PDF-1.7 no room').status_code == 507; core.db.set_setting('store_floor', str(floor)); assert send(b'%PDF-1.7 no room').status_code == 200
# the disk nearly full as a 2.0 server's PDFs are to be moved in: none is, each read from where it was; an hour later nothing, a day later on
low = pathlib.Path(tempfile.mkdtemp()); w = TestClient(create_app(C.load(str(low))), follow_redirects=False, client=('127.0.0.1', 50011)); w.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD})
core = w.app.state.core; floor = core.store.setting('store_floor'); folder = plugin.files_of(core, 1); folder.mkdir(parents=True)
old = [os.urandom(MB) for _ in range(3)]
for b in old: (folder / sha(b)).write_bytes(b)
moved_in = lambda: core.db.one('select count(*) n from bibcat_moved')['n']
core.db.set_setting('store_floor', str(1 << 60))
w = TestClient(create_app(C.load(str(low))), follow_redirects=False, client=('127.0.0.1', 50012)); w.post('/api/core/login', json={'username': 'boss', 'password': PASSWORD}).raise_for_status(); core = w.app.state.core
until(lambda: plugin._stopped, bool); assert moved_in() == 0 and w.get('/api/bibcat/store/recent').status_code == 200
assert all(w.get(f'/api/bibcat/files/{sha(b)}').content == b for b in old) and {f['hash'] for f in w.get('/api/bibcat/files').json()['files']} == {sha(b) for b in old}
assert w.put(f'/api/bibcat/files/{sha(old[0])}', content=old[0]).status_code == 200  # (there already: no trouble)
core.db.set_setting('store_floor', str(floor)); plugin.go_on(); time.sleep(1); assert moved_in() == 0
plugin._stopped -= plugin.AGAIN; plugin.go_on(); until(moved_in, lambda n: n == 3); until(lambda: plugin._stopped, lambda x: x is None)
assert all((folder / sha(b)).is_file() and w.get(f'/api/bibcat/files/{sha(b)}').content == b for b in old)
# (or at the next start)
(folder / sha(late)).write_bytes(late); core.db.set_setting('store_floor', str(1 << 60)); go = lambda port: TestClient(create_app(C.load(str(low))), follow_redirects=False, client=('127.0.0.1', port))
go(50013); until(lambda: plugin._stopped, bool); assert moved_in() == 3
core.db.set_setting('store_floor', str(floor)); go(50014); until(moved_in, lambda n: n == 4)
print('all passed')
