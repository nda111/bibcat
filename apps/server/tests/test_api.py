"""The server's API, without a browser: first account, signing in, accounts, sign-up modes, invitations,
the admin's limits, and the dashboard behind the sign-in. Run: python tests/test_api.py"""
import os, sys, tempfile, time
os.environ.setdefault('BIBCAT_NO_UPDATES', '1'); os.environ.setdefault('BIBCAT_NO_DIALOG', '1'); os.environ.setdefault('BIBCAT_NO_TAILSCALE', '1'); os.environ.setdefault('BIBCAT_NO_MDNS', '1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from fastapi.testclient import TestClient
from bibcat_server import config as C
from bibcat_server.app import create_app

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'web', 'dist')  # (npm run build first)
failed = []
def check(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg, flush=True)
    if not cond: failed.append(msg)

app = create_app(C.load(tempfile.mkdtemp(), dashboard=WEB))
c = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50000))  # (on the server's own computer)
remote = TestClient(app, follow_redirects=False, client=('203.0.113.9', 50000))

# setting it up: only from the server's own computer (a forwarded address from elsewhere counts for nothing)
check(b'setupHereTitle' in remote.get('/setup').content, 'from elsewhere, /setup says the server is not set up yet')
check(remote.post('/api/setup', json={'username': 'evil', 'password': '12345678'}, headers={'X-Forwarded-For': '127.0.0.1'}).status_code == 403, 'and refuses it there, a forged X-Forwarded-For too')
J = lambda **kw: kw

# no account yet: the dashboard sends you to make the first one
check(c.get('/').headers.get('location') == '/setup', 'no account yet: / goes to /setup')
check(c.get('/_server/pages.js').headers.get('cache-control') == 'no-cache', "the pages' scripts: looked at again each time (not kept old after an update)")
check(c.get('/app.webmanifest').json()['name'] == 'bibcat', "the web app's manifest is public")
check(c.get('/api/server').json()['setup'] is True, '/api/server says it needs setting up')
check(c.post('/api/setup', data='x').status_code == 415, 'the API takes JSON only')
check(c.post('/api/logout', headers={'Sec-Fetch-Site': 'same-site'}).status_code == 403 and c.post('/api/logout', headers={'Sec-Fetch-Site': 'cross-site', 'Origin': 'http://localhost:3000'}).status_code == 403,
      "a change asked from another site, or another port of this one: refused")
check(c.post('/api/setup', json=J(username='a', password='12345678'), headers={'Sec-Fetch-Site': 'cross-site', 'Origin': 'chrome-extension://abc'}).status_code == 400, "the extension's own: let through")
check(c.post('/api/setup', json=J(username='a', password='12345678')).status_code == 400, 'a one-letter username is refused')
r = c.post('/api/setup', json=J(username='boss', password='correct horse'))
check(r.status_code == 200 and 'bibcat_session' in r.cookies, 'the first account is made, and signed in')
check('httponly' in r.headers['set-cookie'].lower() and 'samesite=lax' in r.headers['set-cookie'].lower(), '(its cookie: HttpOnly, SameSite=Lax)')
check(c.get('/api/me').json()['admin'] is True, 'it is an admin')
check(c.post('/api/setup', json=J(username='x2', password='12345678')).status_code == 409, 'a second "first" account is refused')
check(c.get('/').status_code == 200 and b'<title>bibcat</title>' in c.get('/').content, 'signed in: the dashboard')
check(c.get('/admin').status_code == 200, 'and the admin page')

# accounts
r = c.post('/api/admin/users', json=J(username='kid', password='kidpass99'))
check(r.status_code == 200 and r.json()['admin'] is False, 'an admin adds a user')
kid = r.json()['id']
check(c.post('/api/admin/users', json=J(username='KID', password='kidpass99')).status_code == 409, 'usernames are unique, whatever the case')
boss = c.get('/api/me').json()['id']
check(c.patch(f'/api/admin/users/{boss}', json=J(admin=False)).status_code == 409, 'the last admin stays an admin')
check(c.delete(f'/api/admin/users/{boss}').status_code == 409, "you can't delete yourself")
check(c.patch(f'/api/admin/users/{boss}', json=J(password='random-one-1')).status_code == 409 and c.get('/api/me').status_code == 200, 'an admin can’t reset their own password there (it signed them out): their account page changes it')

# signing in as someone else
k = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50001))
check(k.get('/').headers.get('location') == '/login', 'signed out: / goes to /login')
check(k.post('/api/login', json=J(username='kid', password='wrong one')).status_code == 401, 'a wrong password is refused')
check(k.post('/api/login', json=J(username='kid', password='kidpass99')).status_code == 200, 'the right one signs in')
check(k.get('/api/admin/users').status_code == 403 and k.get('/admin').headers.get('location') == '/', "a user can't use the admin page")
c.patch(f'/api/admin/users/{kid}', json=J(disabled=True))
check(k.get('/api/me').status_code == 401, 'turned off: signed out at once')
check(k.post('/api/login', json=J(username='kid', password='kidpass99')).status_code == 403, 'and can’t sign in')
c.patch(f'/api/admin/users/{kid}', json=J(disabled=False, password='newpass123'))
check(k.post('/api/login', json=J(username='kid', password='newpass123')).status_code == 200, 'turned on with a new password: signs in with it')
check(k.post('/api/me/password', json={'current': 'newpass123', 'new': 'mine-now-1'}).status_code == 200, 'a user changes their password')

# sign-up modes and invitations
n = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50002))
check(n.post('/api/signup', json=J(username='new1', password='12345678')).status_code == 403, 'sign-up closed: refused')
c.put('/api/admin/settings', json=J(signup='open'))
check(n.post('/api/signup', json=J(username='new1', password='12345678')).status_code == 200, 'open: anyone signs up')
c.put('/api/admin/settings', json=J(signup='invite'))
c.put('/api/admin/settings', json=J(signup='closed'))
code0 = c.post('/api/admin/invites', json=J(days=7)).json()['code']
n0 = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50002))
check(n0.post('/api/signup', json=J(username='sneak', password='12345678', invite=code0)).status_code == 403, 'closed: an invitation link does not work either')
c.put('/api/admin/settings', json=J(signup='invite'))
n2 = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50002))
check(n2.post('/api/signup', json=J(username='new2', password='12345678')).status_code == 403, 'by invitation: none, refused')
code = c.post('/api/admin/invites', json=J(days=7)).json()['code']
r = n2.post('/api/signup', json=J(username='new2', password='12345678', invite=code))
check(r.status_code == 200 and 'set-cookie' not in r.headers and n2.get('/api/me').status_code == 401, 'with one, signs up (not signed in: the sign-in page follows)')
n2.post('/api/login', json=J(username='new2', password='12345678'))
space2 = n2.get('/api/me').json()['space']
n3 = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50002))
check(n3.post('/api/signup', json=J(username='new3', password='12345678', invite=code)).status_code == 403, 'an invitation is used once')
check('new2' in [i['used_by'] for i in c.get('/api/admin/invites').json()['invites']], 'the admin sees who used it')

# deleting your own account (the last admin can't)
check(n2.request('DELETE', '/api/me', json={'confirm': True}).status_code == 403, 'deleting your account: not without your password')
check(n2.request('DELETE', '/api/me', json={'confirm': True, 'password': '12345678'}).status_code == 200 and n2.get('/api/me').status_code == 401, 'a user deletes their own account, and is signed out')
check(n2.post('/api/login', json=J(username='new2', password='12345678')).status_code == 401, 'it is gone')
c.put('/api/admin/settings', json=J(signup='open'))
n4 = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50007))
n4.post('/api/signup', json=J(username='new2', password='12345678')); n4.post('/api/login', json=J(username='new2', password='12345678'))
me4 = n4.get('/api/me').json()
check(me4['space'] != space2 and len(me4['space']) == 24, f'made again under the same name: a data key of its own, not the deleted one\'s ({space2} → {me4["space"]})')
c.put('/api/admin/settings', json=J(signup='invite'))
# accounts from before the data keys keep their id as theirs (their data stays where it was)
import sqlite3, pathlib
old_dir = pathlib.Path(tempfile.mkdtemp())
con = sqlite3.connect(old_dir / 'bibcat.db')
con.executescript("create table users (id integer primary key, username text not null unique collate nocase, password text not null, admin integer not null default 0, disabled integer not null default 0, created_at real not null, last_seen real); insert into users (username, password, admin, created_at) values ('old', 'x', 1, 0);")
con.commit(); con.close()
from bibcat_server.db import DB
check(DB(old_dir / 'bibcat.db').one("select space from users where username = 'old'")['space'] == '1', 'an account from before keeps its id as its data key')
# The database's version: a file from before it was kept is brought up (a copy kept first), numbered, and opened as
# it is after; a new file is numbered and not copied; one from a newer server isn't opened
from bibcat_server.db import SCHEMA_VERSION, TooNew
old = DB(old_dir / 'bibcat.db')
check(old.one('pragma user_version')[0] == SCHEMA_VERSION and (old_dir / 'bibcat.db.v0.bak').exists(), 'a file from before: brought up to this version, a copy kept')
check({'avatar', 'name', 'totp_secret', 'space'} <= {r['name'] for r in old.q('pragma table_info(users)')} and old.one("select 1 from sqlite_master where name = 'mail'"), 'its columns and tables added')
bak = sqlite3.connect(old_dir / 'bibcat.db.v0.bak')
check(bak.execute('pragma user_version').fetchone()[0] == 0 and bak.execute("select username from users").fetchone()[0] == 'old', 'the copy is the file as it was')
bak.close(); old.conn.close()
before = (old_dir / 'bibcat.db.v0.bak').stat().st_mtime
check(DB(old_dir / 'bibcat.db').one("select username from users")['username'] == 'old' and (old_dir / 'bibcat.db.v0.bak').stat().st_mtime == before
      and len(list(old_dir.glob('*.bak'))) == 1, 'opened again: nothing to do, no copy')
