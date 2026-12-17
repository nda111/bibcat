"""bibcat's plugin for the CSW Studio server:

- the library, synced by the server's engine (sync=True: /api/bibcat/sync/...). Its form is bibcat 0.1's as it was: a whole copy
  is {items, collections}, each change {kind: 'item' | 'collection', id, value (null: taken away)};
- the PDFs attached to an account's references: since 2.1, files of the person's own, in their My files (corecat's storage, one drive:
  App(picks=True)), which a reference only points at, by node. Where each is used is told to the storage (settle: as the server
  starts, and as a page asks, once its library is in step), so dbcat says it before one is trashed. Those kept the 2.0 way (the data
  folder's bibcat/files/<account>/<sha256>) are put there as the server starts (store_ready), each once (bibcat_moved): the same file
  there already is that one, else in AppData/bibcat; they stay where they were too, for an older bibcat. /api/bibcat/files... goes on
  for 2.0 pages and the extension: what's sent is kept both ways, what's asked for comes from either. No route here trashes or
  replaces a file in the storage: it's the person's. Only the account reads them, and the others in a collection it shares, the PDFs
  that collection's references have (and only through bibcat: the rest of its files aren't theirs to see);
- references sent from one account to another: corecat's app mail (/api/bibcat/mail/send, { works }: corecat 1.3.0), added to the
  library only as the one they're sent to chooses (in the mailbox);
- `add` on the bus ({works: CSL-JSON[]}: references put in the library, pdfcat's), answered by a bibcat page of the account's
  (through the hub): the server only passes it on;
- a bibcat-server 0.1's PDFs moved in (from_1x; corecat's migrate moves its accounts and the synced library).

It carries bibcat's pages too (web/, put in the wheel by hatch_build.py), for a server's own site (corecat's site.py)."""
import hashlib
import json
import mimetypes
import re
import time
import secrets
import threading
from importlib.metadata import PackageNotFoundError, version as _dist_version
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from corecat import App
from corecat.served import file_answer
from corecat.storage.store import StoreError


def _version():
    try:
        return _dist_version('bibcat-server')
    except PackageNotFoundError:  # (not installed: run from the folder)
        return '0.0.0'


def _web():
    """bibcat's build: in the wheel, bibcat_server/web; installed editable (development, the tests), apps/web/dist beside it, once
    built; else none (bibcat can't be opened at the server's own site, only at bibcat.ghyeok.com)"""
    here = Path(__file__).resolve().parent
    for at in (here / 'web', here.parents[1] / 'web' / 'dist'):
        if (at / 'index.html').is_file():
            return at
    return None


MAX_FILE = 512 * 1024 * 1024
FILE_NAME = re.compile(r'^[0-9a-f]{64}$')

app = App(name='bibcat', version=_version(), caps=['add'], sync=True, corecat='>=1.6,<2', web=_web(), repo='nda111/bibcat', picks=True)

# (bibcat 2.0's first try at mail, before corecat 1.3.0 had it: made by a step already run on servers that tried it, then gone. Steps are
# never taken away: the server counts them)
app.schema('''
create table if not exists messages (  -- references one account sent another, as mail (gone: corecat's mail has them)
  id integer primary key,
  from_id integer references users(id) on delete set null,
  from_name text not null default '',
  to_id integer not null references users(id) on delete cascade,
  works text not null,               -- (CSL-JSON, a list)
  note text not null default '',
  at real not null,
  seen real,
  added real,                        -- (added to the library by the one it was sent to: when)
  deleted real
);
create index if not exists messages_to on messages(to_id, at);
create index if not exists messages_from on messages(from_id);
''')
app.schema('drop table if exists messages')
# (2.1: each 2.0 PDF copied into the storage, once: which, and its node there)
app.schema('''
create table if not exists bibcat_moved (
  account integer not null references users(id) on delete cascade,
  sha256 text not null,
  node text not null,
  at real not null,
  primary key (account, sha256)
);
''')


def files_root(core) -> Path:
    """Where 2.0 kept the PDFs: the data folder's bibcat/files (not beside the database: an admin may move that). One kept beside the
    database while it was elsewhere is still found there (files_of)"""
    return Path(core.config.data_dir) / 'bibcat' / 'files'


