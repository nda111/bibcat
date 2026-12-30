"""bibcat's plugin for the CSW Studio server:

- the library, synced by the server's engine (sync=True: /api/bibcat/sync/...). Its form is bibcat 0.1's as it was: a whole copy
  is {items, collections}, each change {kind: 'item' | 'collection', id, value (null: taken away)};
- the PDFs attached to an account's references: since 2.1, files of the person's own, in their My files (corecat's storage, one drive:
  App(picks=True)), which a reference only points at, by node. Where each is used is told to the storage (settle: as the server
  starts, and as a page asks, once its library is in step), so dbcat says it before one is trashed. Those kept the 2.0 way (the data
  folder's bibcat/files/<account>/<sha256>) are put there as the server starts (store_ready), each once (bibcat_moved): the same file
  there already is that one, else in AppData/bibcat; they stay where they were too, for an older bibcat, until the account is deleted
  (each folder says whose it is: OWNER). /api/bibcat/files... goes on
  for 2.0 pages and the extension: what's sent is kept both ways, what's asked for comes from either. No route here trashes or
  replaces a file in the storage: it's the person's. Only the account reads them, and the others in a collection it shares, the PDFs
  that collection's references have (and only through bibcat: the rest of its files aren't theirs to see);
- references sent from one account to another: corecat's app mail (/api/bibcat/mail/send, { works }: corecat 1.3.0), added to the
  library only as the one they're sent to chooses (in the mailbox);
- `add-once` on the bus (and `add`, an older pdfcat's) ({works: CSL-JSON[], key, into, made}: references put in the library, pdfcat's, once for each key) and
  `collections` (those they can be put in), answered by a bibcat page of the account's (through the hub): the server only passes
  them on, to every page open (apps/web/src/added.ts);
- a bibcat-server 0.1's PDFs moved in (from_1x; corecat's migrate moves its accounts and the synced library);
- OpenReview asked for a title, for the reference check (/api/bibcat/openreview): OpenReview answers only its own site's pages, so a
  signed-in account's page asks through its server. Only the title is sent there, by the server.
- a paper's free PDF as it was published, for "Find PDF", from the few proceedings that let no page fetch theirs (PAPER_HOSTS):
  /api/bibcat/cvf (where CVF has a paper of CVPR, ICCV or WACV) and /api/bibcat/paper (the PDF itself, passed on). No other address is
  ever fetched, and nothing of the account is sent.

- tools for askcat's models (tools.py: find, get, add; corecat 1.10), the account's own library only.

It carries bibcat's pages too (web/, put in the wheel by hatch_build.py), for a server's own site (corecat's site.py)."""
import hashlib
import json
import mimetypes
import os
import re
import time
import secrets
import shutil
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

app = App(name='bibcat', version=_version(), caps=['add', 'add-once', 'collections'], sync=True, corecat='>=1.12.0,<2', web=_web(), repo='nda111/bibcat', picks=True, skills='skills')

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


def roots_of(core) -> list[Path]:
    """Both places 2.0's PDFs may be: the data folder's, and the one beside the database where that's another"""
    root, old = files_root(core), Path(core.db.path).parent / 'bibcat' / 'files'
    return [root] + ([old] if old != root else [])


def space_of(core, uid) -> str | None:
    """The account's own key (users.space: random, never another's, given by corecat as it's made), or none"""
    r = core.db.one('select space from users where id = ?', uid)
    return r['space'] if r and r['space'] else None


OWNER = '.owner'  # (in each account's folder: whose it is, its space. SQLite gives the newest account's number again once it's gone,
                  # and corecat 1.8.0 lets it; the folder is named by the number. 2.3.0 and older make folders without it)


def owner_of(folder: Path) -> str | None:
    try:
        return (folder / OWNER).read_text().strip() or None
    except FileNotFoundError:
        return None


def mark(folder: Path, space: str):
    part = folder / f'{OWNER}.{secrets.token_hex(4)}.part'
    part.write_text(space)
    part.replace(folder / OWNER)


ASIDE, ASIDE_NAME = 7 * 86400, re.compile(r'^\d+-(\d+)-[0-9a-f]{8}$')


