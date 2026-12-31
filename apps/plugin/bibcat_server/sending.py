"""bibcat's lasting tools (corecat 1.11's share_start / share_invite / mail_send): what reaches other accounts, so askcat asks every time,
the card naming who.

- `share_collection`: a collection of the account's own shared, as its page shares one (shares.ts' shareCollection): the collection and
  those inside it, and the references filed there, become the share's data; one filed elsewhere too is copied (each bundle has its own);
  the account's own data keeps a stub where the shared collection goes. Then the people named are asked to join, as viewers, editors or
  managers. A collection the account shares already: the people asked only.
- `send`: references as bibcat mail to another account, as the page's Send does (the CSL of each), marked "Sent with askcat"."""
import time
import uuid

from fastapi import HTTPException

from corecat import ToolError

from .plugin import app
from .tools import TOUCHES, is_ko, _collection_named, _item, library_all, unmarked, write

ROLES = ['viewer', 'editor', 'manager']
ROLE_WORDS = {'en': {'viewer': 'viewers', 'editor': 'editors', 'manager': 'managers'}, 'ko': {'viewer': '보기만', 'editor': '편집', 'manager': '관리'}}
PEOPLE_MOST = 10
SEND_MOST = 50


def _error(e: HTTPException) -> ToolError:
    code = {404: 'not-found', 409: 'bad-args', 400: 'bad-args', 413: 'too-big', 429: 'busy', 403: 'not-allowed'}.get(e.status_code, 'failed')
    return ToolError(code, str(e.detail))


def _person(core, me, username) -> dict:
    name = str(username or '').strip().lstrip('@')
    u = core.db.one('select id, username, name from users where username = ? and disabled = 0', name)
    if not u:
        raise ToolError('not-found', f'No account on this server is named {name!r}: give their username.')
    if u['id'] == me['id']:
        raise ToolError('bad-args', 'That is your own account.')
    return dict(u)


def _title_of(i) -> str:
    return str((i.get('csl') or {}).get('title') or i.get('id'))


def _who(p) -> str:
    return f'{p["name"]} (@{p["username"]})' if p['name'] else f'@{p["username"]}'


# ---------- share_collection ----------
def share_plan(user, args) -> dict:
    core = app.core
    lib = library_all(core, user['id'])
    c = _collection_named(lib, args.get('collection'))
    role = args.get('role') or 'viewer'
    if role not in ROLES:
        raise ToolError('bad-args', f'role is one of: {", ".join(ROLES)}.')
    names = list(dict.fromkeys(str(x).strip().lstrip('@') for x in args.get('people') or [] if str(x).strip()))
    if len(names) > PEOPLE_MOST:
        raise ToolError('too-big', f'At most {PEOPLE_MOST} people at once.')
    people = [_person(core, user, x) for x in names]
    out = {'collection': c, 'role': role, 'people': people, 'share': None, 'tree': [], 'moved': [], 'copies': [], 'kept': []}
    if c.get('share'):
        sh = lib['shares'][c['share']]
        if c['id'] != sh['root']:
            raise ToolError('not-allowed', f'"{c.get("name")}" is inside the shared collection "{sh["name"]}": share or invite to that one.')
        if not sh['owner']:
            raise ToolError('not-allowed', f'"{c.get("name")}" was shared with you: only its owner can ask others in.')
        if not people:
            raise ToolError('bad-args', f'"{c.get("name")}" is shared already: name people to ask in.')
        out['share'] = c['share']
        return out
    tree, more = {c['id']}, True
    while more:
        more = False
        for x in lib['collections'].values():
            if x.get('parent') in tree and x['id'] not in tree and not x.get('share'):
                tree.add(x['id'])
                more = True
    out['tree'] = [lib['collections'][x] for x in tree]
    for i in lib['items'].values():
        if i.get('share'):
            continue
        inside = [x for x in i.get('collections') or [] if x in tree]
        rest = [x for x in i.get('collections') or [] if x not in tree]
        if not inside:
            continue
        if not rest:
            out['moved'].append(i)
        else:
            out['copies'].append({**i, 'id': str(uuid.uuid4()), 'collections': inside})
            out['kept'].append({**i, 'collections': rest})
    return out