def files_of(core, uid) -> Path:
    """An account's PDFs kept the 2.0 way: a folder of its own in the data folder (or, if only there, beside the database)"""
    at = files_root(core) / str(uid)
    old = Path(core.db.path).parent / 'bibcat' / 'files' / str(uid)
    return old if not at.is_dir() and old.is_dir() else at


def who_is(user):
    """The account, as bibcat reaches its storage"""
    from corecat.storage.store import Who
    return Who(user, 'bibcat', picks=True)


def account(core, uid):
    return core.db.one('select * from users where id = ?', uid)


def live(core, nid) -> dict | None:
    """A node as it is now (one merged into another: that one), or none: gone for good"""
    try:
        return dict(core.store.node(nid))
    except StoreError:
        return None


def having(core, uid, sha):
    """The account's files of this SHA-256 that bibcat may read, in the trash or not, as corecat's rule says (store.may): never another
    of the account's files bibcat merely knows the hash of"""
    user = account(core, uid) if getattr(core, 'store', None) else None
    if not user:
        return
    who = who_is(user)
    for n in core.db.q("""select n.* from store_nodes n join store_objects o on o.id = n.object
                          where n.account = ? and o.sha256 = ? and o.locked = 0 and n.kind = 'file' order by n.made, n.id""", uid, sha):
        if core.store.may(who, n):
            yield n


def stored(core, uid, sha) -> dict | None:
    """The object of the account's file of this SHA-256 in the storage (to read), not one in the trash"""
    for n in having(core, uid, sha):
        if not core.store.in_trash(n):
            return dict(core.db.one('select * from store_objects where id = ?', n['object']))
    return None


def stored_list(core, uid) -> dict:
    """The account's files bibcat has been given, or put there: SHA-256 -> {node, bytes}"""
    if not getattr(core, 'store', None):
        return {}
    out = {}
    for n in core.db.q("""select n.*, o.sha256, o.size from store_nodes n join store_objects o on o.id = n.object
                          join store_grants g on g.node = n.id and g.app = 'bibcat'
                          where n.account = ? and n.kind = 'file' and o.sha256 is not null and o.locked = 0 order by n.made, n.id""", uid):
        if n['sha256'] not in out and not core.store.in_trash(n):
            out[n['sha256']] = {'node': n['id'], 'bytes': n['size']}
    return out


def streamed(core, o):
    media_type, headers = as_pdf()
    return StreamingResponse(core.store.read(o), media_type=media_type, headers={**headers, 'Content-Length': str(o['size'])})


def as_pdf() -> tuple[str, dict]:
    """How a PDF's bytes are answered, whatever they are: to be read by bibcat's pages or downloaded, never opened as a page at the
    server's own address (corecat's served.py)"""
    media_type, headers = file_answer('application/pdf', download=True)
    return media_type, {**headers, 'Cache-Control': 'private, max-age=31536000, immutable'}


@app.route.get('/files')
def list_files(user, core):
    """The files kept for the account, either way: their names (hashes), sizes, and nodes in the storage (if there)"""
    folder = files_of(core, user['id'])
    out = {f.name: {'hash': f.name, 'bytes': f.stat().st_size} for f in sorted(folder.iterdir()) if FILE_NAME.match(f.name)} if folder.is_dir() else {}
    for sha, at in stored_list(core, user['id']).items():
        out.setdefault(sha, {'hash': sha, 'bytes': at['bytes']})['node'] = at['node']
    return {'files': list(out.values())}


@app.route.put('/files/{name}', max_body=MAX_FILE)
async def put_file(name: str, user, request, core):
    """A file, kept if what's sent is what it's named for (its SHA-256); one there already is left as it is"""
    if not FILE_NAME.match(name):
        raise HTTPException(400, 'a file is named by its SHA-256, in hex')
    folder = files_of(core, user['id'])
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if target.is_file():
        try:
            await run_in_threadpool(move_one, core, user['id'], target)
        except StoreError as e:  # (kept here all the same, and read from here: the mover's to go on with)
            print(f'bibcat: a PDF not put in the storage yet ({user["id"]}/{name[:12]}): {e}')
        return {'hash': name, 'bytes': target.stat().st_size}
    digest, size = hashlib.sha256(), 0
    part = folder / f'{name}.{secrets.token_hex(4)}.part'
    said = request.headers.get('content-length', '')
    # (room asked before a byte is kept, by the length said; and as it comes, where that's not said or not true)
    with room(core, user['id'], folder, min(int(said), MAX_FILE) if said.isdigit() else 0) as held:
        try:
            with open(part, 'wb') as out:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_FILE:
                        raise HTTPException(413, 'the file is too big')
                    held.upto(size)
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != name:
                raise HTTPException(400, 'what was sent is not the file it is named for')
            # (sent by a 2.0 page or the extension: kept the old way, and in the storage too, so it's never in one place only. In a
            # thread: cutting a big one takes seconds, and the server goes on answering meanwhile)
            await run_in_threadpool(keep, core, user['id'], part, target)
        except StoreError as e:
            raise HTTPException(e.status, e.detail)
        finally:
            part.unlink(missing_ok=True)
    return {'hash': name, 'bytes': size}