def put_aside(folder: Path):
    """A folder that's no account's now, out of every read: in bibcat/gone, deleted a week later (tidy_folders). Not at once: a database
    put back from a backup may have the account again, and then an admin can put the folder back by hand"""
    aside = folder.parent.parent / 'gone'
    aside.mkdir(exist_ok=True)
    folder.rename(aside / f'{folder.name}-{int(time.time())}-{secrets.token_hex(4)}')


def owned(core, uid, make=False) -> str:
    """The account's folders, in both places, its own: one of another (a deleted account's of the same number) put aside, one with no
    mark (2.3.0's) marked as the account's; `make`: the data folder's made if it isn't there. Its space; 503 where that can't be"""
    space = space_of(core, uid)
    if not space:
        raise HTTPException(503, 'the account has no key for its files')
    with turn(uid):
        for root in roots_of(core):
            folder = root / str(uid)
            try:
                if folder.is_dir() and owner_of(folder) not in (None, space):
                    put_aside(folder)
                if folder.is_dir() and owner_of(folder) is None:
                    mark(folder, space)
            except OSError as e:
                print(f"bibcat: an earlier account's PDFs could not be put aside, or the folder marked ({uid}): {e}")
                raise HTTPException(503, "the account's files can't be read now")
        if make and not any((root / str(uid)).is_dir() for root in roots_of(core)):
            folder = files_root(core) / str(uid)
            folder.mkdir(parents=True, exist_ok=True)
            mark(folder, space)
    return space


def files_of(core, uid, make=False) -> Path:
    """An account's PDFs kept the 2.0 way: a folder of its own in the data folder (or, if only there, beside the database), never what
    another account of the same number left (owned)"""
    owned(core, uid, make)
    at, old = files_root(core) / str(uid), roots_of(core)[-1] / str(uid)
    return old if not at.is_dir() and old.is_dir() else at


def tidy_folders(core):
    """(As the server starts, and every hour) The folders of accounts there no longer are put aside, those of the others marked as theirs;
    what was put aside a week ago deleted. With no account at all in the database, nothing is touched: it may not be the one these files
    are of"""
    if not core.db.one('select 1 from users'):
        return
    for root in roots_of(core):
        for d in sorted(root.iterdir()) if root.is_dir() else []:
            if not d.is_dir() or not d.name.isdigit() or str(int(d.name)) != d.name:
                continue
            uid = int(d.name)
            try:
                with turn(uid):
                    if space_of(core, uid):
                        owned(core, uid)
                    elif not account(core, uid) and d.is_dir():
                        put_aside(d)
            except (OSError, HTTPException) as e:
                print(f'bibcat: a folder of PDFs not looked after ({uid}): {e}')
        aside = root.parent / 'gone'
        for d in aside.iterdir() if aside.is_dir() else []:
            if (at := ASIDE_NAME.match(d.name)) and time.time() - int(at[1]) > ASIDE:
                shutil.rmtree(d, ignore_errors=True)  # (what's left of it, next time)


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
    space = await run_in_threadpool(owned, core, user['id'], True)
    folder = files_of(core, user['id'])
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
            await run_in_threadpool(keep, core, user['id'], part, target, space)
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


def keep(core, uid, part: Path, target: Path, space: str):
    """A PDF that's come whole: in its place, and in the storage. Not taken there: not kept here either, so it isn't listed as kept, and
    the page that has it sends it again"""
    with turn(uid):
        # (the account deleted as it was sent: no one's now, least of all the next of its number)
        if space_of(core, uid) != space or owner_of(target.parent) != space or not part.is_file():
            raise HTTPException(401, 'the account is gone')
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


def moved_node(core, uid, sha) -> str | None:
    """The node a 2.0 PDF of the account's was put in the storage as (bibcat_moved), if any"""
    r = core.db.one('select node from bibcat_moved where account = ? and sha256 = ?', uid, sha)
    return r['node'] if r else None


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
        if not space_of(core, uid) or owner_of(path.parent) != space_of(core, uid):  # (never another's of the number: owned first)
            return None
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
        tidy_folders(app.core)
        _move_in(app.core)


_moving, _stopped = threading.Lock(), None  # (_stopped: when the mover stopped for want of room on the disk)
AGAIN = 86400


@app.on('tidy')
def go_on():
    """(asked every hour) The folders of deleted accounts put aside, or deleted. The mover stopped for want of room a day ago: again, in a thread of its
    own"""
    tidy_folders(app.core)
    if _stopped and time.time() - _stopped >= AGAIN and not _moving.locked():
        threading.Thread(target=move_in, args=(app.core.store,), daemon=True).start()