def _share_card(user, args, lang) -> str:
    p = share_plan(user, args)
    ko, c = is_ko(lang), p['collection']
    name, n, refs, copied = c.get('name') or '', len(p['tree']) - 1, len(p['moved']) + len(p['copies']), len(p['copies'])
    lines = []
    if not p['share']:
        if ko:
            lines.append(f'bibcat 서재의 "{name}" 컬렉션 공유하기: ' + (f'안의 컬렉션 {n}개와 ' if n else '') + f'참고문헌 {refs}개' + (f' (그중 {copied}개는 다른 컬렉션에도 있어 복사됨)' if copied else ''))
        else:
            lines.append(f'Share the collection "{name}" from your bibcat library: ' + (f'it and {n} collection{"s" if n > 1 else ""} inside, ' if n else '')
                         + f'{refs} reference{"s" if refs != 1 else ""}' + (f' ({copied} also filed elsewhere: copied)' if copied else ''))
    if p['people']:
        who = ', '.join(_who(x) for x in p['people'])
        lines.append(f'{who}에게 참여 요청 ({ROLE_WORDS["ko"][p["role"]]}): 각자의 bibcat 우편함으로 가요' if ko
                     else f'Ask {who} to join as {ROLE_WORDS["en"][p["role"]]}: an invite in each one\'s bibcat mailbox')
    elif ko:
        lines.append('아직 아무도 초대하지 않음 (나중에 bibcat에서 초대할 수 있어요)')
    else:
        lines.append('No one asked yet (you can invite people in bibcat later)')
    return '\n'.join(lines)


@app.tool('share_collection', "Share a collection of the bibcat library with other accounts on this server (by username), as viewers, editors or managers; a collection shared already: ask more people in. Gives the share and who was asked.",
          params={'collection': {'type': 'string', 'description': "The collection's name, path (\"A/B\") or id"},
                  'people': {'type': 'array', 'items': {'type': 'string'}, 'description': f'Usernames to ask in (at most {PEOPLE_MOST})'},
                  'role': {'type': 'string', 'enum': ROLES, 'description': 'What they may do: viewer (if not said), editor or manager'}},
          optional=('people', 'role'), kind='lasting', touches=TOUCHES, card=_share_card, label={'en': 'Share a collection', 'ko': '컬렉션 공유'})
def share_collection(call):
    p = share_plan(call.user, call.args)
    core, uid, c = call.core, call.user['id'], p['collection']
    sid = p['share']
    if not sid:
        body = {'items': [unmarked(i) for i in [*p['moved'], *p['copies']]],
                'collections': [({k: v for k, v in unmarked(x).items() if k != 'rank'} | {'parent': None}) if x['id'] == c['id'] else unmarked(x) for x in p['tree']]}
        try:
            sid = core.share_start(uid, 'bibcat', c['id'], body, name=str(c.get('name') or ''))['id']
        except HTTPException as e:
            raise _error(e) from None
        # (here, as the page: the account's own data keeps a stub where it goes, and loses what went; what's filed elsewhere too stays)
        stub = {'id': c['id'], 'name': c.get('name') or '', 'parent': c.get('parent'), 'added': c.get('added') or 0,
                **({'rank': c['rank']} if c.get('rank') is not None else {}), 'share': sid, 'stub': True}
        core.sync_put(uid, 'bibcat', {'kind': 'collection', 'id': c['id'], 'value': stub}, id=f'tool-share-{c["id"]}-{sid}')
        for x in p['tree']:
            if x['id'] != c['id']:
                write(core, uid, 'collection', x, 'shared', gone=True)
        for i in p['moved']:
            write(core, uid, 'item', i, 'shared', gone=True)
        for i in p['kept']:
            write(core, uid, 'item', i, 'kept')
    asked, not_asked = [], []
    for x in p['people']:
        try:
            core.share_invite(uid, 'bibcat', sid, x['username'], p['role'])
            asked.append(x['username'])
        except HTTPException as e:
            not_asked.append({'username': x['username'], 'why': str(e.detail)})
    return {'share': sid, 'collection': c.get('name'), **({'started': True} if not p['share'] else {}), 'asked': asked, 'role': p['role'],
            **({'not_asked': not_asked} if not_asked else {})}


