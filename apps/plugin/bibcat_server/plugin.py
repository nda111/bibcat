"""bibcat's plugin for the CSW Studio server:

- the library, synced by the server's engine (sync=True: /api/bibcat/sync/...). Its form is bibcat 0.1's as it was: a whole copy
  is {items, collections}, each change {kind: 'item' | 'collection', id, value (null: taken away)};
- the PDFs attached to an account's references (/api/bibcat/files...), kept as they are sent, each under its SHA-256 (what the
  library knows it by), in the data folder (bibcat/files/<account>/), apart from the database. Only the account can read them, and the
  others in a collection it shares, for the PDFs that collection's references have;
- references sent from one account to another: corecat's app mail (/api/bibcat/mail/send, { works }: corecat 1.3.0), added to the
  library only as the one they're sent to chooses (in the mailbox);
- `add` on the bus ({works: CSL-JSON[]}: references put in the library, pdfcat's), answered by a bibcat page of the account's
  (through the hub): the server only passes it on;
- a bibcat-server 0.1's PDFs moved in (from_1x; corecat's migrate moves its accounts and the synced library).

It carries bibcat's pages too (web/, put in the wheel by hatch_build.py), for a server's own site (corecat's site.py)."""
import hashlib
import json
import time
import re
import secrets
from importlib.metadata import PackageNotFoundError, version as _dist_version
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse

from corecat import App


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

app = App(name='bibcat', version=_version(), caps=['add'], sync=True, corecat='>=1.5.1,<2', web=_web(), repo='nda111/bibcat')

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


def files_of(core, uid) -> Path:
    """An account's PDFs: a folder of its own, beside the database"""
    return Path(core.db.path).parent / 'bibcat' / 'files' / str(uid)


@app.route.get('/files')
def list_files(user, core):
    """The files kept for the account: their names (hashes) and sizes"""
    folder = files_of(core, user['id'])
    return {'files': [{'hash': f.name, 'bytes': f.stat().st_size} for f in sorted(folder.iterdir()) if FILE_NAME.match(f.name)] if folder.is_dir() else []}


@app.route.put('/files/{name}', max_body=MAX_FILE)
async def put_file(name: str, user, request, core):
    """A file, kept if what's sent is what it's named for (its SHA-256); one there already is left as it is"""
    if not FILE_NAME.match(name):
        raise HTTPException(400, 'a file is named by its SHA-256, in hex')
    folder = files_of(core, user['id'])
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if target.is_file():
        return {'hash': name, 'bytes': target.stat().st_size}
    digest, size = hashlib.sha256(), 0
    part = folder / f'{name}.{secrets.token_hex(4)}.part'
    try:
        with open(part, 'wb') as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_FILE:
                    raise HTTPException(413, 'the file is too big')
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != name:
            raise HTTPException(400, 'what was sent is not the file it is named for')
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return {'hash': name, 'bytes': size}


def shared_file(core, uid, name) -> Path | None:
    """A PDF another member attached to a reference in a collection shared with this account: one the share's data names (its copy, or a
    change since), from any of its members' files. (Not one the account merely knows the hash of: it has to be in a share it's in)"""
    rows = core.db.q("""select distinct m2.user_id from share_members m1 join shares s on s.id = m1.share_id and s.app = 'bibcat'
                        join share_members m2 on m2.share_id = s.id
                        where m1.user_id = ? and (exists (select 1 from share_snapshots x where x.share_id = s.id and instr(x.body, ?) > 0)
                                                  or exists (select 1 from share_ops o where o.share_id = s.id and instr(o.body, ?) > 0))""",
                     uid, name, name)
    for r in rows:
        f = files_of(core, r['user_id']) / name
        if f.is_file():
            return f
    return None


@app.route.get('/files/{name}')
def get_file(name: str, user, core):
    """One of the account's PDFs; or one a shared collection it's in has, attached by another member"""
    if not FILE_NAME.match(name):
        raise HTTPException(404)
    f = files_of(core, user['id']) / name
    if not f.is_file():
        f = shared_file(core, user['id'], name)
    if not f:
        raise HTTPException(404)
    return FileResponse(f, media_type='application/pdf', headers={'Cache-Control': 'private, max-age=31536000, immutable'})


@app.route.delete('/files/{name}')
def delete_file(name: str, user, core):
    if not FILE_NAME.match(name):
        raise HTTPException(400)
    (files_of(core, user['id']) / name).unlink(missing_ok=True)
    return {'ok': True}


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