def _move_in(core):
    global _stopped
    # (those merged with another file have its node now)
    for row in core.db.q('select account, sha256, node from bibcat_moved'):
        n = live(core, row['node'])
        if n and n['id'] != row['node']:
            core.db.run('update bibcat_moved set node = ? where account = ? and sha256 = ?', n['id'], row['account'], row['sha256'])
    n = 0
    for at in roots_of(core):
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


# ---- OpenReview, for the reference check (a page can't ask it itself: it answers only openreview.net's pages)
# It has two: the newer has what came since about 2023 (and older works put in since), the older one the conferences before (ICLR 2013 to 2023)
_OR_TEST = os.environ.get('BIBCAT_OPENREVIEW_URL')  # (another address for both, only for tests)
OPENREVIEW = _OR_TEST or 'https://api2.openreview.net/notes/search'
OPENREVIEW_OLDER = _OR_TEST or 'https://api.openreview.net/notes/search'
_OR_MINUTE = {'newer': 20, 'older': 5}  # (questions a minute, as each allows)
_OR_KEPT, _OR_SINCE = 24 * 3600, 2024  # (answers kept a day; from this year on, nothing new is in the older one)
_or_lock, _or_asked, _or_known = threading.Lock(), {'newer': [], 'older': []}, {}  # (when each was asked; (which, title) -> when, works)