# ---------- send ----------
def send_plan(user, args):
    lib = library_all(app.core, user['id'])
    ids = list(dict.fromkeys(str(x) for x in args.get('ids') or [] if str(x).strip()))
    if not ids:
        raise ToolError('bad-args', 'Give the ids of the references to send.')
    if len(ids) > SEND_MOST:
        raise ToolError('too-big', f'At most {SEND_MOST} at once.')
    items = [_item(lib, x) for x in ids]
    note = str(args.get('note') or '').strip()
    if len(note) > 2000:
        raise ToolError('too-big', 'A note of 2,000 characters at most.')
    return items, _person(app.core, user, args.get('to')), note


def _send_card(user, args, lang) -> str:
    items, to, note = send_plan(user, args)
    ko = is_ko(lang)
    lines = [f'{_who(to)}에게 참고문헌 {len(items)}개를 bibcat 우편으로 보내기 ("askcat으로 보냄" 표시):' if ko
             else f'Send {len(items)} reference{"s" if len(items) > 1 else ""} to {_who(to)} by bibcat mail (marked "Sent with askcat"):']
    lines += [f'- {_title_of(i)}' for i in items[:12]] + ([f'- … {"외" if ko else "and"} {len(items) - 12}{"개" if ko else " more"}'] if len(items) > 12 else [])
    if note:
        lines.append(('메모: ' if ko else 'Note: ') + (note if len(note) <= 300 else note[:300] + '…'))
    return '\n'.join(lines)


@app.tool('send', 'Send references of the bibcat library to another account on this server (by username) as bibcat mail, with a note; the mail says it was sent with askcat. Gives who it went to.',
          params={'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': f"The references' ids, as bibcat_find gives them (the start of one, or a title as it is, does too) (at most {SEND_MOST})"},
                  'to': {'type': 'string', 'description': "The account's username"},
                  'note': {'type': 'string', 'description': 'A short note with them'}},
          optional=('note',), kind='lasting', touches=TOUCHES, card=_send_card, label={'en': 'Send references', 'ko': '참고문헌 보내기'})
def send(call):
    items, to, note = send_plan(call.user, call.args)
    try:
        r = call.core.mail_send(call.user['id'], 'bibcat', to['username'], {'works': [i.get('csl') or {} for i in items]}, note=note)  # (corecat marks it with who ran the tool: askcat)
    except HTTPException as e:
        raise _error(e) from None
    return {'sent': len(items), 'to': to['username'], 'mail': r.get('id')}



# ---------- a share's people: who's in it, roles, leaving, ending (corecat 1.13's share_role, share_remove, share_cancel_invite, share_end) ----------
def _share_of(user, name):
    """The shared collection named, and its share: {sid, role, root collection}"""
    lib = library_all(app.core, user['id'])
    c = _collection_named(lib, name)
    sid = c.get('share')
    s = lib['shares'].get(sid) if sid else None
    if not s or s.get('root') != c['id']:
        raise ToolError('bad-args', f'"{c.get("name")}" is not a shared collection (its top): share it first with bibcat_share_collection.')
    return lib, c, sid, s


def _people_of(sid, uid) -> tuple[list[dict], list[dict]]:
    """(who's in a share: {id, username, name, role}; who's asked and hasn't answered: {mail, id, username, name, role}), as corecat 1.13's
    share_people has it (as the share's page does)"""
    try:
        got = app.core.share_people(uid, 'bibcat', sid)
    except HTTPException as e:
        raise _error(e) from None
    members = [{'id': m['id'], 'username': m['username'], 'name': m.get('name') or '', 'role': m['role']} for m in got['members']]
    invites = [{'mail': x['mail'], 'id': x['user']['id'], 'username': x['user']['username'], 'name': x['user'].get('name') or '', 'role': x['role']} for x in got['invites']]
    return members, invites