new_dir = pathlib.Path(tempfile.mkdtemp())
fresh = DB(new_dir / 'bibcat.db')
check(fresh.one('pragma user_version')[0] == SCHEMA_VERSION and not list(new_dir.glob('*.bak')), 'a new file: numbered, no copy')
fresh.run(f'pragma user_version = {SCHEMA_VERSION + 1}'); fresh.conn.close()
try:
    DB(new_dir / 'bibcat.db'); check(False, 'a file from a newer server is refused')
except TooNew as e:
    check('newer' in str(e), 'a file from a newer server is refused, saying why')
import subprocess
r = subprocess.run([sys.executable, '-m', 'bibcat_server', 'make-admin', 'x', '--data-dir', str(new_dir)], capture_output=True, text=True,
                   cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
check(r.returncode != 0 and 'newer bibcat-server' in r.stderr and 'Traceback' not in r.stderr, f'the command line says so, not a traceback ({r.stderr.strip()[:80]})')
check(c.request('DELETE', '/api/me', json={'confirm': True, 'password': 'correct horse'}).status_code == 409, 'the last admin can’t delete themselves')

# throttling
t = TestClient(app, follow_redirects=False, client=('127.0.0.1', 50002))
codes = [t.post('/api/login', json=J(username='boss', password='nope nope')).status_code for _ in range(9)]
check(codes[-1] == 429, f'many wrong passwords: it waits ({codes[-2:]})')

# security settings: the login limit as set; staying signed in off; signing everyone out
check(c.put('/api/admin/settings', json=J(login_tries=2)).status_code == 400 and c.put('/api/admin/settings', json=J(session_days=-1)).status_code == 400, 'settings out of range are refused')
check(c.put('/api/admin/settings', json=J(login_tries=3, login_lock_minutes=5)).json()['login_tries'] == 3, 'the login limit is set')
t3 = TestClient(app, follow_redirects=False, client=('192.0.2.5', 1))
codes = [t3.post('/api/login', json=J(username='boss', password='nope nope')).status_code for _ in range(4)]
check(codes == [401, 401, 401, 429], f'…and counts: three wrong, then a wait ({codes})')
c.put('/api/admin/settings', json=J(session_days=0))
s0 = TestClient(app, follow_redirects=False, client=('192.0.2.6', 1))
cookie = s0.post('/api/login', json=J(username='kid', password='mine-now-1')).headers['set-cookie'].lower()
check('max-age' not in cookie and 'expires' not in cookie and s0.get('/api/me').status_code == 200, 'staying signed in off: a cookie for as long as the browser is open')
c.put('/api/admin/settings', json=J(session_days=30))
check(c.get('/api/admin/info').json()['sessions'] >= 2 and c.get('/api/admin/info').json()['setup_from'] == ['127.0.0.1/32', '::1/128'], 'info tells the sessions and the addresses set at start')
check(c.post('/api/admin/logout-all').status_code == 200 and s0.get('/api/me').status_code == 401 and c.get('/api/me').status_code == 200, 'signing everyone out: all but you')

# the admin page from an address it isn't open to
app2 = create_app(C.load(tempfile.mkdtemp(), dashboard=WEB, admin_from='10.0.0.0/8'))
a2 = TestClient(app2, follow_redirects=False, client=('127.0.0.1', 50003))
a2.post('/api/setup', json=J(username='root', password='12345678'))
check(a2.get('/api/admin/users').status_code == 403 and b'adminHereTitle' in a2.get('/admin').content, 'admin_from: from elsewhere, no admin page')
a3 = TestClient(app2, follow_redirects=False, client=('10.1.2.3', 50004))
a3.post('/api/login', json=J(username='root', password='12345678'))
check(a3.get('/api/admin/users').status_code == 200, 'and from an address it is open to, the admin page')

# attacks: SQL in what's sent changes nothing; big bodies and floods are turned away; framing refused
check(t.post('/api/login', json=J(username="boss' OR '1'='1' --", password="x' OR '1'='1")).status_code in (401, 429), 'SQL in a username or password signs no one in')
check(c.get('/api/username', params={'name': "x' OR 1=1 --"}).json() == {'valid': False, 'free': False}, '…nor reads anything')
check(c.post('/api/admin/users', content=b'{"username": "' + b'a' * 70000 + b'"}', headers={'Content-Type': 'application/json'}).status_code == 413, 'a body over 64 KB is turned away')
check(c.get('/login').headers.get('location') == '/' and c.get('/login', params={'next': '/account'}).headers.get('location') == '/account', 'signed in, the sign-in page goes on into bibcat (or where it was to go)')
check(c.get('/login', params={'next': '//evil.example'}).headers.get('location') == '/' and c.get('/login', params={'add': '1'}).status_code == 200, '…never to another site; adding another account is the form')
r = c.get('/login', params={'add': '1'})
check(r.headers.get('x-frame-options') == 'DENY' and r.headers.get('x-content-type-options') == 'nosniff', 'pages may not be framed by other sites, nor their types guessed')
flood = TestClient(create_app(C.load(tempfile.mkdtemp(), dashboard=WEB)), follow_redirects=False, client=('198.51.100.7', 1))
codes = [flood.get('/api/server').status_code for _ in range(245)]
check(codes.count(429) >= 5 and codes[0] == 200, f'a flood from one address is turned away after 240 calls a minute ({codes.count(429)} refused)')
fl = [e for e in flood.app.state.db.q("select * from events where kind = 'rate_limited'")]
check(len(fl) == 1 and fl[0]['ip'] == '198.51.100.7', f'and kept in the security record once (not once a call): {len(fl)}')
check(c.get('/api/username', params={'name': 'boss'}).json() == {'valid': True, 'free': False} and c.get('/api/username', params={'name': 'nobody9'}).json()['free'] is True, 'the username check: taken, or free')

# moving the database: only on the server's own computer; nothing may be there already; kept for the next start
a3.post('/api/login', json=J(username='root', password='12345678'))
check(a3.post('/api/admin/database', json={'path': tempfile.mkdtemp()}).status_code == 403, 'moving the database from another computer: refused')
info0 = c.get('/api/admin/info').json()
check(info0['here'] is True and info0['db_path'].endswith('bibcat.db'), 'info tells where the database is, and that this is the server computer')
check(c.post('/api/admin/database', json={'path': 'relative/place'}).status_code == 400, 'a relative path: refused')
taken = tempfile.mkdtemp(); open(os.path.join(taken, 'bibcat.db'), 'w').close()
check(c.post('/api/admin/database', json={'path': taken}).status_code == 409, 'a file there already: refused')
dest_dir = tempfile.mkdtemp()
r = c.post('/api/admin/database', json={'path': dest_dir})
moved = os.path.join(os.path.realpath(dest_dir), 'bibcat.db')
check(r.status_code == 200 and r.json()['db_path'] == moved and os.path.exists(moved) and not os.path.exists(info0['db_path']), f'moved to a folder: bibcat.db there, the old file gone ({r.json()})')
check(c.get('/api/me').status_code == 200 and c.get('/api/admin/users').status_code == 200, 'and the server goes on with it, signed in as before')
check(C.load(app.state.config.data_dir).db_path == pathlib.Path(moved), 'the next start finds it there (config.toml)')

# the Save dialog on the server's computer (stood in for here): its path, or none there (501: the page asks for one)
from bibcat_server import dialogs
dialogs.save_file = lambda title, start: '/picked/bibcat.db'
check(c.post('/api/admin/database/pick', json={'title': 'x'}).json() == {'path': '/picked/bibcat.db'}, 'picking a place: the dialog’s path')
dialogs.save_file = lambda title, start: False
check(c.post('/api/admin/database/pick', json={}).status_code == 501, 'no dialog on the server computer: 501')
check(a3.post('/api/admin/database/pick', json={}).status_code == 403, 'and from elsewhere: refused')

# profile photos: a small image as a data: URL; shown to who's signed in; removed again
PNG = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
check(c.put('/api/me/avatar', json={'image': 'data:text/html;base64,PHNjcmlwdD4='}).status_code == 400 and c.put('/api/me/avatar', json={'image': 'data:image/png;base64,' + 'A' * 70000}).status_code in (400, 413), 'a profile photo that is not a small image: refused')
r = c.put('/api/me/avatar', json={'image': PNG})
url = r.json()['avatar']
check(r.status_code == 200 and url.startswith('/api/users/') and c.get(url).headers['content-type'] == 'image/png' and c.get(url).content[:4] == b'\x89PNG', f'a photo is set and served as an image ({url})')
check(TestClient(app, client=('192.0.2.9', 1)).get(url).status_code == 401, 'not to anyone signed out')
check(c.delete('/api/me/avatar').json()['avatar'] is None and c.get(url).status_code == 404, 'removed: gone')

# several accounts in one browser: signing in again adds one; switching; signing out goes to the next
m = TestClient(app, follow_redirects=False, client=('192.0.2.20', 1))
c.post('/api/admin/users', json=J(username='ann', password='annpass99')); c.post('/api/admin/users', json=J(username='ben', password='benpass99'))
m.post('/api/login', json=J(username='ann', password='annpass99'))
m.post('/api/login', json=J(username='ben', password='benpass99'))
acc = m.get('/api/accounts').json()['accounts']
check([a['username'] for a in acc] == ['ben', 'ann'] and acc[0]['current'] and not acc[1]['current'], f'signed in twice: both accounts, the newest in use ({[a["username"] for a in acc]})')
m.post('/api/login', json=J(username='ann', password='annpass99'))
check([a['username'] for a in m.get('/api/accounts').json()['accounts']] == ['ann', 'ben'] and m.get('/api/accounts').json()['max'] == 5, 'the same one again: still one each, it in use')
ann_id = next(a['id'] for a in acc if a['username'] == 'ann'); ben_id = next(a['id'] for a in acc if a['username'] == 'ben')
check(m.post('/api/accounts/switch', json={'id': ben_id}).status_code == 200 and m.get('/api/me').json()['username'] == 'ben', 'switching: ben in use')
check(m.post('/api/accounts/switch', json={'id': 99999}).status_code == 404, 'an account not signed in here: no switching to it')
c.post('/api/admin/users', json=J(username='cal', password='calpass99'))
m.post('/api/login', json=J(username='cal', password='calpass99'))
cal_id = m.get('/api/me').json()['id']
check(m.post('/api/accounts/logout', json={'id': ann_id}).status_code == 200 and [a['username'] for a in m.get('/api/accounts').json()['accounts']] == ['cal', 'ben'], 'signing out of another account: it goes, the one in use stays')
m.post('/api/accounts/switch', json={'id': ben_id}); m.post('/api/accounts/logout', json={'id': cal_id})
m.post('/api/login', json=J(username='ann', password='annpass99')); m.post('/api/accounts/switch', json={'id': ben_id})
r = m.post('/api/logout')
check(r.json()['next'] == 'ann' and m.get('/api/me').json()['username'] == 'ann', 'signing out of ben: ann takes over')
check(m.post('/api/logout').json()['next'] is None and m.get('/api/me').status_code == 401, 'and signing out of ann: signed out')

# the account in use gone (its sign-in ended): another signed in here takes over; at the limit, the sign-in
# page can sign out of any of them (no account in use needed)
x = TestClient(app, follow_redirects=False, client=('192.0.2.30', 1))
x.post('/api/login', json=J(username='ben', password='benpass99')); x.post('/api/login', json=J(username='ann', password='annpass99'))
import sqlite3 as _sq
db_ = app.state.db
from bibcat_server import auth as _auth
db_.run('delete from sessions where token = ?', _auth.token_hash(x.cookies.get('bibcat_session')))
r = x.get('/')
check(r.status_code in (302, 307) and r.headers['location'] == '/?switched=1', f'ann’s sign-in ended: the dashboard goes on as ben, saying so ({r.headers.get("location")})')
check(x.get('/api/me').json()['username'] == 'ben', 'ben in use now')
db_.run('delete from sessions where token = ?', _auth.token_hash(x.cookies.get('bibcat_session')))
check(x.get('/api/me').status_code == 401, 'and none left: signed out')
y = TestClient(app, follow_redirects=False, client=('192.0.2.31', 1))
y.post('/api/login', json=J(username='ben', password='benpass99')); y.post('/api/login', json=J(username='ann', password='annpass99'))
here = y.get('/api/accounts/here').json()
check(sorted(a['username'] for a in here['accounts']) == ['ann', 'ben'] and here['max'] == 5, 'the sign-in page sees the accounts signed in here')
check(y.post('/api/accounts/logout', json={'id': ben_id}).status_code == 200 and [a['username'] for a in y.get('/api/accounts/here').json()['accounts']] == ['ann'], 'and signs out of one of them')

# a name to go by, beside the username
check(c.put('/api/me/name', json={'name': '  The   Boss '}).json()['name'] == 'The Boss', 'a name is set (its spaces tidied)')
check(c.put('/api/me/name', json={'name': 'x' * 41}).status_code == 400, 'too long: refused')
check(c.put('/api/me/name', json={'name': ''}).json()['name'] == '', 'and cleared again')
r = c.post('/api/admin/users', json=J(username='named1', password='named1pass', name='Named One'))
check(r.json()['name'] == 'Named One', 'an admin adds a user with a name')

# where this account is signed in: each device, its address, since when; signing out of one from here
d1 = TestClient(app, follow_redirects=False, client=('192.0.2.40', 1), headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0) Chrome/130.0 Safari/537.36'})
d2 = TestClient(app, follow_redirects=False, client=('192.0.2.41', 1), headers={'User-Agent': 'Mozilla/5.0 (iPhone) Version/18 Mobile Safari/604.1'})
d1.post('/api/login', json=J(username='ann', password='annpass99')); d2.post('/api/login', json=J(username='ann', password='annpass99'))
ss = d1.get('/api/me/sessions').json()['sessions']
mine = [x for x in ss if x['current']]
other = next(x for x in ss if x['ip'] == '192.0.2.41')
check(len(mine) == 1 and mine[0]['ip'] == '192.0.2.40' and 'Windows' in mine[0]['agent'] and other['created_at'] > 0, f'the sessions: this one, the other device, with their addresses ({len(ss)})')
check(d1.delete(f"/api/me/sessions/{mine[0]['id']}").status_code == 400, 'this one is signed out of by signing out, not from the list')
check(d1.delete(f"/api/me/sessions/{other['id']}").status_code == 200 and d2.get('/api/me').status_code == 401, 'the other device signed out of from here')
check(d1.get('/api/me').status_code == 200, 'this one still signed in')
n_before = len(d1.get('/api/me/sessions').json()['sessions'])
d1.post('/api/login', json=J(username='ann', password='annpass99'))
check(len(d1.get('/api/me/sessions').json()['sessions']) == n_before, 'signing in again in the same browser: still one sign-in for it, not another device')

# ended sign-ins are cleared away (on each new one), not kept for ever
app.state.db.run("insert into sessions (token, user_id, created_at, expires_at) values ('oldone', ?, 0, 1)", boss)
TestClient(app, client=('192.0.2.50', 1)).post('/api/login', json=J(username='ann', password='annpass99'))
check(app.state.db.one("select count(*) n from sessions where token = 'oldone'")['n'] == 0, 'an ended sign-in is cleared away when another is made')

# two-step sign-in: optional, per account
from bibcat_server import totp as T2
import time as _t
z = TestClient(app, follow_redirects=False, client=('192.0.2.60', 1))
c.post('/api/admin/users', json=J(username='zed', password='zedpass99'))
z.post('/api/login', json=J(username='zed', password='zedpass99'))
check(z.get('/api/me').json()['twofa'] is False, 'two-step sign-in: off unless turned on')
check(z.post('/api/me/2fa/start', json={}).status_code == 403, 'turning 2FA on: not without the password')
st = z.post('/api/me/2fa/start', json={'password': 'zedpass99'}).json()
check(st['uri'].startswith('otpauth://totp/') and '<svg' in st['qr'], 'turning it on: a secret, its link and QR code')
check(z.post('/api/me/2fa/confirm', json={'code': '000000'}).status_code == 400, 'a wrong code: not on')
now = int(_t.time()) // 30
rc = z.post('/api/me/2fa/confirm', json={'code': T2._code(st['secret'], now)}).json()['recovery']
check(len(rc) == 10 and z.get('/api/me').json()['twofa'] is True, 'the right code: on, with ten recovery codes')
z.post('/api/logout')
r = z.post('/api/login', json=J(username='zed', password='zedpass99'))
check(r.json().get('need') == 'code' and 'set-cookie' not in r.headers, 'signing in: the password alone is not enough')
tk = r.json()['ticket']
check(z.post('/api/login/code', json={'ticket': tk, 'code': T2._code(st['secret'], now)}).status_code == 401, 'a code already used: refused')
check(z.post('/api/login/code', json={'ticket': tk, 'code': T2._code(st['secret'], now + 1)}).status_code == 200 and z.get('/api/me').json()['username'] == 'zed', 'the next code: signed in')
z.post('/api/logout')
tk = z.post('/api/login', json=J(username='zed', password='zedpass99')).json()['ticket']
check(z.post('/api/login/code', json={'ticket': tk, 'code': rc[0].upper()}).status_code == 200, 'a recovery code signs in too')
# wrong codes, from wherever: five, and the sign-in starts again from the password
tk = z.post('/api/login', json=J(username='zed', password='zedpass99')).json()['ticket']
codes = [TestClient(app, follow_redirects=False, client=(f'198.51.100.{i}', 1)).post('/api/login/code', json={'ticket': tk, 'code': '000000'}).json()['detail'] for i in range(6)]
check(codes[:5] == ['wrong code'] * 5 and codes[5].startswith('start again'), f'five wrong 2FA codes: the sign-in starts again ({codes})')
z.post('/api/logout')
tk = z.post('/api/login', json=J(username='zed', password='zedpass99')).json()['ticket']
check(z.post('/api/login/code', json={'ticket': tk, 'code': rc[0]}).status_code == 401, 'but only once')
check(z.post('/api/login/code', json={'ticket': 'made-up', 'code': rc[1]}).status_code == 401, 'no ticket: no signing in')
z.post('/api/login/code', json={'ticket': tk, 'code': rc[1]})
check(z.post('/api/me/2fa/off', json={'password': 'nope'}).status_code == 403, 'turning it off needs the password')
check(len(z.post('/api/me/2fa/recovery', json={'password': 'zedpass99'}).json()['recovery']) == 10, 'new recovery codes (with the password)')
zid = z.get('/api/me').json()['id']
c.patch(f'/api/admin/users/{zid}', json={'twofa': False})
check(z.get('/api/me').json()['twofa'] is False, 'an admin turns it off for someone locked out')

# keeping up to date: the dashboard by itself (a setting), the server told of newer releases
check(c.get('/api/admin/settings').json()['dashboard_auto'] is True and c.put('/api/admin/settings', json={'dashboard_auto': False}).json()['dashboard_auto'] is False, 'the dashboard updates itself unless turned off')
from bibcat_server import updates as U
U._cache.update(release='server-v9.9.9', checked=10**12)
rel = c.get('/api/admin/info').json()['release']
check(rel['latest'] == 'v9.9.9' and rel['newer'] is True and rel['install'] in ('pip', 'checkout', 'docker'), f'info says a newer release is out, and how this server was installed ({rel})')
check(U.newer('server-v0.1.1') and U.newer('server-v0.2.0') and not U.newer('server-v0.1.0') and not U.newer('server-v0.0.9'), 'a release after this one (0.1.0) is newer; 0.1.0 itself and before are not')
rels = [{'tag_name': 'extension-v1.2.0'}, {'tag_name': 'server-v1.0.10'}, {'tag_name': 'server-v1.1.0', 'draft': True}, {'tag_name': 'server-v2.0.0', 'prerelease': True},
        {'tag_name': 'v1.0.4'}, {'tag_name': 'server-v1.0.9'}, {'tag_name': 'server-vx'}]
check(U.newest_tag(rels, 'server-v') == 'server-v1.0.10', "the server's newest release found by its tag (not the extension's, a draft or a prerelease; 1.0.10 after 1.0.9)")
check(U.newest_tag([{'tag_name': 'extension-v1.2.0'}], 'server-v') is None and U.shown('server-v1.0.10') == 'v1.0.10', 'none of its own: none; said as v1.0.10')
check(c.post('/api/admin/server/update').status_code in (409, 502) and a3.post('/api/admin/server/update').status_code == 403, 'updating the server: only on its computer, and not a working copy (this one)')

# "stay signed in" unticked: a cookie for as long as the browser's open, a day at most on the server
k1 = TestClient(app, follow_redirects=False, client=('192.0.2.70', 1))
r = k1.post('/api/login', json=J(username='ann', password='annpass99', keep=False))
sc = r.headers.get('set-cookie', '').lower()
check(r.status_code == 200 and 'bibcat_session=' in sc and 'max-age' not in sc.split('bibcat_session=')[1].split(',')[0], 'not staying signed in: the sign-in cookie lasts as long as the browser')
row = app.state.db.one('select expires_at - created_at d from sessions order by created_at desc limit 1')
check(row['d'] <= 86400 + 1, 'and a day at most on the server')
check(c.get('/api/server').json()['keep'] is True, 'the sign-in page is told it may offer staying signed in')

# Tailscale on the server's computer (none here: the tests don't touch it); serving only from there
check(c.get('/api/admin/tailscale').json() == {'installed': False, 'here': True}, 'Tailscale: what the server computer has (none here)')
from bibcat_server import tailscale as TS
calls = []
TS.serve = lambda on, port: calls.append((on, port)); TS.status = lambda port: {'installed': True, 'serving': bool(calls and calls[-1][0])}
check(c.post('/api/admin/tailscale/serve', json={'on': True}).json()['serving'] is True and calls[-1][0] is True, 'serving at its HTTPS address, turned on')
check(a3.post('/api/admin/tailscale/serve', json={'on': False}).status_code == 403, 'and only from the server computer')
def _needs(on, port): raise TS.NeedsEnabling('https://login.tailscale.com/admin/dns')
TS.serve = _needs
r = c.post('/api/admin/tailscale/serve', json={'on': True})
check(r.status_code == 409 and r.json()['enable'].endswith('/admin/dns'), 'the tailnet’s HTTPS off: it says where to turn it on')

# the security record: sign-ins and failures, changes, an admin's doings; each account sees its own
e1 = TestClient(app, follow_redirects=False, client=('192.0.2.80', 1), headers={'User-Agent': 'TestAgent/1'})
e1.post('/api/login', json=J(username='ann', password='nope nope'))
e1.post('/api/login', json=J(username='ghost', password='nope nope'))
e1.post('/api/login', json=J(username='ann', password='annpass99'))
ev = c.get('/api/admin/events').json()
kinds = [(e['kind'], e['username'], e['tried']) for e in ev['events'][:3]]
check(kinds == [('login_ok', 'ann', None), ('login_fail', None, 'ghost'), ('login_fail', 'ann', 'ann')] and ev['events'][0]['ip'] == '192.0.2.80' and ev['events'][0]['agent'] == 'TestAgent/1', f'signing in and failing are kept, with where from ({kinds})')
check(any(f['ip'] == '192.0.2.80' and f['count'] >= 2 for f in ev['failures_24h']), 'failures in the last day, by address')
ann_ev = c.get('/api/admin/events', params={'user': ann_id}).json()['events']
check(ann_ev and all(e['user_id'] == ann_id for e in ann_ev), "one account's record only")
c.patch(f'/api/admin/users/{ann_id}', json={'disabled': True}); c.patch(f'/api/admin/users/{ann_id}', json={'disabled': False})
top = c.get('/api/admin/events').json()['events'][:2]
check([e['kind'] for e in top] == ['unsuspended', 'suspended'] and top[0]['actor'] == 'boss', "an admin's doings, and whose")
check(top[0]['category'] == 'admin' and top[0]['result'] == 'ok' and top[0]['who']['username'] == 'ann' and top[0]['by']['username'] == 'boss', f"each: its kind, how it went, whom it's about and who did it ({top[0]})")
bad = c.get('/api/admin/events', params={'show': 'bad'}).json()
check(bad['events'] and all(e['result'] in ('bad', 'warn') for e in bad['events']) and bad['total'] == len([1 for e in c.get('/api/admin/events', params={'limit': 200}).json()['events'] if e['result'] != 'ok']), 'only what went wrong')
sign = c.get('/api/admin/events', params={'show': 'signin'}).json()['events']
check(sign and all(e['category'] == 'signin' for e in sign), 'only signing in and out')
mine = e1.post('/api/login', json=J(username='ann', password='annpass99')) and e1.get('/api/me/events').json()['events']
check(mine and all(e['user_id'] == ann_id for e in mine) and mine[0]['kind'] == 'login_ok', 'each account sees its own record')
check(mine[0]['here'] is True and mine[0]['category'] == 'signin', f"from this browser, marked so ({mine[0].get('here')})")
# guessing the current password (a session borrowed): counted as failed sign-ins, held off as they are
gs = TestClient(app, follow_redirects=False, client=('192.0.2.81', 1))
gs.post('/api/login', json=J(username='ben', password='benpass99'))
codes = [gs.post('/api/me/password', json={'current': f'guess{i}xx', 'new': 'whatever99'}).status_code for i in range(6)]
n = c.get('/api/admin/settings').json()['login_tries']
check(codes[:n] == [403] * n and set(codes[n:]) == {429}, f'guessing the current password: held off after as many as signing in allows ({n}: {codes})')
check(c.get('/api/admin/events', params={'user': ben_id}).json()['events'][0]['kind'] == 'password_wrong', 'and kept in the record')
check(c.put('/api/admin/settings', json={'log_days': 3}).status_code == 400 and c.put('/api/admin/settings', json={'log_days': 30}).json()['log_days'] == 30, 'kept 7 to 365 days')

# sync: changes kept in the order they came, each once; a whole copy now and then; each account its own
sa = TestClient(app, follow_redirects=False, client=('192.0.2.90', 1)); sb = TestClient(app, follow_redirects=False, client=('192.0.2.91', 1))
sa.post('/api/login', json=J(username='ann', password='annpass99')); sb.post('/api/login', json=J(username='ben', password='benpass99'))
st0 = sa.get('/api/sync/state').json()
check(st0 == {'snapshot': None, 'ops': [], 'head': 0}, 'sync: nothing kept yet for a new account')
check(sa.put('/api/sync/snapshot', json={'seq': 0, 'first': True, 'body': {'state': {'workspaces': []}}}).json()['seq'] == 0, 'the first copy (the browser’s own data to start from)')
check(sa.put('/api/sync/snapshot', json={'seq': 0, 'first': True, 'body': {}}).status_code == 409, "another browser's first copy, after it: refused (it takes this one's)")
ann_key = sa.get('/api/me').json()['space']
check(sa.get('/api/sync/state', headers={'X-Bibcat-Account': ann_key}).status_code == 200 and sa.get('/api/sync/state', headers={'X-Bibcat-Account': 'someone-else'}).status_code == 409, "the data asked for as another account than the one signed in: refused")
r = sa.post('/api/sync/ops', json={'device': 'd1', 'ops': [{'id': 'a1', 'body': {'op': 'patch'}}, {'id': 'a2', 'body': {'op': 'move'}}]}).json()
check([a['seq'] for a in r['acked']] == [1, 2] and r['head'] == 2, 'changes numbered in the order they came')
r = sa.post('/api/sync/ops', json={'device': 'd1', 'ops': [{'id': 'a2', 'body': {'op': 'move'}}, {'id': 'a3', 'body': {'op': 'remove'}}]}).json()
check([a['seq'] for a in r['acked']] == [2, 3], 'sent again (an answer lost): kept once, its number as before')
since = sa.get('/api/sync/ops', params={'after': 1}).json()
check([o['id'] for o in since['ops']] == ['a2', 'a3'] and since['ops'][0]['device'] == 'd1' and since['ops'][1]['body'] == {'op': 'remove'}, 'changes after a number, as sent')
check(sb.get('/api/sync/state').json()['head'] == 0 and sb.get('/api/sync/ops', params={'after': 0}).json()['ops'] == [], "another account doesn't see them")
check(sa.put('/api/sync/snapshot', json={'seq': 3, 'body': {'state': {'workspaces': [1]}}}).json()['seq'] == 3 and sa.put('/api/sync/snapshot', json={'seq': 2, 'body': {}}).status_code == 409, 'a newer copy kept; an older one refused')
check(sa.put('/api/sync/snapshot', json={'seq': 99, 'body': {}}).status_code == 400, 'a copy past the changes kept: refused')
full = sa.get('/api/sync/state').json()
check(full['snapshot']['seq'] == 3 and full['snapshot']['body'] == {'state': {'workspaces': [1]}} and full['ops'] == [], 'starting again: the copy, and the changes after it (none)')
big = {'id': 'big', 'body': {'x': 'y' * 200000}}
check(sa.post('/api/sync/ops', json={'device': 'd1', 'ops': [big]}).status_code == 200, 'sync takes bigger bodies than the rest of the API (a whole bibcat)')
check(TestClient(app).get('/api/sync/state').status_code == 401, 'and only signed in')
import gzip as _gz, json as _js
packed = _gz.compress(_js.dumps({'device': 'd1', 'ops': [{'id': 'gz1', 'body': {'note': 'z' * 50000}}]}).encode())
r = sa.post('/api/sync/ops', content=packed, headers={'Content-Type': 'application/json', 'Content-Encoding': 'gzip'})
check(r.status_code == 200 and r.json()['acked'][0]['id'] == 'gz1' and len(packed) < 2000, f'sent gzipped (as the extension does with what is big): taken ({len(packed)} bytes for 50 KB)')
bomb = _gz.compress(b'{"device":"x","ops":[{"id":"b","body":"' + b'0' * (33 * 1024 * 1024) + b'"}]}')
check(sa.post('/api/sync/ops', content=bomb, headers={'Content-Type': 'application/json', 'Content-Encoding': 'gzip'}).status_code == 413, f'a "zip bomb" ({len(bomb)} bytes unpacking past 32 MB): refused')
# the PDFs attached to references: kept by their SHA-256, the account's own
import hashlib as _hl
pdf = b'%PDF-1.4 a paper' * 1000; h = _hl.sha256(pdf).hexdigest()
check(sa.put(f'/api/files/{h}', content=pdf, headers={'Content-Type': 'application/octet-stream'}).json() == {'hash': h, 'bytes': len(pdf)}, 'a PDF: kept, under its hash')
check(sa.get(f'/api/files/{h}').content == pdf and sa.get('/api/files').json()['files'] == [{'hash': h, 'bytes': len(pdf)}], 'and handed back, and listed')
check(sb.get(f'/api/files/{h}').status_code == 404 and sb.get('/api/files').json()['files'] == [], "another account's: not there for it")
check(sa.put(f'/api/files/{"0" * 64}', content=pdf).status_code == 400 and sa.put('/api/files/notahash', content=pdf).status_code == 400, 'not what it is named for, or not a hash: refused')
check(sa.get(f'/api/files/{"0" * 64}').status_code == 404 and sa.get('/api/files/..%2F..%2Fbibcat.db').status_code in (400, 404), 'one not there, or a path out of the folder: not found')
check(sa.delete(f'/api/files/{h}').status_code == 200 and sa.get(f'/api/files/{h}').status_code == 404, 'deleted')
check(TestClient(app, follow_redirects=False, client=('192.0.2.92', 1)).get('/api/files').status_code == 401, 'signed out: none')

r = sa.get('/api/sync/state', headers={'Accept-Encoding': 'gzip'})
check(r.headers.get('content-encoding') == 'gzip', 'answers worth it come back gzipped')

# shared workspaces and the mailbox
ws = {'id': 'w1', 'type': 'workspace', 'name': 'Research', 'categories': []}
r = sa.post('/api/sync/shares', json={'root': 'w1', 'body': {'workspaces': [ws]}})
check(r.status_code == 200 and r.json()['created'], 'a workspace shared: data of its own, its owner the account')
sid = r.json()['id']
check(sa.post('/api/sync/shares', json={'root': 'w1', 'body': {'workspaces': [ws]}}).json() == {'id': sid, 'created': False}, 'asked again for the same workspace: the same one')
check(sa.post('/api/sync/shares', json={'root': 'w2', 'body': {'workspaces': [ws]}}).status_code == 400, "a copy that isn't the workspace named: refused")
check(sb.get(f'/api/sync/shares/{sid}/state').status_code == 404 and sb.get(f'/api/shares/{sid}').status_code == 404, "someone not in it doesn't see it")
check(sa.post(f'/api/shares/{sid}/invites', json={'username': 'nobody-here', 'role': 'editor'}).status_code == 404, 'asking no account: refused')
check(sa.post(f'/api/shares/{sid}/invites', json={'username': 'ann', 'role': 'editor'}).status_code == 409, 'asking yourself: refused')
check(sa.post(f'/api/shares/{sid}/invites', json={'username': 'ben', 'role': 'owner'}).status_code == 400, 'asked as an owner: refused (handed on later)')
info = sa.post(f'/api/shares/{sid}/invites', json={'username': 'ben', 'role': 'viewer', 'name': 'Research', 'symbol': '🔬'}).json()
check([i['user']['username'] for i in info['invites']] == ['ben'] and [m['role'] for m in info['members']] == ['owner'], 'ben asked: listed as asked, not in it yet')
check(info['invites'][0]['user']['id'] == ben_id, f"the one asked: their account's id, not the invite's ({info['invites'][0]})")
check(sa.post(f'/api/shares/{sid}/invites', json={'username': 'ben', 'role': 'viewer'}).status_code == 409, 'asked twice: refused')
box = sb.get('/api/mail').json()
inv = box['mail'][0]
check(box['asking'] == 1 and inv['kind'] == 'invite' and inv['from']['username'] == 'ann' and inv['workspace'] == {'name': 'Research', 'symbol': ''} and inv['role'] == 'viewer', f"in ben's mailbox: the invite, from ann, for Research as a viewer (named as the share is, not as asked: {inv['workspace']})")
check(sb.post('/api/mail/delete', json={'ids': [inv['id']]}).json()['ids'] == [], 'an invite not answered yet: not put away')
check(sb.get(f'/api/sync/shares/{sid}/state').status_code == 404, 'not in it before accepting')
check(sb.post(f'/api/mail/{inv["id"]}/answer', json={'accept': True}).json()['answer'] == 'accepted', 'ben accepts')
check(sb.post(f'/api/mail/{inv["id"]}/answer', json={'accept': True}).status_code == 409, 'answered once only')
mine = sb.get('/api/sync/shares').json()['shares']
check(mine == [{'id': sid, 'root': 'w1', 'role': 'viewer', 'head': 0}], 'in it now, as a viewer')
check(sb.get(f'/api/sync/shares/{sid}/state').json()['snapshot']['body']['workspaces'][0]['name'] == 'Research', 'and sees it')
check(sb.post(f'/api/sync/shares/{sid}/ops', json={'device': 'b', 'ops': [{'id': 'x1', 'body': {}}]}).status_code == 403, "a viewer's changes: refused")
reply = sa.get('/api/mail').json()
check(reply['asking'] == 1 and reply['mail'][0]['kind'] == 'reply' and reply['mail'][0]['answer'] == 'accepted' and reply['mail'][0]['from']['username'] == 'ben' and reply['mail'][0]['seen'] is None, 'ann gets the answer by mail (counted, not read yet)')
sa.post('/api/mail/seen', json={'ids': [m['id'] for m in reply['mail']]})
reply = sa.get('/api/mail').json()
check(reply['asking'] == 0 and reply['mail'][0]['seen'], 'read: not counted any more')
sb.post('/api/mail/seen', json={'ids': [inv['id']]})
check(sb.get('/api/mail').json()['asking'] == 0, "an answered invite, read: not counted")
r = sa.post(f'/api/sync/shares/{sid}/ops', json={'device': 'a', 'ops': [{'id': 's1', 'body': {'v': 1, 'ops': []}}]}).json()
check(r['head'] == 1 and sb.get(f'/api/sync/shares/{sid}/ops', params={'after': 0}).json()['ops'][0]['id'] == 's1', "the owner's changes reach the others")
check(sa.put(f'/api/shares/{sid}/members/{ann_id}', json={'role': 'viewer'}).status_code == 409, "the owner can't change their own role (hands it on instead)")
ben_id = sb.get('/api/me').json()['id']
sa.put(f'/api/shares/{sid}/members/{ben_id}', json={'role': 'editor'})
check(sb.post(f'/api/sync/shares/{sid}/ops', json={'device': 'b', 'ops': [{'id': 'x2', 'body': {}}]}).status_code == 200, 'made an editor: changes it')
check(sb.put(f'/api/shares/{sid}/members/{ann_id}', json={'role': 'viewer'}).status_code == 403, "an editor can't change others")
check(sa.delete(f'/api/shares/{sid}/members/{ann_id}').status_code == 409, "the owner can't leave without handing it on")
info = sa.put(f'/api/shares/{sid}/members/{ben_id}', json={'role': 'owner'}).json()
check({m['username']: m['role'] for m in info['members']} == {'ben': 'owner', 'ann': 'manager'}, 'handed on: ben the owner, ann a manager')
check(sb.post('/api/mail/delete', json={'ids': [inv['id']]}).json()['ids'] == [inv['id']] and sb.get('/api/mail').json()['mail'] == [], 'answered: put away')
check(sb.post('/api/mail/restore', json={'ids': [inv['id']]}).json()['ids'] == [inv['id']] and len(sb.get('/api/mail').json()['mail']) == 1, 'and back again (undo)')
check(sa.delete(f'/api/shares/{sid}/members/{ann_id}').json() == {'ok': True} and sa.get('/api/sync/shares').json()['shares'] == [], 'ann leaves')
info = sb.post(f'/api/shares/{sid}/invites', json={'username': 'ann', 'role': 'editor', 'name': 'Research'}).json()
mid = info['invites'][0]['mail']
sb.delete(f'/api/shares/{sid}/invites/{mid}')
check(sa.get('/api/mail').json()['asking'] == 0, 'an invite taken back: gone from the mailbox')
sb.post(f'/api/shares/{sid}/invites', json={'username': 'ann', 'role': 'editor', 'name': 'Research'})
decl = sa.get('/api/mail').json()['mail'][0]
sa.post(f'/api/mail/{decl["id"]}/answer', json={'accept': False})
check(sa.get('/api/sync/shares').json()['shares'] == [] and sb.get('/api/mail').json()['mail'][0]['answer'] == 'declined', 'declined: not in it, and the owner told')
sb.post(f'/api/shares/{sid}/invites', json={'username': 'ann', 'role': 'editor', 'name': 'Research'})
late = sa.get('/api/mail').json()['mail'][0]
check(sb.delete(f'/api/sync/shares/{sid}').status_code == 200 and sb.get('/api/sync/shares').json()['shares'] == [], 'the owner deletes it: gone')
check(all(m['id'] != late['id'] for m in sa.get('/api/mail').json()['mail']), 'its invites not answered yet go with it')
check(len(sb.get('/api/mail').json()['mail']) >= 2, 'answered mail stays')

# letting go, leaving, stopping: told by mail; finding whom to invite
ws = {'id': 'w9', 'type': 'workspace', 'name': 'Plans', 'symbol': '', 'categories': []}
s9 = sa.post('/api/sync/shares', json={'root': 'w9', 'body': {'workspaces': [ws]}}).json()['id']
check([x['username'] for x in sa.get('/api/users/search', params={'q': 'be'}).json()['users']] == ['ben'] and sa.get('/api/users/search', params={'q': 'ann'}).json()['users'] == [], 'search: by username, not oneself')
check([x['username'] for x in sa.get('/api/users/search', params={'q': 'bn'}).json()['users']] == ['ben'], "search: its letters in order, others between ('bn': ben)")
check(all(x['twofa'] is False for x in sa.get('/api/users/search', params={'q': 'b'}).json()['users']), 'search: whether someone has 2FA, not said')
check(sa.put(f'/api/sync/shares/{s9}/snapshot', json={'seq': 0, 'body': {'workspaces': [{'id': 'other', 'type': 'workspace', 'name': 'X', 'categories': []}]}}).status_code == 400
      and sa.put(f'/api/sync/shares/{s9}/snapshot', json={'seq': 0, 'body': {'workspaces': []}}).status_code == 400, "a share's copy: its own workspace only, nothing else")
sa.post('/api/sync/ops', json={'device': 'a', 'ops': []})
sa.post(f'/api/shares/{s9}/invites', json={'username': 'ben', 'role': 'editor', 'name': 'Plans'})
sb.post(f"/api/mail/{sb.get('/api/mail').json()['mail'][0]['id']}/answer", json={'accept': True})
sa.post(f'/api/sync/shares/{s9}/ops', json={'device': 'a', 'ops': [{'id': 'n1', 'body': {'v': 1, 'ops': [{'o': 'set', 'id': 'w9', 'f': {'name': 'Big plans'}}]}}]})
sa.delete(f'/api/shares/{s9}/members/{ben_id}')
m = sb.get('/api/mail').json()['mail'][0]
check(m['kind'] == 'removed' and m['from']['username'] == 'ann' and m['workspace']['name'] == 'Big plans', f"let go: ben told by mail, the workspace as it's called now ({m['kind']}, {m['workspace']})")
sa.post(f'/api/shares/{s9}/invites', json={'username': 'ben', 'role': 'viewer', 'name': 'Big plans'})
sb.post(f"/api/mail/{sb.get('/api/mail').json()['mail'][0]['id']}/answer", json={'accept': True})
sb.delete(f'/api/sync/shares/{s9}')
m = sa.get('/api/mail').json()['mail'][0]
check(m['kind'] == 'left' and m['from']['username'] == 'ben', f'ben leaves: the owner told ({m["kind"]})')
sa.post(f'/api/shares/{s9}/invites', json={'username': 'ben', 'role': 'viewer', 'name': 'Big plans'})
sb.post(f"/api/mail/{sb.get('/api/mail').json()['mail'][0]['id']}/answer", json={'accept': True})
info = sa.post(f'/api/shares/{s9}/end').json()
check([x['username'] for x in info['members']] == ['ann'] and sb.get('/api/sync/shares').json()['shares'] == [] and sb.get('/api/mail').json()['mail'][0]['kind'] == 'removed', 'shared with no one any more: the owner alone, the rest told')
check([x['id'] for x in sa.get('/api/sync/shares').json()['shares']] == [s9], "the owner's still there")
check(sa.get('/api/shares').json()['shares'][-1]['owner'] == {'name': '', 'username': 'ann'}, "each share's owner listed (for the sidebar's tooltip)")

# managers: change it, and what the others may do (not the owner, and never to an owner); their own, down only
s9u = lambda cl: cl.get('/api/mail').json()['mail'][0]['id']
sa.post(f'/api/shares/{s9}/invites', json={'username': 'ben', 'role': 'manager', 'name': 'Big plans'})
sb.post(f'/api/mail/{s9u(sb)}/answer', json={'accept': True})
sc = TestClient(app, follow_redirects=False, client=('192.0.2.92', 1)); sc.post('/api/login', json=J(username='cal', password='calpass99'))
sa.post(f'/api/shares/{s9}/invites', json={'username': 'cal', 'role': 'viewer', 'name': 'Big plans'})
sc.post(f'/api/mail/{s9u(sc)}/answer', json={'accept': True})
check(sb.post(f'/api/sync/shares/{s9}/ops', json={'device': 'b', 'ops': [{'id': 'm1', 'body': {}}]}).status_code == 200, 'a manager changes it')
info = sb.put(f'/api/shares/{s9}/members/{cal_id}', json={'role': 'editor'}).json()
check({x['username']: x['role'] for x in info['members']} == {'ann': 'owner', 'ben': 'manager', 'cal': 'editor'} and [x['username'] for x in info['members']] == ['ann', 'ben', 'cal'], f"a manager makes cal an editor (listed owner, manager, editor) ({info.get('members')})")
check(sb.put(f'/api/shares/{s9}/members/{cal_id}', json={'role': 'owner'}).status_code == 403, 'but not the owner')
check(sb.put(f'/api/shares/{s9}/members/{ann_id}', json={'role': 'editor'}).status_code == 403, "nor changes the owner's role")
check(sb.put(f'/api/shares/{s9}/members/{ben_id}', json={'role': 'owner'}).status_code == 403, 'nor makes themselves the owner')
check(sc.put(f'/api/shares/{s9}/members/{ben_id}', json={'role': 'viewer'}).status_code == 403, "an editor changes no one's role")
info = sb.put(f'/api/shares/{s9}/members/{ben_id}', json={'role': 'editor'}).json()
check({x['username']: x['role'] for x in info['members']}['ben'] == 'editor' and sb.put(f'/api/shares/{s9}/members/{cal_id}', json={'role': 'viewer'}).status_code == 403, 'down to an editor by their own choice: no longer changes roles')

# the rest
check(c.get('/api/admin/info').json()['dashboard']['source'] == 'folder', 'info tells where the dashboard comes from')
check(c.get('/api/admin/backup').content[:15] == b'SQLite format 3', 'the backup is the database')
check(c.get('/../config.toml').status_code == 404 and c.get('/%2e%2e/bibcat.db').status_code == 404, "files outside the dashboard can't be fetched")
check(c.get('/privacy').status_code == 200, '/privacy finds privacy.html')
# The fixes from the docs' review: bad input refused as such (400), not a server error; deleting no invitation said so
check(all(c.post('/api/admin/invites', json=J(days=d)).status_code == 400 for d in ('abc', -1, True, 99999)), 'an invitation for a bad number of days: refused')
check(c.post('/api/admin/invites', json=J(days=0)).status_code == 200 and c.post('/api/admin/invites', json=J()).status_code == 200, 'for 0 days or none: one that never ends')
n_log = len(c.get('/api/admin/events').json()['events'])
check(c.delete('/api/admin/invites/no-such-code').status_code == 404 and len(c.get('/api/admin/events').json()['events']) == n_log, 'deleting an invitation there is none of: 404, nothing recorded')
check(all(c.post(f'/api/mail/{w}', json={'ids': bad}).status_code == 400 for w in ('seen', 'delete', 'restore') for bad in (5, 'x', [1, 'x'], [True])), 'mail ids not a list of numbers: refused')
check(c.post('/api/mail/seen', json={'ids': []}).status_code == 200, 'an empty list: fine')
# lists answered as objects, as the others are
check(isinstance(c.get('/api/admin/users').json().get('users'), list) and isinstance(c.get('/api/admin/invites').json().get('invites'), list)
      and isinstance(c.get('/api/me/sessions').json().get('sessions'), list), 'the users, invitations and sign-ins: each in its own field')
# the database at version 2: its indexes there, and used where looked up by them
from bibcat_server.db import SCHEMA_VERSION as V
check(V == 2, f'the database at version 2 ({V})')
idx_db = DB(pathlib.Path(tempfile.mkdtemp()) / 'bibcat.db')
idx = {r['name'] for r in idx_db.q("select name from sqlite_master where type = 'index'")}
check({'sessions_user', 'sessions_short', 'device_tabs_session', 'device_tabs_device', 'mail_deleted', 'invites_created_by', 'invites_used_by'} <= idx, f'its indexes ({sorted(idx)})')
uses = ' '.join(r[3] for r in idx_db.q("explain query plan select 1 from sessions where substr(token, 1, 16) = ? and expires_at > ?", 'x', 0))
check('sessions_short' in uses, f'a sign-in found by its short id through its index ({uses})')
# invitations long used or ended: let go
now = time.time()
idx_db.run("insert into users (username, password, created_at) values ('u', 'x', 0)")
for code, used, ends in (('old-used', now - 200 * 86400, None), ('old-ended', None, now - 200 * 86400), ('fresh', now - 86400, None), ('open', None, None)):
    idx_db.run('insert into invites (code, created_at, used_at, expires_at) values (?, ?, ?, ?)', code, now - 300 * 86400, used, ends)
idx_db.purge_invites()
check({r['code'] for r in idx_db.q('select code from invites')} == {'fresh', 'open'}, 'invitations used or ended longer ago than the record keeps: let go; the rest kept')
check(c.post('/api/logout').status_code == 200 and c.get('/api/me').status_code == 401, 'signing out ends the session')
# Started with no console (pythonw, as Windows' Task Scheduler does): it runs all the same, saying what it says in
# bibcat-server.log in the data folder
import json, socket, subprocess, urllib.request
quiet_dir = tempfile.mkdtemp()
with socket.socket() as s_:
    s_.bind(('127.0.0.1', 0)); quiet_port = s_.getsockname()[1]
code = (f"import sys; sys.stdout = sys.stderr = None; sys.argv = ['bibcat-server', '--data-dir', {quiet_dir!r}, '--port', '{quiet_port}', '--dashboard', {quiet_dir!r}];"
        "from bibcat_server.__main__ import main; main()")
quiet = subprocess.Popen([sys.executable, '-c', code], cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'), env={**os.environ, 'BIBCAT_NO_UPDATES': '1'})
answered = None
for _ in range(60):
    try: answered = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{quiet_port}/api/server', timeout=1).read()); break
    except Exception: time.sleep(.25)
quiet.terminate(); quiet.wait(10)
check(answered and answered.get('bibcat') and os.path.exists(os.path.join(quiet_dir, 'bibcat-server.log')), f'started with no console: it answers, its words in bibcat-server.log ({answered})')

# backups: one made on starting (every 24 hours by default), in backups/ beside the database, gzipped; made by hand,
# listed, downloaded, put back (a copy of how it was first), deleted; only the last backup_keep automatic ones kept
bapp = create_app(C.load(tempfile.mkdtemp(), dashboard=WEB))  # (a server of its own: put back, its data goes back)
c = TestClient(bapp, follow_redirects=False, client=('127.0.0.1', 50002)); c.post('/api/setup', json=J(username='boss', password='correct horse'))
remote = TestClient(bapp, follow_redirects=False, client=('203.0.113.9', 50000))
c.post('/api/admin/users', json=J(username='plain', password='plainpass9'))
sp = TestClient(bapp, follow_redirects=False, client=('192.0.2.99', 1)); sp.post('/api/login', json=J(username='plain', password='plainpass9'))
bk = c.get('/api/admin/backups').json()
check([b['kind'] for b in bk['backups']] == ['auto'] and bk['folder'].endswith('backups') and bk['backups'][0]['name'].endswith('-auto.db.gz'), f"a backup made on starting, beside the database, gzipped ({bk})")
check(remote.get('/api/admin/backups').status_code in (401, 403) and sp.get('/api/admin/backups').status_code == 403, 'backups: admins only')
c.put('/api/me/name', json={'name': 'Before'})
made = c.post('/api/admin/backups').json()
check(made['name'].endswith('-manual.db.gz') and made['backups'][0]['name'] == made['name'], f"made by hand: listed first ({made['name']})")
r = c.get(f"/api/admin/backups/{made['name']}")
check(r.status_code == 200 and r.content[:2] == b'\x1f\x8b' and _gz.decompress(r.content)[:15] == b'SQLite format 3', 'downloaded: the database file, gzipped')
check(all(c.get(f'/api/admin/backups/{x}').status_code == 404 for x in ('..%2Fbibcat.db', 'bibcat.db', 'bibcat-20260101-000000-auto.db')), 'only a backup of the list: nothing else of the folder or beyond')
c.put('/api/me/name', json={'name': 'After'})
rs = c.post(f"/api/admin/backups/{made['name']}/restore")
check(rs.status_code == 200 and rs.json()['before'].endswith('-before.db.gz'), f'put back: a copy of how it was kept first ({rs.json().get("before")})')
check(c.get('/api/me').json()['name'] == 'Before', 'and the data as it was then')
check(c.post('/api/admin/backups/nope.db/restore').status_code == 404, 'a backup not there: refused')
c.put('/api/admin/settings', json={'backup_keep': 1})
for _ in range(2): c.post('/api/admin/backups')
check(c.put('/api/admin/settings', json={'backup_hours': 999}).status_code == 400 and c.get('/api/admin/settings').json()['backup_hours'] == 24, 'how often: 0 to 168 hours')
gone = c.delete(f"/api/admin/backups/{made['name']}").json()
check(made['name'] not in [b['name'] for b in gone['backups']], 'deleted: gone from the list')
kinds = [e['kind'] for e in c.get('/api/admin/events').json()['events']]
check({'backup_made', 'backup_restored', 'backup_deleted'} <= set(kinds), 'each in the security record')
# one from before backups were gzipped (a plain .db): listed, and put back
plain_name = 'bibcat-20260101-000000-manual.db'
with open(os.path.join(bk['folder'], plain_name), 'wb') as f: f.write(c.get('/api/admin/backup').content)
c.put('/api/me/name', json={'name': 'Later'})
check(plain_name in [b['name'] for b in c.get('/api/admin/backups').json()['backups']], 'a backup from before (not gzipped): listed')
check(c.post(f'/api/admin/backups/{plain_name}/restore').status_code == 200 and c.get('/api/me').json()['name'] == 'Before', 'and put back')
# an automatic backup due with nothing new since the newest (sign-ins aside): not made, and said so, by the one it's the
# same as (skipped, not missed); something changed, one is made again
sdir = tempfile.mkdtemp()
def started():  # (the server started again: a backup due is looked at as it starts)
    return TestClient(create_app(C.load(sdir, dashboard=WEB)), follow_redirects=False, client=('127.0.0.1', 50003))
def aged():  # (the backups made, and the last look, two days earlier, in the order they were: one due again)
    folder = os.path.join(sdir, 'backups'); back = 2 * 86400
    for f in os.listdir(folder):
        if f.startswith('bibcat-'): at = os.path.getmtime(os.path.join(folder, f)) - back; os.utime(os.path.join(folder, f), (at, at))
    st = os.path.join(folder, 'state.json'); state = _js.load(open(st))
    if state.get('skipped'): state['skipped']['at'] -= back
    _js.dump(state, open(st, 'w'))
s1 = started(); s1.post('/api/setup', json=J(username='boss', password='correct horse'))
aged(); s2 = started()
autos = lambda cl: [b for b in cl.get('/api/admin/backups').json()['backups'] if b['kind'] == 'auto']
s2.post('/api/login', json=J(username='boss', password='correct horse'))
check(len(autos(s2)) == 2 and not any('unchanged' in b for b in autos(s2)), 'due, the data changed since (an account made): one made')
aged(); s3 = started(); s3.post('/api/login', json=J(username='boss', password='correct horse'))
got = autos(s3)
check(len(got) == 2 and got[0].get('unchanged', 0) > time.time() - 60 and 'unchanged' not in got[1],
      f"due again, nothing new (signed in, that aside): none made; the newest says nothing changed since, looked at now ({got})")
s3.put('/api/me/name', json={'name': 'Changed'})
aged(); s4 = started(); s4.post('/api/login', json=J(username='boss', password='correct horse'))
got = autos(s4)
check(len(got) == 3 and not any('unchanged' in b for b in got), 'something changed: one made again, nothing said skipped')

# being found: /api/hello says it's bibcat to any page (the explore page is another site), the local network's
# browsers allowed to ask; the tailnet's other servers listed to asks from nearby only
r = remote.get('/api/hello', headers={'Origin': 'https://bibcat.ghyeok.com'})
check(r.status_code == 200 and r.json()['bibcat'] and r.json()['version'] and r.headers.get('access-control-allow-origin') == '*', f'/api/hello: bibcat, its version, to any site ({r.json()})')
pf = remote.options('/api/hello', headers={'Origin': 'https://bibcat.ghyeok.com', 'Access-Control-Request-Method': 'GET', 'Access-Control-Request-Private-Network': 'true'})
check(pf.status_code == 204 and pf.headers.get('access-control-allow-private-network') == 'true', 'asked first (a public page reaching the local network): allowed')
check(set(r.json()) == {'bibcat', 'name', 'version'}, 'and nothing else said')
t = remote.get('/api/explore/tailnet')
check(t.status_code == 200 and t.json() == {'servers': []} and t.headers.get('access-control-allow-origin') == '*', f"the tailnet's servers: listed (none, with no Tailscale) ({t.json()})")
# itself in the tailnet's list: at its tailnet address only if it listens there (on 127.0.0.1 alone, refused from
# there); Tailscale serving it over HTTPS, at that address
from bibcat_server import tailscale as TS
real = (TS.status, TS.peers)
TS.peers = lambda: []
TS.status = lambda port: {'installed': True, 'ips': ['100.72.85.21'], 'serving': False, 'url': None, 'name': 'gh-desk'}
for host, want in (('127.0.0.1', []), ('0.0.0.0', ['http://100.72.85.21:8090'])):
    tapp = create_app(C.load(tempfile.mkdtemp(), host=host, port=8090, dashboard=WEB))
    got = [x['url'] for x in TestClient(tapp, client=('127.0.0.1', 1)).get('/api/explore/tailnet').json()['servers']]
    check(got == want, f'listening on {host}: itself in the tailnet list at {want or "no address"} ({got})')
TS.status = lambda port: {'installed': True, 'ips': ['100.72.85.21'], 'serving': True, 'url': 'https://gh-desk.example.ts.net', 'name': 'gh-desk'}
tapp = create_app(C.load(tempfile.mkdtemp(), host='127.0.0.1', port=8090, dashboard=WEB))
got = [x['url'] for x in TestClient(tapp, client=('127.0.0.1', 1)).get('/api/explore/tailnet').json()['servers']]
check(got == ['https://gh-desk.example.ts.net'], f'served over HTTPS by Tailscale: at that address ({got})')
TS.status, TS.peers = real
# hello_from: kept to some networks (a campus's public ones, say); to others, no such thing here
import pathlib
camp = tempfile.mkdtemp(); pathlib.Path(camp, 'config.toml').write_text('hello_from = "163.160.0.0/16, 163.180.0.0/16"\n')
capp = create_app(C.load(camp, dashboard=WEB))
inside, outside = TestClient(capp, client=('163.180.12.34', 1)), TestClient(capp, client=('203.0.113.9', 1))
check(inside.get('/api/hello').status_code == 200 and inside.get('/api/explore/tailnet').status_code == 200, 'hello_from set: answered within those networks')
check(outside.get('/api/hello').status_code == 404 and outside.get('/api/explore/tailnet').status_code == 404
      and outside.options('/api/hello').status_code == 404, f'and to others, as if there were none ({outside.get("/api/hello").json()})')
nobody = tempfile.mkdtemp(); pathlib.Path(nobody, 'config.toml').write_text('hello_from = ""\n')
check(TestClient(create_app(C.load(nobody, dashboard=WEB)), client=('127.0.0.1', 1)).get('/api/hello').status_code == 404, 'empty: to no one')
check(C.load(camp).hello_from == ('163.160.0.0/16', '163.180.0.0/16') and C.load(tempfile.mkdtemp()).hello_from == ('0.0.0.0/0', '::/0'), 'read from config.toml; anyone by default')
# the CSW Studio family's apps on this computer (family.py): written in as a server starts, out as it stops; said, those running, at
# /.well-known/csw-studio.json, to anyone signed in or not (without their pids), so an extension linked with one finds the rest
import os, json as J
os.environ['CSW_STUDIO_HOME'] = tempfile.mkdtemp()
from bibcat_server import family as F
gone = F.register(8090, 'https://gh-desk.example.ts.net:10002/')
there = F.folder()
check(oct(there.stat().st_mode & 0o777) == '0o700' and [p.name for p in there.iterdir()] == ['bibcat-8090.json'], f'written in, atomically, the folder its own ({[p.name for p in there.iterdir()]})')
(there / 'tabcat-8100.json').write_text(J.dumps({'app': 'tabcat', 'version': '0.2.0', 'port': 8100, 'scheme': 'http', 'pid': os.getpid()}))
(there / 'old-1.json').write_text(J.dumps({'app': 'old', 'version': '1', 'port': 1, 'pid': 2 ** 22 + 12345}))
fam = TestClient(app, client=('192.0.2.77', 1)).get('/.well-known/csw-studio.json')
check(fam.status_code == 200 and fam.headers.get('access-control-allow-origin') == '*' and fam.headers.get('cache-control') == 'no-store', f'open to anyone, not kept ({fam.status_code} {dict(fam.headers)})')
check(fam.json() == {'apps': [{'app': 'bibcat', 'version': F.__version__, 'address': 'https://gh-desk.example.ts.net:10002', 'port': 8090, 'scheme': 'http'},
                              {'app': 'tabcat', 'version': '0.2.0', 'port': 8100, 'scheme': 'http'}]}, f'those running, no pids ({fam.json()})')
check(not (there / 'old-1.json').exists(), "one whose server isn't running: taken out")
gone()
check(not (there / 'bibcat-8090.json').exists(), 'out again as it stops')
check(outside.get('/.well-known/csw-studio.json').status_code == 404, 'hello_from: to others, not said')
TS.status = lambda port: {'installed': True, 'serving': True, 'url': 'https://gh-desk.example.ts.net:10002'}
check(F.outside(8090) == 'https://gh-desk.example.ts.net:10002' and F.outside(8090, 'https://proxy.example/') == 'https://proxy.example', 'outside: Tailscale\'s serve, unless set')
TS.status = lambda port: {'installed': True, 'serving': False, 'url': 'https://gh-desk.example.ts.net'}
check(F.outside(8090) == '', 'not served: not known (the port said instead)')
TS.status = real[0]
# (a server stopped as docker or systemd stops one, SIGTERM: taken out all the same, though uvicorn sends itself the signal again)
if os.name != 'nt':
    import signal, socket, subprocess, time as T
    with socket.socket() as so:
        so.bind(('127.0.0.1', 0)); free = so.getsockname()[1]
    run = subprocess.Popen([sys.executable, '-m', 'bibcat_server', '--data-dir', tempfile.mkdtemp(), '--port', str(free), '--dashboard', WEB],
                           env={**os.environ, 'BIBCAT_NO_UPDATES': '1', 'BIBCAT_NO_DIALOG': '1', 'BIBCAT_NO_MDNS': '1', 'BIBCAT_NO_TAILSCALE': '1'}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    mine = there / f'bibcat-{free}.json'
    for _ in range(100):
        if mine.exists(): break
        T.sleep(0.1)
    was = mine.exists(); run.send_signal(signal.SIGTERM); run.wait(15)
    check(was and not mine.exists(), f'stopped with SIGTERM: written in, then out again ({was}, {mine.exists()})')
check(C.load(tempfile.mkdtemp(), public_url='https://x.example/').public_url == 'https://x.example', 'public_url: given, its slash dropped')
from bibcat_server import mdns
check(mdns.lan_addresses('127.0.0.1') == [] and mdns.announce('0.0.0.0', 1) is None, 'mDNS: nothing said for a server on 127.0.0.1, nor in tests')
check(all(not a.startswith(('127.', '169.254.', '100.')) for a in mdns.lan_addresses('0.0.0.0')), f"the addresses said: the local network's only ({mdns.lan_addresses('0.0.0.0')})")
print('all passed' if not failed else f'{len(failed)} failed')
sys.exit(1 if failed else 0)