def _or_get(which: str, params: dict) -> tuple[int, dict]:
    """OpenReview's search asked (the standard library's: nothing more installed); its status and its answer"""
    import urllib.error
    import urllib.parse
    import urllib.request
    q = urllib.request.Request(f'{OPENREVIEW if which == "newer" else OPENREVIEW_OLDER}?{urllib.parse.urlencode(params)}', headers={'User-Agent': 'bibcat-server', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(q, timeout=10) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, {}


def _value(c: dict, key: str):
    v = c.get(key)
    return v.get('value') if isinstance(v, dict) else v


def _or_work(n: dict) -> dict | None:
    """One of its notes as the check reads a work: title, people, year, venue, and where it is"""
    c = n.get('content') or {}
    title = _value(c, 'title')
    if not isinstance(title, str) or not title.strip():
        return None
    venue = _value(c, 'venue') or ''
    years = re.findall(r'\b(?:19|20)\d\d\b', venue)
    when = n.get('pdate') or n.get('odate') or n.get('cdate')
    year = int(years[-1]) if years else (time.gmtime(when / 1000).tm_year if isinstance(when, (int, float)) else None)
    html = _value(c, 'html') or ''
    doi = re.sub(r'^https?://(?:dx\.)?doi\.org/', '', html) if re.match(r'^https?://(?:dx\.)?doi\.org/10\.', html or '') else ''
    authors = [a for a in (_value(c, 'authors') or []) if isinstance(a, str)]
    return {'id': n.get('forum') or n.get('id'), 'title': title.strip(), 'authors': authors, 'year': year, 'venue': venue, 'venueid': _value(c, 'venueid') or '', 'doi': doi}


def _or_turn(which: str):
    """One more question to it, if it allows one now; else 429 with how many seconds until it does (`wait`: the page asks again then, as
    the hub waits only so long for an answer)"""
    with _or_lock:
        now, asked = time.monotonic(), _or_asked[which]
        asked[:] = [t for t in asked if now - t < 61]
        if len(asked) >= _OR_MINUTE[which]:
            raise HTTPException(429, {'wait': int(asked[0] + 61 - now) + 1})
        asked.append(now)


def _or_works(which: str, title: str) -> list[dict]:
    key = (which, title.lower())
    had = _or_known.get(key)
    if had and time.time() - had[0] < _OR_KEPT:
        return had[1]
    _or_turn(which)
    try:
        status, said = _or_get(which, {'term': title, 'type': 'terms', 'content': 'title', 'source': 'forum', 'limit': 8})
    except (OSError, ValueError):
        raise HTTPException(502, 'openreview')
    if status != 200:
        raise HTTPException(429 if status == 429 else 502, 'openreview')
    works = [w for w in (_or_work(n) for n in (said.get('notes') or [])) if w]
    if len(_or_known) > 2000:
        _or_known.clear()
    _or_known[key] = (time.time(), works)
    return works


@app.route.get('/openreview')
async def openreview(user, title: str = '', year: int = 0):
    """Works OpenReview has of a title, as the check reads them: at most 8 of each of its two. The older one is asked only if the newer has
    none called so, and the work (cited as of `year`, if known; it isn't sent there) may be old enough. 502: it didn't answer; 429: too many"""
    title = re.sub(r'\s+', ' ', title).strip()[:300]
    if len(title) < 4:
        raise HTTPException(400, 'title')

    def same(a: str):
        return re.sub(r'[\W_]+', '', a.lower())

    def asked():
        newer = _or_works('newer', title)
        if year >= _OR_SINCE or any(same(w['title']) == same(title) for w in newer):
            return newer
        return _or_works('older', title) + newer
    return {'works': await run_in_threadpool(asked)}


# ---- A paper's PDF as it was published, for "Find PDF" (these sites let no page fetch theirs)
PAPER_HOSTS = {'openaccess.thecvf.com', 'aclanthology.org', 'proceedings.neurips.cc', 'papers.nips.cc', 'proceedings.mlr.press'}
CVF_SINCE = {'CVPR': 2013, 'ICCV': 2013, 'WACV': 2020}
MAX_PAPER, MAX_LIST = 100 * 1024 * 1024, 40 * 1024 * 1024
_PAPERS_MINUTE = 20  # (an account's, of both routes)
_paper_lock, _paper_asked, _paper_now = threading.Lock(), {}, threading.BoundedSemaphore(4)
_cvf_lock, _cvf_known, _CVF_KEPT = threading.Lock(), {}, 24 * 3600  # ((conference, year) -> when, its papers)


def _paper_at(url: str) -> str:
    """The address, if it's one that may be fetched: https, at one of PAPER_HOSTS, nothing else in it; else ValueError"""
    from urllib.parse import urlsplit
    u = urlsplit(url)
    if u.scheme != 'https' or u.netloc.lower() not in PAPER_HOSTS or not u.path.startswith('/') or re.search(r'[\s\\\x00-\x1f\x7f]', url):
        raise ValueError('not an address papers are fetched from')
    return url


def _paper_open(url: str, timeout: float):
    """One address asked, no redirect followed: (status, where it leads, what can be read)"""
    import urllib.error
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    q = urllib.request.Request(url, headers={'User-Agent': 'bibcat-server'})
    try:
        r = urllib.request.build_opener(Stay).open(q, timeout=timeout)
        return r.status, '', r
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Location') or '', e


def _paper_get(url: str, limit: int, seconds: float, pdf: bool = False):
    """What's at an address, in a file of its own (its start), with its size. Each redirect is checked as the address was. ValueError: not
    allowed, too big, or not a PDF where one's wanted; OSError: it didn't come; LookupError: there's none"""
    import http.client
    import tempfile
    from urllib.parse import urljoin
    end = time.monotonic() + seconds
    for _ in range(5):
        status, to, r = _paper_open(_paper_at(url), min(15, seconds))
        with r:
            if status in (301, 302, 303, 307, 308) and to:
                url = urljoin(url, to)
                continue
            if status in (404, 410):
                raise LookupError(url)
            if status != 200:
                raise OSError(f'{status}')
            out, size = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024), 0
            try:
                while chunk := r.read(64 * 1024):
                    if pdf and not size and b'%PDF-' not in chunk[:1024]:
                        raise ValueError('not a PDF')
                    size += len(chunk)
                    if size > limit:
                        raise ValueError('too big')
                    if time.monotonic() > end:
                        raise TimeoutError('too slow')
                    out.write(chunk)
                if pdf and not size:
                    raise ValueError('not a PDF')
            except http.client.HTTPException as e:
                out.close()
                raise OSError(str(e))
            except BaseException:
                out.close()
                raise
            out.seek(0)
            return out, size
    raise OSError('led on and on')


def _paper_turn(uid):
    """One more for the account, if it hasn't had a minute's worth; else 429"""
    with _paper_lock:
        now = time.monotonic()
        asked = _paper_asked[uid] = [t for t in _paper_asked.get(uid, ()) if now - t < 60]
        if len(asked) >= _PAPERS_MINUTE:
            raise HTTPException(429, {'wait': int(asked[0] + 60 - now) + 1})
        asked.append(now)


def _plain(a: str) -> str:
    import unicodedata
    return re.sub(r'[\W_]+', '', ''.join(c for c in unicodedata.normalize('NFKD', a) if not unicodedata.combining(c)).lower())


def _cvf_papers(page: str, at: str) -> dict:
    """The papers in one of CVF's lists: title (its letters) -> [(its authors' letters, its PDF's address)]"""
    from html import unescape
    from urllib.parse import urljoin
    out = {}
    for part in page.split('<dt class="ptitle">')[1:]:
        title, pdf = re.search(r'<a href="[^"]*">(.*?)</a>', part, re.S), re.search(r'href="([^"]+_paper\.pdf)"', part)
        if title and pdf:
            who = ' '.join(re.findall(r'name="query(?:_author)?" value="([^"]*)"', part))
            out.setdefault(_plain(unescape(re.sub(r'<[^>]+>', '', title[1]))), []).append((_plain(unescape(who)), urljoin(at, unescape(pdf[1]))))
    return out


def _cvf_list(conf: str, year: int) -> dict:
    """The papers of a conference's year, kept a day. In some years they're all on its page, in some on a page of all its days
    (?day=all), in some only day by day"""
    from urllib.parse import urljoin
    with _cvf_lock:  # (one list read at a time: they're megabytes)
        had = _cvf_known.get((conf, year))
        if had and time.time() - had[0] < _CVF_KEPT:
            return had[1]
        base, end = f'https://openaccess.thecvf.com/{conf}{year}', time.monotonic() + 26  # (the hub waits 30 seconds for an answer)

        def read(at):
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError('too slow')
            f, _ = _paper_get(at, MAX_LIST, left)
            with f:
                return f.read().decode('utf-8', 'replace')
        try:
            first = read(base)
            papers = _cvf_papers(first, base)
            days = sorted(set(re.findall(r'href="([^"]*\?day=\d{4}-\d\d-\d\d)"', first)))[:7]
            if not papers and 'day=all' in first:
                papers = _cvf_papers(read(f'{base}?day=all'), base)
            if not papers:
                for day in days:
                    for k, v in _cvf_papers(read(urljoin(base, day)), base).items():
                        papers.setdefault(k, []).extend(v)
        except LookupError:
            papers = {}  # (not held that year, or not yet there)
        if len(_cvf_known) >= 12:
            _cvf_known.pop(min(_cvf_known, key=lambda k: _cvf_known[k][0]))
        _cvf_known[(conf, year)] = (time.time(), papers)
        return papers


@app.route.get('/cvf')
def cvf(user, title: str = '', first: str = '', conf: str = '', year: int = 0):
    """Where CVF has the PDF of a paper of this title, by this first author (a surname), in a conference's year: {pdf: its address, or null}"""
    if conf not in CVF_SINCE or not CVF_SINCE[conf] <= year <= time.gmtime().tm_year + 1 or len(_plain(title)) < 4:
        return {'pdf': None}
    _paper_turn(user['id'])
    try:
        there = _cvf_list(conf, year).get(_plain(title), [])
    except (OSError, ValueError) as e:
        print(f'bibcat: CVF, {conf} {year}: {e}')
        raise HTTPException(502, 'cvf')
    return {'pdf': next((pdf for who, pdf in there if _plain(first) in who), None)}


@app.route.get('/paper')
def paper(user, url: str = ''):
    """A paper's PDF from one of PAPER_HOSTS, passed on. 400: not an address there; 404: none there; 502: it didn't come, or isn't a PDF"""
    try:
        _paper_at(url)
    except ValueError:
        raise HTTPException(400, 'url')
    _paper_turn(user['id'])
    if not _paper_now.acquire(blocking=False):
        raise HTTPException(429, {'wait': 5})
    try:
        f, size = _paper_get(url, MAX_PAPER, 80, pdf=True)
    except LookupError:
        raise HTTPException(404)
    except (OSError, ValueError) as e:
        print(f'bibcat: a paper not fetched: {e}')
        raise HTTPException(502, 'paper')
    finally:
        _paper_now.release()

    def read():
        with f:
            while chunk := f.read(256 * 1024):
                yield chunk
    media_type, headers = as_pdf()
    return StreamingResponse(read(), media_type=media_type, headers={**headers, 'Cache-Control': 'no-store', 'Content-Length': str(size)})


from . import tools  # noqa: E402,F401  (its tools: askcat's models' way into the library)
