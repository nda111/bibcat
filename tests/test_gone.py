"""A deleted account's PDFs never come to the next account of its number (SQLite gives the newest account's number again once it's gone, and
corecat 1.8.0 lets it; 2.0 kept them in bibcat/files/<number>): each folder says whose it is (.owner: the account's space), and one of another
is put aside, at once, before anything reads it; also the mover's and an upload under way. Put aside for a week, then deleted; folders 2.3.0
made are marked as their account's, or put aside if it's gone; nothing where the database has no account. No schema step (2.3.0 can open
the database again), and a backup put back while running (R1, R2, and one where the number was another's) takes no living account's
files away or gives them to another. Invented files only. Run: uv run python tests/test_gone.py"""
import hashlib, os, pathlib, shutil, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
from fastapi import HTTPException
from fastapi.testclient import TestClient
from corecat import config as C
from corecat.server import create_app
import bibcat_server.plugin as plugin

PASSWORD = 'correct horse'
data = pathlib.Path(tempfile.mkdtemp()); root = data / 'bibcat' / 'files'; aside = data / 'bibcat' / 'gone'
start = lambda at=data: create_app(C.load(str(at)))
served = start(); core = served.state.core
client = lambda app=None: TestClient(app or served, follow_redirects=False, client=('127.0.0.1', 50000))
boss = client(); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
def made(name):
    boss.post('/api/core/admin/users', json={'username': name, 'password': PASSWORD}).raise_for_status()
    who = client(); who.post('/api/core/login', json={'username': name, 'password': PASSWORD}).raise_for_status()
    return who, core.db.one('select id from users where username = ?', name)['id']
def gone(uid):
    boss.delete(f'/api/core/admin/users/{uid}').raise_for_status()
    core.db.run("delete from settings where key = 'users_highest'")  # (corecat 1.8.1 never gives a number again: here as 1.8.0 does)
sha = lambda b: hashlib.sha256(b).hexdigest()
def put(who, b): who.put(f'/api/bibcat/files/{sha(b)}', content=b).raise_for_status(); return sha(b)
space = lambda uid: core.db.one('select space from users where id = ?', uid)['space']
owner = lambda uid: (root / str(uid) / '.owner').read_text()
held = lambda: sorted(d.name for d in aside.iterdir()) if aside.is_dir() else []
steps = lambda: core.db.one("select steps from app_schema where app = 'bibcat'")['steps']
assert steps() == 3 == len(plugin.app.steps)  # (as 2.3.0 has: it opens this database again)
kept = put(boss, b'%PDF-1.7 the boss keeps this'); assert owner(1) == space(1)

# the next account of the number: nothing of the first's, listed or read; the folder put aside first; its own kept as ever, and listed
ann, n = made('ann'); a = put(ann, b'%PDF-1.7 of ann'); assert owner(n) == space(n) and (root / str(n) / a).is_file()
gone(n); eve, m = made('eve'); assert m == n, (m, n)
assert eve.get(f'/api/bibcat/files/{a}').status_code == 404 and eve.get('/api/bibcat/files').json() == {'files': []}
assert not (root / str(n)).exists() and len(held()) == 1 and (aside / held()[0] / a).is_file()
e = put(eve, b'%PDF-1.7 of eve'); assert owner(n) == space(n) and [f['hash'] for f in eve.get('/api/bibcat/files').json()['files']] == [e]
plugin.tidy_folders(core); assert (root / str(n) / e).is_file() and len(held()) == 1

# the mover, first to come by: nothing into the next account's files
gone(n); fay, m = made('fay'); assert m == n
assert plugin.move_one(core, n, root / str(n) / e) is None
plugin.move_in(core.store); assert not (root / str(n)).exists() and len(held()) == 2
assert core.db.one("select count(*) c from store_nodes where account = ? and kind = 'file'", n)['c'] == 0

# one still being sent as its account goes: kept for no one, whether the next has come by already or not
for passed in (False, True):
    f = put(fay, b'%PDF-1.7 fay ' + str(passed).encode()); before = space(n)
    b = b'%PDF-1.7 late ' + str(passed).encode(); part = root / str(n) / f'{sha(b)}.x.part'; part.write_bytes(b)
    gone(n); fay, m = made(f'fay{passed}'); assert m == n
    if passed: assert fay.get('/api/bibcat/files').json() == {'files': []} and not part.exists()
    try: plugin.keep(core, n, part, root / str(n) / sha(b), before); raise SystemExit('kept')
    except HTTPException as x: assert x.status_code == 401
    assert fay.get(f'/api/bibcat/files/{sha(b)}').status_code == 404 and fay.get('/api/bibcat/files').json() == {'files': []}