def room(core, uid, folder: Path, more: int):
    """Room for `more` bytes of the account's in the folder 2.0 kept PDFs in, held till the `with` ends (507: none: over the quota, or the
    disk's nearly full). What's in the folder and in the storage too is counted there; what's only in the folder, here."""
    counted = {r['sha256'] for r in core.db.q('select distinct sha256 from store_objects where account = ? and sha256 is not null', uid)}
    only = sum(f.stat().st_size for f in folder.iterdir() if FILE_NAME.match(f.name) and f.name not in counted)
    try:
        return core.store.hold(uid, more, also=only)
    except StoreError as e:
        raise HTTPException(e.status, e.detail)


def keep(core, uid, part: Path, target: Path):
    """A PDF that's come whole: in its place, and in the storage. Not taken there: not kept here either, so it isn't listed as kept, and
    the page that has it sends it again"""
    with turn(uid):
        new = not target.is_file()
        if new:
            part.replace(target)
        try:
            move_one(core, uid, target)
        except Exception:
            if new:
                target.unlink(missing_ok=True)
            raise


_turns: dict[int, threading.RLock] = {}


def turn(uid) -> threading.RLock:
    """One file of an account put in the storage at a time (the same one sent twice at once isn't two there)"""
    return _turns.setdefault(int(uid), threading.RLock())


def shared_file(core, uid, name) -> tuple[str, Path | dict | None]:
    """A PDF another member attached to a reference in a collection shared with this account: one the share's data names (its copy, or a
    change since). (Not one the account merely knows the hash of: it has to be in a share it's in.) ('ok', the file); ('trash', None):
    its owner put it in the trash; ('none', None)"""
    rows = core.db.q("""select distinct m2.user_id from share_members m1 join shares s on s.id = m1.share_id and s.app = 'bibcat'
                        join share_members m2 on m2.share_id = s.id
                        where m1.user_id = ? and m2.user_id != m1.user_id
                          and (exists (select 1 from share_snapshots x where x.share_id = s.id and instr(x.body, ?) > 0)
                               or exists (select 1 from share_ops o where o.share_id = s.id and instr(o.body, ?) > 0))""",
                     uid, name, name)
    state = 'none'
    for r in rows:
        o = stored(core, r['user_id'], name)
        if o:
            return 'ok', o
        # (its 2.0 copy, only while the file it was put in the storage as is there: what its owner trashed or deleted isn't read on)
        moved = core.db.one('select node from bibcat_moved where account = ? and sha256 = ?', r['user_id'], name)
        node = live(core, moved['node']) if moved else None
        if (node and core.store.in_trash(node)) or any(True for _ in having(core, r['user_id'], name)):
            state = 'trash'
        elif node or not moved:
            f = files_of(core, r['user_id']) / name
            if f.is_file():
                return 'ok', f
    return state, None


def own_file(core, uid, name) -> Path | dict | None:
    f = files_of(core, uid) / name
    return f if f.is_file() else stored(core, uid, name)


@app.route.get('/files/{name}/state')
def file_state(name: str, user, core):
    """Whether it can be read here: 'ok', 'trash' (a shared collection's: its owner put it in the trash), 'none'"""
    if not FILE_NAME.match(name):
        raise HTTPException(404)
    return {'state': 'ok' if own_file(core, user['id'], name) else shared_file(core, user['id'], name)[0]}