@app.tool('share_people', "Who is in a shared collection of the bibcat library and as what (owner, manager, editor, viewer), and who is invited and hasn't answered yet. (공유 참여자)",
          params={'collection': {'type': 'string', 'description': "The shared collection's name, path or id"}}, kind='read', touches=TOUCHES, label={'en': 'See who shares', 'ko': '공유 참여자 보기'})
def share_people(call):
    _, c, sid, s = _share_of(call.user, call.args.get('collection'))
    members, invites = _people_of(sid, call.user['id'])
    return {'collection': c.get('name'), 'your_role': s.get('role'),
            'members': [{'username': m['username'], 'name': m['name'] or '', 'role': m['role']} for m in members],
            'invited': [{'username': m['username'], 'role': m['role']} for m in invites]}


def _member(sid, username, me):
    members, invites = _people_of(sid, me['id'])
    name = str(username or '').strip().lstrip('@')
    m = next((x for x in members if x['username'] == name), None)
    return m, next((x for x in invites if x['username'] == name), None), members


def _role_plan(user, args):
    lib, c, sid, s = _share_of(user, args.get('collection'))
    role = str(args.get('role') or '')
    if role not in [*ROLES, 'owner']:
        raise ToolError('bad-args', f'role is one of: {", ".join([*ROLES, "owner"])}.')
    m, _, _ = _member(sid, args.get('person'), user)
    if not m:
        raise ToolError('not-found', f'{args.get("person")!r} is not in "{c.get("name")}": bibcat_share_people says who is.')
    if m['role'] == role:
        raise ToolError('bad-args', f'{m["username"]} is {role} already.')
    return c, sid, m, role


def _role_card(user, args, lang) -> str:
    c, _, m, role = _role_plan(user, args)
    ko = is_ko(lang)
    words = {'en': {**ROLE_WORDS['en'], 'owner': 'the owner'}, 'ko': {**ROLE_WORDS['ko'], 'owner': '소유자'}}
    if ko:
        return f'공유 컬렉션 "{c.get("name")}"에서 {_who(m)}의 권한을 {words["ko"][m["role"]]} → {words["ko"][role]}(으)로 바꾸기' + (' (소유권을 넘기면 나는 관리자가 돼요)' if role == 'owner' else '')
    return f'Make {_who(m)} {words["en"][role].rstrip("s") if role != "owner" else "the owner"} of the shared collection "{c.get("name")}" (now: {m["role"]})' + (' (handing it on: you become a manager)' if role == 'owner' else '')


@app.tool('share_role', "Change what someone in a shared collection of the bibcat library may do (viewer, editor, manager), or hand its ownership on (owner); one step to undo. (공유 권한 바꾸기)",
          params={'collection': {'type': 'string', 'description': "The shared collection's name, path or id"},
                  'person': {'type': 'string', 'description': 'Their username'},
                  'role': {'type': 'string', 'enum': [*ROLES, 'owner'], 'description': 'What they may do now'}},
          kind='change', touches=TOUCHES, card=_role_card, step=True, label={'en': "Change someone's role", 'ko': '공유 권한 바꾸기'})
def share_role(call):
    c, sid, m, role = _role_plan(call.user, call.args)
    by = str(call.by or '').strip()
    label = {'en': f'Make {m["username"]} {role}', 'ko': f'{m["username"]}의 권한 바꾸기'}
    with call.core.step(call, label={k: f'{by}: {v}' if by else v for k, v in label.items()}) as step:
        try:
            got = call.core.share_role(call.user['id'], 'bibcat', sid, m['id'], role)
        except HTTPException as e:
            raise _error(e) from None
        step.undo({'kind': 'share-role', 'id': f'{sid}:{m["id"]}', 'share': sid, 'member': m['id'], 'before': got['was'], 'after': role})
    from corecat.tools import Result
    return Result(data={'collection': c.get('name'), 'person': m['username'], 'role': role, 'was': got['was']}, undo=step)