# one that can't be put aside: no answer, never the first's files; put aside once it can be
f = put(fay, b'%PDF-1.7 of the last fay'); gone(n); gil, m = made('gil'); assert m == n
real = pathlib.Path.rename
def stuck(*a, **k): raise PermissionError('not now')
pathlib.Path.rename = stuck
try: assert [gil.get(u).status_code for u in (f'/api/bibcat/files/{f}', '/api/bibcat/files')] == [503, 503]
finally: pathlib.Path.rename = real
assert gil.get(f'/api/bibcat/files/{f}').status_code == 404 and not (root / str(n)).exists() and gil.get('/api/bibcat/files').json() == {'files': []}

# deleted a week after it was put aside; nothing else there touched
stale = aside / f'{n}-{int(time.time()) - plugin.ASIDE - 60}-0a1b2c3d'; (aside / held()[0]).rename(stale); (aside / 'notes').mkdir(); before = held()
plugin.tidy_folders(core); assert held() == sorted(set(before) - {stale.name}), (before, held())

# 2.3.0's folders, unmarked: an account's marked as its own (its files read), one with no account put aside; what isn't an account's stays
(root / '1' / '.owner').unlink(); (root / '99').mkdir(); (root / '99' / a).write_bytes(b'x'); (root / 'notes').mkdir(); (root / '007').mkdir()
k = len(held()); plugin.go_on(); assert owner(1) == space(1) and boss.get(f'/api/bibcat/files/{kept}').status_code == 200
assert sorted(d.name for d in root.iterdir()) == ['007', '1', 'notes'] and len(held()) == k + 1
(root / '1' / '.owner').unlink(); assert [x['hash'] for x in boss.get('/api/bibcat/files').json()['files']] == [kept] and owner(1) == space(1)  # (or at its first request)
# both places, where the database is elsewhere
class Core: pass
moved = Core(); moved.db, moved.config = core.db, Core(); moved.config.data_dir = tempfile.mkdtemp(); far = pathlib.Path(moved.config.data_dir) / 'bibcat' / 'files'
for at in (far, root): (at / '98').mkdir(parents=True)
(far / '1').mkdir(); (far / '1' / '.owner').write_text('another server'); plugin.tidy_folders(moved)
assert not (far / '98').exists() and not (root / '98').exists() and not (far / '1').exists() and (root / '1' / kept).is_file()
# a database with no account at all: nothing touched
empty = pathlib.Path(tempfile.mkdtemp()); bare = start(empty).state.core; (empty / 'bibcat' / 'files' / '5').mkdir(parents=True)
plugin.tidy_folders(bare); assert (empty / 'bibcat' / 'files' / '5').is_dir()

# a backup put back while running
backup = lambda: (lambda p: (core.db.backup_to(p), p)[1])(pathlib.Path(tempfile.mkdtemp()) / 'b.db')
restore = lambda p: (core.db.restore_from(p), plugin.tidy_folders(core))
# R1: an account made after the backup, its folder put aside as the older one is put back; the newer back: its folder moved back by hand
older = backup(); dave, d = made('dave'); dv = put(dave, b'%PDF-1.7 of dave'); newer = backup()
k = len(held()); restore(older); assert not (root / str(d)).exists() and len(held()) == k + 1
restore(newer); back = next(x for x in held() if x.startswith(f'{d}-')); (aside / back).rename(root / str(d))
dave = client(); dave.post('/api/core/login', json={'username': 'dave', 'password': PASSWORD}).raise_for_status(); assert dave.get(f'/api/bibcat/files/{dv}').status_code == 200
# R2: a backup with the number given again already: the account's own files after it, kept as it's put back
gone(d); hal, m = made('hal'); assert m == d; at_hal = backup(); hv = put(hal, b'%PDF-1.7 of hal'); restore(at_hal)
hal = client(); hal.post('/api/core/login', json={'username': 'hal', 'password': PASSWORD}).raise_for_status(); assert hal.get(f'/api/bibcat/files/{hv}').status_code == 200
# and one where the number was another's: the one back never has the files of the one after it, nor does that one lose them for good
gone(m); ivy, m2 = made('ivy'); assert m2 == m; iv = put(ivy, b'%PDF-1.7 of ivy'); k = len(held()); restore(at_hal)
hal = client(); hal.post('/api/core/login', json={'username': 'hal', 'password': PASSWORD}).raise_for_status()
assert hal.get(f'/api/bibcat/files/{iv}').status_code == 404 and hal.get(f'/api/bibcat/files/{hv}').status_code == 404 and len(held()) == k + 1
assert (aside / next(x for x in held() if (aside / x / iv).is_file()) / iv).is_file() and steps() == 3
print('ok')