@app.route.get('/files/{name}')
def get_file(name: str, user, core):
    """One of the account's PDFs, kept either way; or one a shared collection it's in has, attached by another member"""
    if not FILE_NAME.match(name):
        raise HTTPException(404)
    f = own_file(core, user['id'], name) or shared_file(core, user['id'], name)[1]
    if not f:
        raise HTTPException(404)
    if isinstance(f, dict):
        return streamed(core, f)
    media_type, headers = as_pdf()
    return FileResponse(f, media_type=media_type, headers=headers)


@app.route.delete('/files/{name}')
def delete_file(name: str, user, core):
    if not FILE_NAME.match(name):
        raise HTTPException(400)
    (files_of(core, user['id']) / name).unlink(missing_ok=True)
    # (only the 2.0 copy. The file in the storage is left: it may be the person's own, in their files, that a reference only points at
    # (corecat's DB 10); what becomes of it is theirs to say, in dbcat)
    return {'ok': True}


# ---------- 2.0's PDFs copied into the storage (2.1) ----------
def folded(snap, rows) -> dict:
    """A copy and the changes since, as one: id -> reference, id -> collection"""
    try:
        base = json.loads(snap) if snap else {}
    except ValueError:
        base = {}
    items = {i['id']: i for i in base.get('items') or [] if isinstance(i, dict) and i.get('id')}
    colls = {c['id']: c for c in base.get('collections') or [] if isinstance(c, dict) and c.get('id')}
    for row in rows:
        try:
            ch = json.loads(row['body'])
        except ValueError:
            continue
        for c in ch if isinstance(ch, list) else [ch]:
            if not isinstance(c, dict) or not c.get('id'):
                continue
            into = items if c.get('kind') == 'item' else colls if c.get('kind') == 'collection' else None
            if into is None:
                continue
            if isinstance(c.get('value'), dict):
                into[c['id']] = c['value']
            else:
                into.pop(c['id'], None)
    return {'items': items, 'collections': colls}


def library_of(core, uid) -> dict:
    """The account's library as the server has it (its copy and the changes since), `known`: whether it has any"""
    snap = core.db.one("select seq, body from sync_snapshots where user_id = ? and app = 'bibcat'", uid)
    rows = core.db.q("select body from sync_ops where user_id = ? and app = 'bibcat' and seq > ? order by seq", uid, snap['seq'] if snap else -1)
    return folded(snap['body'] if snap else None, rows) | {'known': bool(snap or rows)}


def shares_of(core, uid) -> list:
    """The references of each shared collection the account is in"""
    out = []
    for s in core.db.q("select s.id from share_members m join shares s on s.id = m.share_id where m.user_id = ? and s.app = 'bibcat'", uid):
        snap = core.db.one('select seq, body from share_snapshots where share_id = ?', s['id'])
        rows = core.db.q('select body from share_ops where share_id = ? and seq > ? order by seq', s['id'], snap['seq'] if snap else -1)
        out.append(folded(snap['body'] if snap else None, rows)['items'])
    return out


NOT_NAMED = re.compile(r'[\\/\x00-\x1f]+')


def titled(core, uid) -> dict:
    """Every reference the account has, its own library's and its shared collections' (a PDF may be only in one of those)"""
    items = {}
    for x in shares_of(core, uid):
        items |= x
    return {'items': library_of(core, uid)['items'] | items}


def named(lib, sha) -> tuple[str, tuple]:
    """What a person reads in dbcat: the reference's title (and what kind of file it is), in PDFs; one no reference has, its hash's
    start, in Not linked"""
    for i in lib['items'].values():
        for f in i.get('files') or []:
            if isinstance(f, dict) and f.get('hash') == sha:
                name = NOT_NAMED.sub(' ', str(f.get('name') or '')).strip()
                ext = Path(name).suffix if 1 < len(Path(name).suffix) <= 8 else '.pdf'
                title = NOT_NAMED.sub(' ', str((i.get('csl') or {}).get('title') or '')).strip()[:150].strip()
                return f'{title or name.removesuffix(ext)[:150].strip() or sha[:12]}{ext}', ('PDFs',)
    return f'{sha[:12]}.pdf', ('Not linked',)