def undo_role(user, ch, direction) -> str | None:
    """A share-role change of a step undone or done again (organize's @app.undo hands it here): None, or why it's left"""
    to = ch.get('before') if direction == 'undo' else ch.get('after')
    try:
        app.core.share_role(user['id'], 'bibcat', ch['share'], int(ch['member']), to)
    except HTTPException as e:
        return 'changed since' if e.status_code in (404, 409) else str(e.detail)
    return None


SHARE_DO = ('remove', 'leave', 'cancel_invite', 'end')


def _people_plan(user, args):
    lib, c, sid, s = _share_of(user, args.get('collection'))
    do = args.get('do')
    if do not in SHARE_DO:
        raise ToolError('bad-args', f'do is one of: {", ".join(SHARE_DO)}.')
    m = inv = None
    if do in ('remove', 'cancel_invite'):
        m, inv, _ = _member(sid, args.get('person'), user)
        if do == 'remove' and not m:
            raise ToolError('not-found', f'{args.get("person")!r} is not in "{c.get("name")}".')
        if do == 'cancel_invite' and not inv:
            raise ToolError('not-found', f'{args.get("person")!r} has no unanswered invite to "{c.get("name")}".')
    if do in ('remove', 'cancel_invite', 'end') and s.get('role') != 'owner':
        raise ToolError('not-allowed', 'Only its owner may do that.')
    if do == 'leave' and s.get('role') == 'owner':
        raise ToolError('bad-args', 'You own it: hand it on first (bibcat_share_role … owner), or end the share (do: end).')
    return lib, c, sid, m or inv, do


def _people_card(user, args, lang) -> str:
    _, c, _, who, do = _people_plan(user, args)
    ko, name = is_ko(lang), c.get('name')
    who_ = _who(who) if who else ''
    return {
        'remove': (f'공유 컬렉션 "{name}"에서 {who_} 내보내기 (되돌릴 수 없음)', f'Remove {who_} from the shared collection "{name}" (can\'t be undone)'),
        'leave': (f'공유 컬렉션 "{name}"에서 나가기: 내 서재에서 사라져요 (다시 초대받아야 돌아올 수 있음)', f'Leave the shared collection "{name}": it goes from your library (only a new invite brings it back)'),
        'cancel_invite': (f'{who_}에게 보낸 "{name}" 초대 취소하기', f'Take back the invite to "{name}" sent to {who_}'),
        'end': (f'"{name}" 공유를 모두와 끝내기: 다른 사람들에게서는 사라지고, 내게는 그대로 남아요 (되돌릴 수 없음)',
                f'Stop sharing "{name}" with everyone: it goes from the others\' libraries and stays yours as it is (can\'t be undone)'),
    }[do][0 if ko else 1]


@app.tool('share_people_change', "Remove someone from a shared collection of the bibcat library, leave one yourself, take back an unanswered invite, "
          "or stop sharing it with everyone (its owner; it stays the owner's): as Share… does. These can't be undone. (공유에서 내보내기, 나가기, 초대 취소, 공유 끝내기)",
          params={'collection': {'type': 'string', 'description': "The shared collection's name, path or id"},
                  'do': {'type': 'string', 'enum': list(SHARE_DO), 'description': 'remove (someone, the owner only), leave (yourself), cancel_invite (the owner), end (the owner: everyone else let go)'},
                  'person': {'type': 'string', 'description': 'Their username (for remove and cancel_invite)'}},
          optional=('person',), kind='lasting', touches=TOUCHES, card=_people_card, label={'en': 'Change who shares', 'ko': '공유 참여자 바꾸기'})