def move_one(core, uid, path: Path, lib=None) -> str | None:
    """One 2.0 PDF in the storage, once (its node, or none if there's no storage, or no such account): the same file in My files already
    is that one, else a new one in AppData/bibcat (corecat's ingest sees to that)"""
    store = getattr(core, 'store', None)
    if not store or not FILE_NAME.match(path.name) or not path.is_file():
        return None
    with turn(uid):
        sha = path.name
        done = core.db.one('select node from bibcat_moved where account = ? and sha256 = ?', uid, sha)
        if done:
            return done['node']
        if not account(core, uid):
            return None
        name, folder = named(lib or titled(core, uid), sha)
        node = store.ingest(uid, 'bibcat', path, name, type=mimetypes.guess_type(name)[0] or 'application/octet-stream', folder=folder)['id']
        core.db.run('insert or ignore into bibcat_moved (account, sha256, node, at) values (?, ?, ?, ?)', uid, sha, node, time.time())
        return node


@app.on('store_ready')
def move_in(store):
    """As the server starts (the storage's own move into My files done): every 2.0 PDF not yet in the storage, put there (the old file
    stays; a stop midway goes on at the next start); then where each is used, told to the storage. The disk nearly full (corecat's floor:
    StoreError 507): it stops there, the rest read from where 2.0 kept them, and goes on at the next start, or a day later (go_on)"""
    global _stopped
    with _moving:
        _stopped = None
        _move_in(app.core)


_moving, _stopped = threading.Lock(), None  # (_stopped: when the mover stopped for want of room on the disk)
AGAIN = 86400


@app.on('tidy')
def go_on():
    """(asked every hour) The mover stopped for want of room a day ago: again, in a thread of its own"""
    if _stopped and time.time() - _stopped >= AGAIN and not _moving.locked():
        threading.Thread(target=move_in, args=(app.core.store,), daemon=True).start()


def _move_in(core):
    global _stopped
    # (those merged with another file have its node now)
    for row in core.db.q('select account, sha256, node from bibcat_moved'):
        n = live(core, row['node'])
        if n and n['id'] != row['node']:
            core.db.run('update bibcat_moved set node = ? where account = ? and sha256 = ?', n['id'], row['account'], row['sha256'])
    root = files_root(core)
    roots = [root] + ([old] if (old := Path(core.db.path).parent / 'bibcat' / 'files') != root else [])
    n = 0
    for at in roots:
        if _stopped:
            break
        for d in sorted(at.iterdir()) if at.is_dir() else []:
            if _stopped:
                break
            if not d.is_dir() or not d.name.isdigit():
                continue
            uid, lib = int(d.name), None
            moved = {r['sha256'] for r in core.db.q('select sha256 from bibcat_moved where account = ?', uid)}
            for f in sorted(d.iterdir()):
                if FILE_NAME.match(f.name) and f.name not in moved and f.is_file():
                    lib = lib or titled(core, uid)
                    try:
                        if move_one(core, uid, f, lib):
                            n += 1
                    except StoreError as e:
                        if e.status == 507:
                            _stopped = time.time()
                            print(f'bibcat: the PDFs not in the storage yet stay where they are for now, and are read from there: {e}')
                            break
                        print(f'bibcat: a PDF not put in the storage ({uid}/{f.name[:12]}): {e}')
                    except Exception as e:  # (one that can't be: the rest go on; it's tried again next time)
                        print(f'bibcat: a PDF not put in the storage ({uid}/{f.name[:12]}): {e}')
    if n:
        print(f'bibcat: {n} PDFs put in the storage')
    for u in core.db.q("""select user_id id from sync_snapshots where app = 'bibcat' union select user_id from sync_ops where app = 'bibcat'
                          union select m.user_id from share_members m join shares s on s.id = m.share_id where s.app = 'bibcat'"""):
        try:
            settle(core, u['id'])
        except Exception as e:
            print(f'bibcat: where its PDFs are used not told to the storage ({u["id"]}): {e}')