def share_people_change(call):
    lib, c, sid, who, do = _people_plan(call.user, call.args)
    core, uid = call.core, call.user['id']
    try:
        if do == 'remove':
            core.share_remove(uid, 'bibcat', sid, who['id'])
        elif do == 'cancel_invite':
            core.share_cancel_invite(uid, 'bibcat', sid, who['mail'])
        elif do == 'leave':
            core.share_remove(uid, 'bibcat', sid, uid)
            # (as the page's leave: the account's stub for it goes from its own library too)
            core.sync_put(uid, 'bibcat', {'kind': 'collection', 'id': c['id'], 'value': None}, id=f'tool-leave-{sid}')
        else:  # (everyone else let go; it stays the owner's, as it is)
            core.share_end(uid, 'bibcat', sid)
    except HTTPException as e:
        raise _error(e) from None
    return {'collection': c.get('name'), 'done': do, **({'person': who['username']} if who else {})}


# ---------- the mailbox: references sent, invites to shared collections ----------
@app.tool('mailbox', "Read the bibcat mailbox: references others sent (their details, to add with bibcat_add's text as CSL-JSON), and invites to "
          "shared collections (answer with bibcat_answer_invite). Newest first. (우편함)",
          params={'limit': {'type': 'integer', 'description': 'How many at most (20 if not said, 100 at most)'}}, optional=('limit',), kind='read', touches=TOUCHES, label={'en': 'Read the mailbox', 'ko': '우편함 보기'})
def mailbox(call):
    out = []
    for m in call.core.mail_read(call.user['id'], 'bibcat')[:min(100, max(1, int(call.args.get('limit') or 20)))]:
        x = {'id': m['id'], 'kind': {'app': 'references', 'invite': 'invite'}.get(m['kind'], m['kind']), 'from': (m.get('from') or {}).get('username') or '', 'at': int(m.get('at') or 0)}
        name = ((m.get('root') or {}).get('name')) or ''
        if m['kind'] == 'invite':
            x |= {'collection': name, 'role': m.get('role'), 'answer': m.get('answer') or 'not yet'}
        elif m['kind'] == 'app':
            body = m.get('body') if isinstance(m.get('body'), dict) else {}
            refs = body.get('items') or body.get('references') or body.get('works') or []
            x |= {'note': m.get('note') or '', 'references': [{k: v for k, v in (i.get('csl') or i).items() if k != 'id'} for i in refs if isinstance(i, dict)][:50]}
        elif m['kind'] == 'reply':
            x |= {'collection': name, 'answer': m.get('answer')}
        out.append(x)
    return {'mail': out}


def _invite_plan(user, args):
    r = app.core.db.one("select * from mail where id = ? and to_id = ? and app = 'bibcat' and kind = 'invite' and deleted is null", int(args.get('id') or 0), user['id'])
    if not r:
        raise ToolError('not-found', 'No invite in your bibcat mailbox has that id: bibcat_mailbox gives them.')
    if r['answer']:
        raise ToolError('bad-args', f'It was {r["answer"]} already.')
    return r, bool(args.get('accept'))


def _invite_card(user, args, lang) -> str:
    r, accept = _invite_plan(user, args)
    ko = is_ko(lang)
    if ko:
        return f'{r["from_name"]}의 "{r["ws_name"]}" 공유 초대 ' + ('수락하기: 내 서재에 들어와요' if accept else '거절하기')
    return f'{"Accept" if accept else "Decline"} {r["from_name"]}\'s invite to the shared collection "{r["ws_name"]}"' + (': it comes into your library' if accept else '')


@app.tool('answer_invite', "Accept or decline an invite to a shared collection in the bibcat mailbox; accepted, it comes into the library. (초대 수락, 거절)",
          params={'id': {'type': 'integer', 'description': "The invite's id (bibcat_mailbox gives it)"}, 'accept': {'type': 'boolean', 'description': 'true: accept; false: decline'}},
          kind='lasting', touches=TOUCHES, card=_invite_card, label={'en': 'Answer an invite', 'ko': '초대에 답하기'})
def answer_invite(call):
    r, accept = _invite_plan(call.user, call.args)
    try:
        call.core.mail_answer(call.user['id'], 'bibcat', r['id'], accept=accept)
    except HTTPException as e:
        raise _error(e) from None
    return {'collection': r['ws_name'], 'accepted': accept}