# ---------- where each file is used (2.1) ----------
def settle(core, uid) -> dict:
    """Where the account's files are used, in the storage as its library has it now: told of each reference's, by its title, and no
    longer of those taken off. Done here, not by a page: the server has all of it (the shared collections too), whichever browser made
    the change, or undid it. Then how each attachment's file is now, for the page: `files` {node as the library has it: {node (as it is
    now), state: 'ok' | 'trash' | 'gone', hash, size, name; in the trash, goes: when it's deleted for good}} (one that's another member's isn't there), `nodes` {hash: node} for those
    kept without one"""
    store, user = core.store, account(core, uid)
    if not user:
        return {'files': {}, 'nodes': {}}
    who, lib = who_is(user), library_of(core, uid)
    moved = {r['sha256']: r['node'] for r in core.db.q('select sha256, node from bibcat_moved where account = ?', uid)}
    has = stored_list(core, uid)
    now = {(u['node'], u['ref']): u for u in store.uses(who)}
    gone = {u['node'] for u in now.values() if u['state'] == 'gone'}
    want, files, nodes = {}, {}, {}
    for shared, items in [(False, lib['items']), *((True, x) for x in shares_of(core, uid))]:
        for i in items.values():
            for f in i.get('files') or []:
                if not isinstance(f, dict) or not f.get('hash'):
                    continue
                said = f.get('node')
                nid = said or (has.get(f['hash']) or {}).get('node') or moved.get(f['hash'])
                n = live(core, nid) if nid else None
                if not n:
                    if said and store._real(said) in gone:
                        files[said] = {'node': said, 'state': 'gone'}
                        want[(store._real(said), i['id'])] = None  # (kept till the page has let go of it)
                    continue
                if n['account'] != uid or n['kind'] != 'file':
                    continue
                # (a shared collection's data is the other members' to write too: a file it names is one bibcat reads already, never one
                # it's given for being named there)
                if shared and not store.may(who, n):
                    continue
                o = core.db.one('select sha256, size from store_objects where id = ?', n['object'])
                want[(n['id'], i['id'])] = str((i.get('csl') or {}).get('title') or f.get('name') or '')[:300]
                files[said or n['id']] = {'node': n['id'], 'state': 'trash' if store.in_trash(n) else 'ok', 'hash': o['sha256'], 'size': o['size'],
                                          'name': None if n['name_locked'] else n['name']}
                if files[said or n['id']]['state'] == 'trash':
                    files[said or n['id']]['goes'] = store.goes(n)
                if not said:
                    nodes[f['hash']] = n['id']
    for (nid, ref), label in want.items():
        if label is not None and ((nid, ref) not in now or now[(nid, ref)]['label'] != label):
            try:
                store.use(who, nid, ref, label)
            except StoreError:  # (in the trash, say: told once it's back)
                pass
    if lib['known']:  # (no library here: nothing to say of what it hasn't)
        for nid, ref in now:
            if (nid, ref) not in want:
                store.unuse(who, nid, ref)
    return {'files': files, 'nodes': nodes}


@app.route.post('/files/settle')
def settle_now(user, core):
    """Asked by a page as its library is in step with the server"""
    return settle(core, user['id'])


@app.from_1x
def from_1x(move):
    """bibcat-server 0.1's PDFs (files/<account>/ beside its database), each account's under its new id; and what each account's
    library holds, for the report"""
    n = 0
    old = Path(move.folder) / 'files'
    for d in sorted(old.iterdir()) if old.is_dir() else []:
        new = move.user(int(d.name)) if d.name.isdigit() else None
        if not new:
            continue
        for f in sorted(d.iterdir()):
            if f.is_file() and FILE_NAME.match(f.name):
                move.copy(f, Path(move.data_dir) / 'bibcat' / 'files' / str(new) / f.name)
                n += 1
    move.moved('files', n)
    held = {'references': 0, 'in the trash': 0, 'collections': 0, 'attached PDFs': 0}
    for _, snap, ops in move.synced():
        for what, k in count(snap, ops).items():
            held[what] += k
    for what, k in held.items():
        move.holds(what, k)


def count(snap, changes):
    """What a library holds: references in it and in the trash, collections, PDFs attached (not in the trash); its copy, then its
    changes (each a whole reference or collection, or null: gone)"""
    items = {i['id']: i for i in (snap or {}).get('items') or [] if isinstance(i, dict) and i.get('id')}
    colls = {c['id'] for c in (snap or {}).get('collections') or [] if isinstance(c, dict) and c.get('id')}
    for ch in changes:
        if not isinstance(ch, dict) or not ch.get('id'):
            continue
        if ch.get('kind') == 'item':
            if isinstance(ch.get('value'), dict):
                items[ch['id']] = ch['value']
            else:
                items.pop(ch['id'], None)
        elif ch.get('kind') == 'collection':
            (colls.add if ch.get('value') else colls.discard)(ch['id'])
    here = [i for i in items.values() if not i.get('trashed')]
    return {'references': len(here), 'in the trash': len(items) - len(here), 'collections': len(colls),
            'attached PDFs': sum(len(i.get('files') or []) for i in here)}
