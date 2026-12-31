"""bibcat's tools for arranging collections (task 62): rename, move (inside another, or to the top), merge (one into another), remove an
empty one. Each asks first (kind change), with a card saying exactly what it does, as the page would do it.

Bundles: the account's own data and each shared collection are apart. A collection moves only within its own bundle; a shared
collection's top (its root) only among the account's own collections, by its stub, as the page drags it. Merging or removing a shared
collection's top would end the share: not here (bibcat's page does that, asking everyone's way). A collection shared to view only:
nothing changed (not-allowed)."""
import re
import time
import uuid

from corecat import Result, ToolError

from .plugin import app, library_of
from .tools import MARKS, TOUCHES, is_ko, tag_hint, unmarked, _collection_named, _path, _plain, _within, can_change, library_all, stepped, write


def _lib(user) -> dict:
    return library_all(app.core, user['id'])


def _ms() -> int:
    return int(time.time() * 1000)


def _clean(name) -> str:
    name = re.sub(r'\s+', ' ', str(name or '')).strip()
    if not name or len(name) > 200 or '/' in name:
        raise ToolError('bad-args', 'Give a name (no "/", at most 200 characters).')
    return name


def _root_of(lib, c) -> bool:
    """It's a shared collection's top"""
    s = lib['shares'].get(c.get('share'))
    return bool(s) and s['root'] == c['id']


def _beside(lib, parent, but=None) -> list[dict]:
    return [c for c in lib['collections'].values() if isinstance(c, dict) and c.get('parent') == parent and c['id'] != but]


def _clash(lib, parent, name, but=None):
    there = next((c for c in _beside(lib, parent, but) if _plain(c.get('name')) == _plain(name)), None)
    if there:
        raise ToolError('bad-args', f'There is a collection {there.get("name")!r} there already (id {there["id"]}).')


def _live(lib, ids: set) -> list[dict]:
    return [i for i in lib['items'].values() if isinstance(i, dict) and not i.get('trashed') and ids & set(i.get('collections') or [])]


def _shown(lib, c, ko) -> str:
    return f'"{_path(lib, c)}"' + ((' (공유 컬렉션)' if ko else ' (shared)') if c.get('share') else '')


# ---------- rename ----------
def _rename_plan(user, args):
    lib = _lib(user)
    c = _collection_named(lib, args.get('collection'))
    can_change(lib, c)
    name = _clean(args.get('name'))
    if name == c.get('name'):
        return lib, c, None
    if _plain(name) != _plain(c.get('name')):
        _clash(lib, c.get('parent'), name, but=c['id'])
    return lib, c, name


def _rename_card(user, args, lang) -> str:
    lib, c, name = _rename_plan(user, args)
    ko = is_ko(lang)
    if not name:
        return '바꿀 것 없음' if ko else 'Nothing to change'
    return f'bibcat 서재의 컬렉션 {_shown(lib, c, ko)} 이름을 "{name}"(으)로 바꾸기' if ko else f'Rename the collection {_shown(lib, c, ko)} in your bibcat library to "{name}"'


@app.tool('rename_collection', 'Rename a collection of the bibcat library. (컬렉션 이름 바꾸기)',
          params={'collection': {'type': 'string', 'description': "The collection (name, path or id)"},
                  'name': {'type': 'string', 'description': 'Its new name'}},
          kind='change', touches=TOUCHES, card=_rename_card, step=True, label={'en': 'Rename a collection', 'ko': '컬렉션 이름 바꾸기'})
@stepped({'en': 'Rename a collection', 'ko': '컬렉션 이름 바꾸기'})
def rename_collection(call):
    lib, c, name = _rename_plan(call.user, call.args)
    if name:
        write(call.core, call.user['id'], 'collection', {**c, 'name': name}, 'rename')
    return {'id': c['id'], 'name': name or c.get('name')}


# ---------- move ----------
def _move_plan(user, args):
    lib = _lib(user)
    c = _collection_named(lib, args.get('collection'))
    up = _collection_named(lib, args['inside']) if args.get('inside') else None
    if not _root_of(lib, c):
        can_change(lib, c)  # (a shared one's top moves by the account's own stub: one shared to view only too)
    if up and up['id'] in _within(lib, c):
        raise ToolError('bad-args', "A collection can't go inside itself or one inside it.")
    if _root_of(lib, c):
        if up and up.get('share'):
            raise ToolError('not-allowed', 'A shared collection goes only among your own collections, not inside another shared one.')
    else:
        if (up or {}).get('share') != c.get('share') and (up or not c.get('share')):
            raise ToolError('not-allowed', "A collection moves only within your own library or within its shared collection: share it with bibcat_share_collection, or move it in bibcat.")
        if not up and c.get('share'):
            raise ToolError('not-allowed', "A collection inside a shared one can't go to the top: that would take it out of the share. Move it in bibcat.")
        can_change(lib, up)
    to = up['id'] if up else None
    if args.get('before'):
        b = _collection_named(lib, args['before'])
        if b['id'] == c['id'] or b.get('parent') != to:
            raise ToolError('bad-args', f'before is a collection beside where it goes: one {"inside " + str(up.get("name")) if up else "at the top"}.')
    if c.get('parent') == to and not args.get('before'):
        return lib, c, up, False
    if c.get('parent') != to:
        _clash(lib, to, c.get('name'), but=c['id'])
    return lib, c, up, True


def _order(lib, parent, but=None) -> list[dict]:
    """The collections beside each other, in their order (as the sidebar shows them)"""
    return sorted(_beside(lib, parent, but), key=lambda x: (x.get('rank') if isinstance(x.get('rank'), (int, float)) else float('inf'), _plain(x.get('name'))))


def _rank_at(lib, parent, c, before) -> float:
    """A rank for `c` among those beside it: last, or just before `before`"""
    there = _order(lib, parent, but=c['id'])
    ranks = [x['rank'] for x in there if isinstance(x.get('rank'), (int, float))]
    if not before:
        return max(ranks, default=-1) + 1
    b = _collection_named(lib, before)
    k = next(n for n, x in enumerate(there) if x['id'] == b['id'])
    at = b.get('rank') if isinstance(b.get('rank'), (int, float)) else max(ranks, default=-1) + 1
    prev = there[k - 1].get('rank') if k and isinstance(there[k - 1].get('rank'), (int, float)) else at - 1
    return (prev + at) / 2


def _move_card(user, args, lang) -> str:
    lib, c, up, moving = _move_plan(user, args)
    ko = is_ko(lang)
    if not moving:
        return '바꿀 것 없음' if ko else 'Nothing to change'
    b = _collection_named(lib, args['before']) if args.get('before') else None
    if ko:
        return f'bibcat 서재의 컬렉션 {_shown(lib, c, ko)}을(를) ' + (f'{_shown(lib, up, ko)} 안' if up else '맨 위') + (f'의 {_shown(lib, b, ko)} 앞으로 옮기기' if b else ('으로 옮기기' if up else '로 옮기기'))
    return f'Move the collection {_shown(lib, c, ko)} in your bibcat library ' + (f'inside {_shown(lib, up, ko)}' if up else 'to the top') + (f', before {_shown(lib, b, ko)}' if b else '')


@app.tool('move_collection', 'Move a collection of the bibcat library inside another, or to the top (no inside), or to another place among those beside it (before); it goes last there if before is not said. (컬렉션 옮기기, 순서 바꾸기)',
          params={'collection': {'type': 'string', 'description': "The collection to move (name, path or id)"},
                  'inside': {'type': 'string', 'description': 'The collection to put it in (name, path or id); the top if not said'},
                  'before': {'type': 'string', 'description': 'A collection where it goes (name, path or id), to put it just before that one'}},
          optional=('inside', 'before'), kind='change', touches=TOUCHES, card=_move_card, step=True, label={'en': 'Move a collection', 'ko': '컬렉션 옮기기'})
@stepped({'en': 'Move a collection', 'ko': '컬렉션 옮기기'})
def move_collection(call):
    lib, c, up, moving = _move_plan(call.user, call.args)
    if moving:
        to = up['id'] if up else None
        rank = _rank_at(lib, to, c, call.args.get('before'))
        if _root_of(lib, c):
            # (the share's top: where it shows is the account's own stub's)
            stub = library_of(call.core, call.user['id'])['collections'].get(c['id'])
            if not isinstance(stub, dict) or not stub.get('stub'):
                raise ToolError('failed', "This shared collection's place in your library couldn't be found: move it in bibcat.")
            # (written as it is, its marks kept: they're what makes it the stub)
            call.core.sync_put(call.user['id'], 'bibcat', {'kind': 'collection', 'id': c['id'], 'value': {**stub, 'parent': to, 'rank': rank}},
                               id=f'tool-move-{c["id"]}-{time.time_ns()}')
        else:
            write(call.core, call.user['id'], 'collection', {**c, 'parent': to, 'rank': rank}, 'move')
    return {'id': c['id'], 'path': ((_path(lib, up) + '/') if up else '') + str(c.get('name') or '')}


# ---------- merge ----------
def _merge_plan(user, args):
    lib = _lib(user)
    c = _collection_named(lib, args.get('collection'))
    into = _collection_named(lib, args.get('into'))
    if c['id'] == into['id']:
        raise ToolError('bad-args', 'Give two different collections.')
    if into['id'] in _within(lib, c):
        raise ToolError('bad-args', "A collection can't be merged into one inside it.")
    can_change(lib, c, into)
    if _root_of(lib, c):
        raise ToolError('not-allowed', "A shared collection can't be merged away here (that would end the share): do it in bibcat.")
    if c.get('share') != into.get('share'):
        raise ToolError('not-allowed', 'Only collections in the same place merge: both your own, or both in the same shared collection.')
    items = [i for i in lib['items'].values() if isinstance(i, dict) and c['id'] in (i.get('collections') or [])]
    inside = _beside(lib, c['id'])
    names = {_plain(x.get('name')): x for x in _beside(lib, into['id'])}
    both = [x.get('name') for x in inside if _plain(x.get('name')) in names]
    if both:
        raise ToolError('bad-args', f'"{into.get("name")}" has collections named as some inside "{c.get("name")}" ({", ".join(map(repr, both))}): merge or rename those first.')
    return lib, c, into, items, inside


def _merge_card(user, args, lang) -> str:
    lib, c, into, items, inside = _merge_plan(user, args)
    ko = is_ko(lang)
    live = [i for i in items if not i.get('trashed')]
    if ko:
        lines = [f'bibcat 서재의 컬렉션 {_shown(lib, c, ko)}을(를) {_shown(lib, into, ko)}에 합치기:',
                 f'- 참고문헌 {len(live)}개를 "{into.get("name")}"에 넣기' + (f' ({sum(into["id"] in (i.get("collections") or []) for i in live)}개는 이미 있음)' if live else '')]
        if inside:
            lines.append(f'- 안의 컬렉션 {len(inside)}개를 "{into.get("name")}" 안으로 옮기기: ' + ', '.join(f'"{x.get("name")}"' for x in inside))
        lines.append(f'- 그다음 "{c.get("name")}" 지우기 (참고문헌은 그대로 서재에 있음)')
    else:
        lines = [f'Merge the collection {_shown(lib, c, ko)} into {_shown(lib, into, ko)} in your bibcat library:',
                 f'- Put its {len(live)} references in "{into.get("name")}"' + (f' ({sum(into["id"] in (i.get("collections") or []) for i in live)} there already)' if live else '')]
        if inside:
            lines.append(f'- Move the {len(inside)} collections inside it into "{into.get("name")}": ' + ', '.join(f'"{x.get("name")}"' for x in inside))
        lines.append(f'- Then remove "{c.get("name")}" (its references stay in the library)')
    return '\n'.join(lines)


@app.tool('merge_collection', "Merge a collection of the bibcat library into another: its references are put in the other, the collections inside it move there, and it's removed. No reference is removed from the library. (컬렉션 합치기)",
          params={'collection': {'type': 'string', 'description': "The collection merged away (name, path or id)"},
                  'into': {'type': 'string', 'description': 'The collection it goes into (name, path or id)'}},
          kind='change', touches=TOUCHES, card=_merge_card, step=True, label={'en': 'Merge collections', 'ko': '컬렉션 합치기'})
@stepped({'en': 'Merge collections', 'ko': '컬렉션 합치기'})
def merge_collection(call):
    lib, c, into, items, inside = _merge_plan(call.user, call.args)
    uid, now = call.user['id'], _ms()
    for i in items:
        cs = [x for x in (i.get('collections') or []) if x != c['id']]
        write(call.core, uid, 'item', {**i, 'collections': cs if into['id'] in cs else [*cs, into['id']], 'modified': now}, 'merge')
    ranks = [x['rank'] for x in _beside(lib, into['id']) if isinstance(x.get('rank'), (int, float))]
    for k, x in enumerate(inside):
        write(call.core, uid, 'collection', {**x, 'parent': into['id'], 'rank': max(ranks, default=-1) + 1 + k}, 'merge')
    write(call.core, uid, 'collection', c, 'merge', gone=True)
    return {'merged': c.get('name'), 'into': _path(lib, into), 'references': len([i for i in items if not i.get('trashed')]), 'collections_moved': [x.get('name') for x in inside]}


# ---------- remove an empty one ----------
def _remove_plan(user, args):
    lib = _lib(user)
    c = _collection_named(lib, args.get('collection'))
    can_change(lib, c)
    if _root_of(lib, c):
        raise ToolError('not-allowed', "A shared collection can't be removed here (that would end the share): do it in bibcat.")
    gone = _within(lib, c)
    live = _live(lib, gone)
    if live:
        raise ToolError('bad-args', f'{_path(lib, c)!r} is not empty: {len(live)} references are in it' + (' or in those inside it' if len(gone) > 1 else '') +
                        '. Take them out first (bibcat_file with out), or merge it into another (bibcat_merge_collection).')
    return lib, c, gone


def _remove_card(user, args, lang) -> str:
    lib, c, gone = _remove_plan(user, args)
    ko = is_ko(lang)
    more = len(gone) - 1
    if ko:
        return f'bibcat 서재의 빈 컬렉션 {_shown(lib, c, ko)} 지우기' + (f' (안의 빈 컬렉션 {more}개도)' if more else '')
    return f'Remove the empty collection {_shown(lib, c, ko)} from your bibcat library' + (f' (and the {more} empty ones inside it)' if more else '')


@app.tool('remove_collection', "Remove an empty collection of the bibcat library (and the empty ones inside it). One with references in it is refused: say so, and file them elsewhere or merge it first. (컬렉션 지우기)",
          params={'collection': {'type': 'string', 'description': "The collection (name, path or id)"}},
          kind='change', touches=TOUCHES, card=_remove_card, step=True, label={'en': 'Remove a collection', 'ko': '컬렉션 지우기'})
@stepped({'en': 'Remove a collection', 'ko': '컬렉션 지우기'})
def remove_collection(call):
    lib, c, gone = _remove_plan(call.user, call.args)
    uid, now = call.user['id'], _ms()
    # (those in the trash filed there: taken out, as the page does)
    for i in lib['items'].values():
        if isinstance(i, dict) and gone & set(i.get('collections') or []):
            write(call.core, uid, 'item', {**i, 'collections': [x for x in i['collections'] if x not in gone], 'modified': now}, 'remove')
    for cid in gone:
        write(call.core, uid, 'collection', lib['collections'][cid], 'remove', gone=True)
    return {'removed': [lib['collections'][cid].get('name') for cid in gone]}


# ---------- what a plan needs, in few calls ----------
OUTLINE_MOST = 300


def _cut(s, n) -> str:
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    return s if len(s) <= n else s[:n - 1] + '…'


@app.tool('outline', "Step 1 of 2 when the person asks to organize, tidy, sort or regroup their bibcat library (to show, list, find or cite references, use bibcat_list or bibcat_find instead); step 2 is always bibcat_organize with the plan, right after: the library "
          "at a glance, its collections (path, id, how many references; on the first page) and, by pages, each reference in one line: "
          "title | year | venue | #tags | in: collection paths | id: <id>. The trash left out. To split or sort ONE collection into collections "
          "inside it, give collection: then only its references come, each with a few words of its abstract. (서재 정리, 분류, 컬렉션 안에서 나누기, 하위 컬렉션)",
          params={'collection': {'type': 'string', 'description': "Only this collection (name, path or id) and those inside it: to split it into sub-collections"},
                  'offset': {'type': 'integer', 'description': 'How many references to skip (from 0)'},
                  'limit': {'type': 'integer', 'description': f'How many at most ({OUTLINE_MOST} if not said, {OUTLINE_MOST} at most)'}},
          optional=('collection', 'offset', 'limit'), kind='read', touches=TOUCHES, label={'en': 'Look over the library', 'ko': '서재 훑어보기'})
def outline(call):
    from .tools import _rank, _venue, _year
    lib, a = _lib(call.user), call.args
    items = sorted((i for i in lib['items'].values() if isinstance(i, dict) and i.get('id') and not i.get('trashed')), key=_rank)
    offset, limit = max(0, int(a.get('offset') or 0)), min(OUTLINE_MOST, max(1, int(a.get('limit') or OUTLINE_MOST)))
    root = _collection_named(lib, a['collection']) if a.get('collection') else None
    within = _within(lib, root) if root else None
    if root:
        items = [i for i in items if within & set(i.get('collections') or [])]
    page = items[offset:offset + limit]
    # (one line each, short, for a small model to read whole: the collections by path, as a plan names them)
    paths = {c['id']: _path(lib, c) for c in lib['collections'].values() if isinstance(c, dict) and c.get('id')}

    from .tools import short_ids
    short = short_ids(i['id'] for i in items)

    def row(i):
        csl = i.get('csl') or {}
        ins = [paths[c] for c in (i.get('collections') or []) if c in paths]
        return ' | '.join(x for x in (_cut(csl.get('title'), 100), str(_year(csl) or ''), _cut(_venue(csl), 40),
                                      ' '.join('#' + t for t in i.get('tags') or []), ('in: ' + '; '.join(ins)) if ins else '',
                                      # (one collection: few enough to say what each is about, to sort by topic)
                                      ('about: ' + _cut(csl.get('abstract') or csl.get('keyword'), 140)) if root and (csl.get('abstract') or csl.get('keyword')) else '',
                                      'id: ' + short[i['id']]) if x)
    out = {'then': ('Next, to rearrange anything: call bibcat_organize with the whole plan (lines like "new: Topic", "file: <id>, <id> => Topic", '
                    '"move: A => B", "rename: Old => New"). The person sees it as one card and unticks what they don\'t want: no need to ask first.'),
           'references': [row(i) for i in page], 'total': len(items), 'offset': offset}
    if root:
        at = _path(lib, root)
        out['then'] = (f'Next, to split "{at}": call bibcat_organize with the whole plan, e.g. ["new: {at}/Topic one", "{at}/Topic one: <id>, <id>", '
                       f'"new: {at}/Topic two", "{at}/Topic two: <id>"] (each moves out of "{at}" into the new one; put every reference in one). The person '
                       "sees it as one card and unticks what they don't want: no need to ask first.")
    if offset == 0:
        cs = [c for c in lib['collections'].values() if isinstance(c, dict) and c.get('id') and (not root or c['id'] in within)]
        out['collections'] = sorted(({'id': c['id'], 'path': _path(lib, c), 'references': sum(c['id'] in (i.get('collections') or []) for i in items),
                                      **({'shared': lib['shares'][c['share']]['role']} if c.get('share') in lib['shares'] else {})} for c in cs), key=lambda x: _plain(x['path']))
        if not root:
            out['unfiled'] = sum(not i.get('collections') for i in items)
    if offset + limit < len(items):
        out['more'] = f'{len(items) - offset - limit} more: ask again with offset {offset + limit}'
    elif root:
        out['now'] = out['then'].replace('Next,', 'Now,', 1)
    else:
        out['now'] = ('Now call bibcat_organize with the whole plan, one line a step, e.g. ["Speech: <id>, <id>", '
                       '"Diffusion models: <id>", "rename: Old => New"] (a collection there is none of is made). The person sees it as one card, unticks what they don\'t want, '
                       'and can undo it at once: no need to ask them in words first.')
    return out


# ---------- organize: a whole plan, one card (a tree before → after, each part ticked), done as one ----------
# The plan is lines (tools take flat arguments): "new: A/B", "rename: A => Name", "move: A => B" (or "=> /", the top), "merge: A => B",
# "remove: A", "file: id, id => A", "out: id, id => A", "tag: id, id => word", "untag: id, id => word". A collection is named by its
# path or id as it is before the plan, or by the path a "new:" line gave it. The card plays the whole plan through first: anything that
# can't be done refuses it, saying which line. Done, only what's still ticked is (an answer only narrows), in the plan's order; what
# can't be done then, because a part it needs was unticked, is skipped and said. Shared collections and their references are left out.
PLAN_LINES, PLAN_IDS = 300, 1000
STEP = re.compile(r'^\s*(new|rename|move|merge|remove|file|out|tag|untag)\s*:\s*(.*?)\s*(?:=>\s*(.*?)\s*)?$', re.S | re.I)
# (the short form, for a small model: "Speech: id, id" files those into Speech, made if there's none)
SHORT = re.compile(r'^\s*([^:=>]+?)\s*:\s*([^:=>]+?)\s*$', re.S)


def _own_live(i) -> bool:
    return isinstance(i, dict) and not i.get('trashed') and not i.get('share')


class _Plan:
    """The plan read: its actions, each with the node or row of the card that stands for it"""

    def __init__(self, lib, lines):
        self.lib, self.actions, self.new_paths, self.news = lib, [], {}, {}
        # (lines that can't be done as written: left out and said, the rest done; none left: the plan refused, saying why)
        self.left, self.key_path, self.renamed = [], {}, {}
        self.colls = {k: c for k, c in lib['collections'].items() if isinstance(c, dict) and c.get('id')}
        self.paths = {}
        for c in self.colls.values():
            self.paths.setdefault(_plain(_path(lib, c)), []).append(c)
        if not isinstance(lines, list) or not lines:
            raise ToolError('bad-args', 'Give the plan: one line a step (see the tool\'s description).')
        if len(lines) > PLAN_LINES:
            raise ToolError('too-big', f'At most {PLAN_LINES} lines: make the plan smaller, or do it in parts.')
        self.ids, self.tried, self.unknown, first = 0, 0, [], None
        for k, line in enumerate(lines):
            line = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', str(line))  # (a small model's tool call may carry a stray \x00)
            if not line.strip() or line.lstrip().startswith('#'):
                continue  # (a blank line or a "# comment": nothing to do)
            line = line.strip().strip('[]"\'`,').strip()  # (a line a small model wrote as JSON: '["A: 007423c6"', '"B: …"]')
            at = (k, line.strip()[:200])
            was = (len(self.actions), len(self.left), dict(self.new_paths), dict(self.news), dict(self.key_path), dict(self.renamed), self.ids)
            try:
                self._line(k, str(line), at)
            except ToolError as e:
                if e.code == 'too-big':
                    raise
                # (nothing of a line left out done: a collection it made for itself unmade)
                del self.actions[was[0]:], self.left[was[1]:]
                self.new_paths, self.news, self.key_path, self.renamed, self.ids = was[2:]
                first = first or e
                self.left.append({'line': k + 1, 'step': at[1], 'why': re.sub(r'^Line \d+( \(.*?\))?: ', '', e.message)})
        if self.tried and not self.ids and len(self.unknown) == self.tried:
            # (references named and none of them in the library: made up, as a small model copying an example does; nothing shown)
            raise ToolError('not-found', f'None of these ids are in the bibcat library ({", ".join(map(repr, self.unknown[:5]))})' + ('' if any(_own_live(i) for i in lib['items'].values())
                            else ' (it has no references yet: there is nothing to organize)') +
                            ': call bibcat_outline and use the ids it gives, never made-up or example ones.')
        if not self.actions and self.left:
            raise ToolError(first.code, first.message if len(self.left) == 1 else
                            '; '.join(f'Line {x["line"]}: {x["why"]}' for x in self.left[:5]))
        if self.actions and all(a['do'] == 'new' for a in self.actions):
            # (a small model's plan of names only: the card would make empty collections)
            raise ToolError('bad-args', 'This plan only makes empty collections: add the lines that put references in them, e.g. "A/Topic: <id>, <id>" '
                            'with the ids bibcat_outline gave, then call bibcat_organize again with the whole plan.')

    def _line(self, k, line, at):
        m = STEP.match(line)
        short = None if m else SHORT.match(line)
        if not m and not short:
            raise ToolError('bad-args', f'Line {k + 1} ({line[:80]!r}) is not a step: new:, rename:, move:, merge:, remove:, file:, out:, tag:, untag:, or "Collection: id, id".')
        verb, a, b = (m[1].lower(), m[2], m[3]) if m else ('file', short[2], short[1])
        need_b = verb in ('rename', 'move', 'merge', 'file', 'out', 'tag', 'untag')
        if need_b and b is None:
            raise ToolError('bad-args', f'Line {k + 1}: "{verb}: … => …" (with what it goes to).')
        if verb == 'new':
            self._new(a, at)
        elif verb in ('rename', 'move', 'merge', 'remove'):
            # (a new one can be renamed or moved too; merged or removed, it needn't be made)
            x = self.coll(a, at) if verb in ('rename', 'move') else self._existing(a, at)
            act = {'do': verb, 'x': x, 'node': x if x in self.news else f'c:{x}', 'at': at}
            if verb == 'rename':
                act['name'] = self._name(b, at)
                # (found by its new name in the lines after, as well as by the old)
                up = self.key_path.get(x) if x in self.news else _path(self.lib, self.colls[x])
                up = up.rsplit('/', 1)[0] + '/' if '/' in up else ''
                self.new_paths[_plain(up + act['name'])] = x
                self.renamed[_plain(act['name'])] = x
            elif verb == 'move':
                act['to'] = None if b.strip() in ('', '/') else self.coll(b, at)
            elif verb == 'merge':
                act['into'] = self.coll(b, at)
            self.actions.append(act)
        elif verb in ('file', 'out'):
            try:
                c = self.coll(b, at)
            except ToolError as e:
                if e.code != 'not-found' or verb == 'out':
                    raise
                self._new(b, at)  # (filed into one there's none of: made, as "new:" would)
                c = self.coll(b, at)
            its = self._items(a, at)
            self.ids += len(its)
            for j, i in enumerate(its):
                self.actions.append({'do': verb, 'item': i, 'c': c, 'node': f'f{k}.{j}', 'at': at})
        else:
            tag = re.sub(r'\s+', ' ', b).strip()
            if not tag or len(tag) > 100:
                raise ToolError('bad-args', f'Line {k + 1}: give the tag (at most 100 characters).')
            its = self._items(a, at)
            self.ids += len(its)
            self.actions.append({'do': verb, 'items': its, 'tag': tag, 'row': f't{k}', 'at': at})
        if self.ids > PLAN_IDS:
            raise ToolError('too-big', f'At most {PLAN_IDS} references in one plan: do it in parts.')

    def _name(self, s, at):
        try:
            return _clean(s)
        except ToolError:
            raise ToolError('bad-args', f'Line {at[0] + 1}: a name has no "/" and at most 200 characters.') from None

    def _new(self, path, at):
        parts = [p.strip() for p in str(path).strip().strip('/').split('/')]
        if not parts or not all(parts):
            raise ToolError('bad-args', f'Line {at[0] + 1}: give the new collection\'s path, "A" or "A/B".')
        parent = None
        for j, part in enumerate(parts):
            sofar = '/'.join(parts[:j + 1])
            key = self.new_paths.get(_plain(sofar))
            if key is None and _plain(sofar) in self.paths:
                c = self._one(self.paths[_plain(sofar)], sofar, at)
                parent = c['id']  # (one there already, the last part too: that one, used)
                continue
            if key is None:
                key = f'n{at[0]}.{j}'
                self.new_paths[_plain(sofar)] = key
                self.news[key] = self._name(part, at)
                self.key_path[key] = sofar
                self.actions.append({'do': 'new', 'key': key, 'name': self.news[key], 'parent': parent, 'node': key, 'at': at})
            parent = key  # (made by an earlier line: that one)

    def _one(self, found, said, at):
        own = [c for c in found if not c.get('share')]
        if len(found) > 1:
            raise ToolError('bad-args', f'Line {at[0] + 1}: more than one collection is {said!r}: name it by its id (bibcat_outline gives them).')
        if not own:
            raise ToolError('not-allowed', f'Line {at[0] + 1}: {said!r} is a shared collection: organize leaves those as they are.')
        return own[0]

    def _existing(self, s, at):
        s = str(s).strip()
        if s in self.colls:
            c = self.colls[s]
        elif _plain(s.strip('/')) in self.paths:
            c = self._one(self.paths[_plain(s.strip('/'))], s, at)
        else:
            named = [c for c in self.colls.values() if _plain(c.get('name')) == _plain(s)]
            if not named:
                raise ToolError('not-found', f'Line {at[0] + 1}: no collection is {s!r} (bibcat_outline gives their paths and ids).'
                                + tag_hint(self.lib, s, 'a "tag: id, id => word" or "untag: id, id => word" line changes it'))
            c = self._one(named, s, at)
        if c.get('share'):
            raise ToolError('not-allowed', f'Line {at[0] + 1}: {s!r} is a shared collection: organize leaves those as they are.')
        return c['id']

    def coll(self, s, at):
        said = _plain(str(s).strip().strip('/'))
        key = self.new_paths.get(said) or self.renamed.get(said)
        return key if key else self._existing(s, at)

    def _items(self, s, at):
        out, bad = [], []
        from .tools import whole_id
        for x in dict.fromkeys(whole_id(self.lib, p.strip()) for p in re.split(r'[,\s"\'`\[\]()]+', str(s)) if p.strip()):
            self.tried += 1
            if not isinstance(self.lib['items'].get(x), dict):
                self.unknown.append(x)
            i = self.lib['items'].get(x)
            if not isinstance(i, dict) or i.get('trashed'):
                bad.append(('not-found', f'no reference has the id {x!r} (bibcat_outline gives them; the trash is left out)'))
            elif i.get('share'):
                bad.append(('not-allowed', f'{x!r} is in a shared collection: organize leaves those as they are'))
            else:
                out.append(x)
        if not out:
            code, why = bad[0] if bad else ('bad-args', "give the references' ids, with commas between")
            raise ToolError(code, f'Line {at[0] + 1}: {why}.')
        # (some of the ids not right: the others done, those said)
        for _, why in bad:
            self.left.append({'line': at[0] + 1, 'step': at[1], 'why': why})
        return out


class _State:
    """The library's collections and references as the plan goes on"""

    def __init__(self, plan):
        lib = plan.lib
        self.c = {k: {'name': c.get('name') or '', 'parent': c.get('parent') if c.get('parent') in plan.colls else None, 'share': c.get('share')}
                  for k, c in plan.colls.items()}
        self.gone, self.merged = set(), {}
        self.member = {k: list(i.get('collections') or []) for k, i in lib['items'].items() if isinstance(i, dict) and not i.get('share')}
        self.tags = {k: list(i.get('tags') or []) for k, i in lib['items'].items() if isinstance(i, dict) and not i.get('share')}
        self.live = {k for k, i in lib['items'].items() if isinstance(i, dict) and not i.get('trashed')}
        self.noop = set()
        self.moved = {}  # (a file node into a collection inside one the reference was in: those it left, so it's moved)

    def here(self, k):
        return k in self.c and k not in self.gone

    def kids(self, k):
        return [x for x, c in self.c.items() if c['parent'] == k and x not in self.gone]

    def clash(self, parent, name, but=None):
        return any(_plain(self.c[x]['name']) == _plain(name) for x in self.kids(parent) if x != but)

    def under(self, k, top):
        while k:
            if k == top:
                return True
            k = self.c[k]['parent'] if k in self.c else None
        return False

    def do(self, a) -> str | None:
        """One action, or why it can't be"""
        d = a['do']
        if d == 'new':
            if a['parent'] and not self.here(a['parent']):
                return 'the collection it goes in is not there'
            if self.clash(a['parent'], a['name']):
                return f'there is a collection {a["name"]!r} there already'
            self.c[a['key']] = {'name': a['name'], 'parent': a['parent'], 'share': None}
            return None
        if d in ('rename', 'move', 'merge', 'remove') and not self.here(a['x']):
            return 'that collection is gone by then'
        if d == 'rename':
            if self.clash(self.c[a['x']]['parent'], a['name'], but=a['x']):
                return f'there is a collection {a["name"]!r} beside it already'
            self.c[a['x']]['name'] = a['name']
        elif d == 'move':
            to = a['to']
            if to and not self.here(to):
                return 'the collection it goes in is not there'
            if to and self.under(to, a['x']):
                return "a collection can't go inside itself or one inside it"
            if self.clash(to, self.c[a['x']]['name'], but=a['x']):
                return f'there is a collection {self.c[a["x"]]["name"]!r} there already'
            self.c[a['x']]['parent'] = to
        elif d == 'merge':
            x, into = a['x'], a['into']
            if not self.here(into) or into == x or self.under(into, x):
                return "it can't go into that collection" if self.here(into) else 'the collection it goes into is not there'
            for k in self.kids(x):
                if self.c[k]['share']:
                    return 'a shared collection is inside it'
                if self.clash(into, self.c[k]['name']):
                    return f'{self.c[into]["name"]!r} has a collection {self.c[k]["name"]!r} already'
            for k in self.kids(x):
                self.c[k]['parent'] = into
            for cs in self.member.values():
                if x in cs:
                    cs.remove(x)
                    if into not in cs:
                        cs.append(into)
            self.gone.add(x)
            self.merged[x] = into
        elif d == 'remove':
            x = a['x']
            if self.kids(x):
                return 'there are collections inside it'
            if any(x in cs for k, cs in self.member.items() if k in self.live):
                return 'there are references in it'
            for cs in self.member.values():
                if x in cs:
                    cs.remove(x)
            self.gone.add(x)
        elif d in ('file', 'out'):
            if not self.here(a['c']):
                return 'that collection is not there'
            cs = self.member[a['item']]
            if (a['c'] in cs) == (d == 'file'):
                self.noop.add(a['node'])
            elif d == 'file':
                # (filed into a collection inside one it's in: moved there, as splitting a collection means; the one above still shows it)
                ups = [x for x in cs if x != a['c'] and self.under(a['c'], x)]
                cs[:] = [x for x in cs if x not in ups] + [a['c']]
                if ups:
                    self.moved[a['node']] = ups
            else:
                cs.remove(a['c'])
        else:
            for i in a['items']:
                ts = self.tags[i]
                if d == 'tag' and a['tag'] not in ts:
                    ts.append(a['tag'])
                elif d == 'untag':
                    self.tags[i] = [t for t in ts if t != a['tag']]
        return None


def _play(plan, ticked=None, strict=True):
    s, skipped = _State(plan), []
    for a in plan.actions:
        if ticked is not None and a.get('node', a.get('row')) not in ticked:
            continue
        why = s.do(a)
        if why:
            if strict:
                raise ToolError('bad-args', f'Line {a["at"][0] + 1} ({a["at"][1]!r}): {why}. Mend the plan (bibcat_outline shows the library as it is).')
            skipped.append({'line': a['at'][0] + 1, 'step': a['at'][1], 'why': why})
    return s, skipped


def _organize_plan(user, args):
    plan = _Plan(_lib(user), args.get('plan'))
    return plan, _play(plan)[0]


def _counts(plan, s, ko) -> str:
    n = {}
    for a in plan.actions:
        if a.get('node') in s.noop:
            continue
        do = 'moveref' if a.get('node') in s.moved else a['do']
        n[do] = n.get(do, 0) + (len(a['items']) if 'items' in a else 1)
    words = [('new', '새 컬렉션 {}개', '{} new collection', '{} new collections'), ('rename', '이름 바꾸기 {}개', '{} renamed', '{} renamed'),
             ('move', '옮기기 {}개', '{} moved', '{} moved'), ('merge', '합치기 {}개', '{} merged', '{} merged'), ('remove', '지우기 {}개', '{} removed', '{} removed'),
             ('file', '참고문헌 {}편 넣기', '{} reference filed', '{} references filed'),
             ('moveref', '참고문헌 {}편 옮기기', '{} reference moved', '{} references moved'), ('out', '참고문헌 {}편 빼기', '{} taken out', '{} taken out'),
             ('tag', '태그 {}개 달기', '{} tag added', '{} tags added'), ('untag', '태그 {}개 떼기', '{} tag taken off', '{} tags taken off')]
    return ', '.join((ko_ if ko else one if n[k] == 1 else many).format(n[k]) for k, ko_, one, many in words if n.get(k))


def _tree(plan, s, ko):
    lib, before = plan.lib, plan.colls
    title = lambda i: str(((lib['items'].get(i) or {}).get('csl') or {}).get('title') or i)
    path0 = lambda k: _path(lib, before[k])
    files = {}
    for a in plan.actions:
        if a['do'] in ('file', 'out') and a['node'] not in s.noop:
            files.setdefault(a['c'], []).append(a)
    changed = set()

    def node(k):
        c, was = s.c[k], before.get(k)
        n = {'id': k if k in plan.news else f'c:{k}', 'name': c['name']}
        if k in s.gone:
            n['change'] = 'removed'
            if k in s.merged:
                n['name'] = f'{was.get("name")} → {s.c[s.merged[k]]["name"]}' + (' (합치기)' if ko else ' (merged)')
        elif k in plan.news:
            n['change'] = 'added'
        elif (was.get('parent') if was.get('parent') in before else None) != c['parent']:
            up = was.get('parent') if was.get('parent') in before else None
            n['change'], n['from'] = 'moved', path0(up) if up else ('맨 위' if ko else 'the top')  # (where it was: in what, or at the top)
        elif was.get('name') != c['name']:
            n['change'], n['from'] = 'renamed', was.get('name') or ''
        kids = [node(x) for x in sorted((x for x, y in s.c.items() if y['parent'] == k and not y['share'] and not (x in s.gone and x not in before)),
                                        key=lambda x: (x in s.gone, _plain(s.c[x]['name'])))]
        def moved(a):
            ups = ', '.join(s.c[x]['name'] for x in s.moved.get(a['node'], []))
            return '' if not ups else f' ({ups}에서 옮김)' if ko else f' (moved from {ups})'
        kids += [{'id': a['node'], 'name': title(a['item']) + moved(a), 'change': 'added' if a['do'] == 'file' else 'removed'} for a in files.get(k, [])]
        if kids:
            n['children'] = kids
        if n.get('change') or any(x.get('open') or x.get('change') for x in kids):
            n['open'] = True
            changed.add(n['id'])
        return n
    # (one gone sits where it was: under what it was in, if that's still there)
    for k in s.gone:
        p = s.c[k]['parent']
        if p and p in s.gone:
            s.c[k] = {**s.c[k], 'parent': None}
    tops = sorted((k for k, c in s.c.items() if not c['parent'] and not c['share']), key=lambda x: (x in s.gone, _plain(s.c[x]['name'])))
    nodes = [node(k) for k in tops]

    def count(ns):
        return sum(1 + count(n.get('children') or []) for n in ns)
    if count(nodes) > 1000:
        # (a large library: only the parts with something done in them)
        def prune(ns):
            out = []
            for n in ns:
                if n['id'] in changed:
                    out.append({**n, 'children': prune(n.get('children') or [])} if n.get('children') else n)
            return out
        nodes = prune(nodes)
    return nodes


def _stay(plan, s) -> dict:
    """A collection split (references moved into ones inside it): how many are still in it directly, in none of those, by its path"""
    froms = {x for ups in s.moved.values() for x in ups}
    stay = {_path(plan.lib, plan.colls[x]): sum(1 for k, cs in s.member.items() if x in cs and k in s.live) for x in froms if x in plan.colls}
    return {p: n for p, n in stay.items() if n}


def _organize_card(user, args, lang):
    from corecat import views as V
    plan, s = _organize_plan(user, args)
    ko = is_ko(lang)
    said = _counts(plan, s, ko) or ('바꿀 것 없음' if ko else 'nothing to change')
    said += ''.join((f', "{p}"에 {n}편은 그대로' if ko else f', {n} left in "{p}" as they are') for p, n in _stay(plan, s).items())
    tree = V.tree('plan', _tree(plan, s, ko), checks=True, label='컬렉션: 전 → 후' if ko else 'Collections: before → after')
    if tree.get('more'):
        raise ToolError('too-big', 'The plan is too big to show at once: do it in parts (a few collections at a time).')
    blocks = [tree]
    tags = [a for a in plan.actions if a['do'] in ('tag', 'untag')]
    if tags:
        def which(ids):
            # (the references it's for, named: so one can tell which to untick)
            names = [_line200(str(((plan.lib['items'].get(i) or {}).get('csl') or {}).get('title') or i))[:60] for i in ids[:2]]
            more = len(ids) - len(names)
            return ', '.join(names) + ((f' 외 {more}편' if ko else f' and {more} more') if more else '')
        blocks.append(V.checks('tags', [{'id': a['row'], 'text': ((f'태그 "{a["tag"]}" ' + ('달기' if a['do'] == 'tag' else '떼기')) if ko else
                                         (f'Tag "{a["tag"]}"' if a['do'] == 'tag' else f'Take the tag "{a["tag"]}" off')) + ': ' + which(a['items']),
                                         'aside': f'{len(a["items"])}편' if ko else f'{len(a["items"])}'} for a in tags], label='태그' if ko else 'Tags'))
    head = (f'bibcat 서재 정리하기: {said}' if ko else f'Organize your bibcat library: {said}')
    lines = [head] + [f'- {a[1]}' for a in dict.fromkeys(x['at'] for x in plan.actions)][:30]
    if len(args.get('plan') or []) > 30:
        lines.append(f'… 외 {len(args["plan"]) - 30}줄' if ko else f'… and {len(args["plan"]) - 30} more line' + ('' if len(args['plan']) == 31 else 's'))
    for x in plan.left[:10]:
        lines.append((f'빠진 것: {x["line"]}번째 줄, {x["why"]}' if ko else f'Left out: line {x["line"]}, {x["why"]}'))
    lines.append('체크를 푼 것은 하지 않아요.' if ko else 'What you untick is left as it is.')
    return V.Card('\n'.join(lines), V.view(*blocks, summary=_line200(said)))


def _line200(s) -> str:
    return s if len(s) <= 200 else s[:199] + '…'


@app.tool('organize', "Organize (sort, tidy, regroup) the bibcat library by one plan that you write yourself from bibcat_outline (the person doesn't give it: they answer on the card), shown to them as one card (the collections' tree before → after, each "
          "part with a box) and done as one step: only what they leave ticked. The plan is lines, one step each, in order: "
          '"new: A/B" (a collection, with those above it if they are new too), "rename: A => New name", "move: A => B" (inside B; "=> /": '
          'to the top), "merge: A => B" (A\'s references and collections into B, A removed), "remove: A" (empty by then), '
          '"file: id, id => A" (in short "A: id, id"; A made if there is none), "out: id, id => A" (taken out of A; never out of the library), "tag: id, id => word", "untag: id, id => word". '
          'Name a collection by its path or id as bibcat_outline gives it, or by the path a "new:" line gave it. Shared collections are left out. '
          'To split one collection A into collections inside it: "new: A/Topic", "A/Topic: id, id" (filed into one inside A, each moves out of A into it). '
          'Step 2 of 2: call it right after bibcat_outline (reading the outline changes nothing; this shows the card). Gives what was done, and what was skipped. (서재 정리, 분류, 옮기기, 컬렉션 안에서 나누기)',
          params={'plan': {'type': 'array', 'items': {'type': 'string'}, 'description': f'Your plan, made from the outline: the steps, one a line, in order (at most {PLAN_LINES})'}},
          kind='change', touches=TOUCHES, card=_organize_card, limit=120, step=True, label={'en': 'Organize the library', 'ko': '서재 정리'})
def organize(call):
    plan = _Plan(_lib(call.user), call.args.get('plan'))
    _play(plan)  # (the plan as a whole, as the card showed it: still one that can be done)
    ticked = None
    if call.answer is not None:
        ticked = call.answer.ticked('plan') | call.answer.ticked('tags')
    s, skipped = _play(plan, ticked, strict=False)
    uid, now, lib = call.user['id'], _ms(), plan.lib
    real = {}
    # (done as one step, to undo at once: each change recorded before it's made, so a plan stopped midway is undone as far as it went)
    label = {'en': _line200(f'Organize the library: {_counts(plan, s, False)}'), 'ko': _line200(f'서재 정리: {_counts(plan, s, True)}')}
    with call.core.step(call, label=label) as step:
        out = _organize_do(call, plan, s, uid, now, lib, real, step)
        step.label = _done_label(out['done'])
    if ticked is not None:
        left = sum(1 for a in plan.actions if a.get('node', a.get('row')) not in ticked)
        if left:
            out['left_as_it_was'] = f'{left} steps the person unticked'
    if skipped or plan.left:
        out['skipped'] = plan.left + skipped
    # (a collection split: how many are still in it directly, not sorted, for the answer to say)
    stay = _stay(plan, s)
    if stay:
        out['not_sorted'] = stay
        out['say'] = ('Tell the person how many were left as they were, e.g. ' +
                      ', '.join(f'"{p}"에 {n}편은 그대로 두었어요' if is_ko(call.lang) else f'{n} left in "{p}" as they were' for p, n in out['not_sorted'].items()))
    return Result(data=out, undo=step)


def _done_label(done) -> dict:
    """The step's label: what was done, as counted after it"""
    words = [('collections_made', '새 컬렉션 {}개', '{} new collection', '{} new collections'), ('collections_renamed', '이름 바꾸기 {}개', '{} renamed', '{} renamed'),
             ('collections_moved', '옮기기 {}개', '{} moved', '{} moved'), ('collections_removed', '지우기 {}개', '{} removed', '{} removed'),
             ('references_changed', '참고문헌 {}편', '{} reference', '{} references')]
    en = ', '.join((one if done[k] == 1 else many).format(done[k]) for k, _, one, many in words if done.get(k)) or 'nothing changed'
    ko = ', '.join(k_.format(done[k]) for k, k_, _, _ in words if done.get(k)) or '바뀐 것 없음'
    return {'en': _line200(f'Organize the library: {en}'), 'ko': _line200(f'서재 정리: {ko}')}


def _organize_do(call, plan, s, uid, now, lib, real, step) -> dict:
    def put(kind, value, before, gone=False):
        step.undo({'kind': kind, 'id': value['id'], 'before': unmarked(before) if before else None, 'after': None if gone else unmarked(value)})
        write(call.core, uid, kind, value, 'organize', gone=gone)
    ranks = {}

    def rank(parent):
        if parent not in ranks:
            ranks[parent] = max([c['rank'] for c in plan.colls.values() if c.get('parent') == parent and isinstance(c.get('rank'), (int, float))], default=-1)
        ranks[parent] += 1
        return ranks[parent]
    idof = lambda k: real.get(k, k)
    made = moved = renamed = 0
    # (the new ones, each after the one it's in, wherever the plan put them)
    todo = [a['key'] for a in plan.actions if a['do'] == 'new' and a['key'] in s.c]
    while todo:
        k = next(k for k in todo if s.c[k]['parent'] not in todo)
        todo.remove(k)
        p = idof(s.c[k]['parent']) if s.c[k]['parent'] else None
        real[k] = str(uuid.uuid4())
        put('collection', {'id': real[k], 'name': s.c[k]['name'], 'parent': p, 'added': now, 'rank': rank(p)}, None)
        made += 1
    for k, c in plan.colls.items():
        if c.get('share') or k in s.gone:
            continue
        to = s.c[k]
        p0 = c.get('parent') if c.get('parent') in plan.colls else None
        if to['name'] != c.get('name') or to['parent'] != p0:
            p = idof(to['parent']) if to['parent'] else None
            value = {**c, 'name': to['name'], 'parent': p, **({'rank': rank(p)} if to['parent'] != p0 else {})}
            put('collection', value, c)
            moved += to['parent'] != p0
            renamed += to['name'] != c.get('name')
    filed = 0
    for k, cs in s.member.items():
        i = lib['items'][k]
        after_cs, after_tags = [idof(x) for x in cs], s.tags[k]
        if after_cs != list(i.get('collections') or []) or after_tags != list(i.get('tags') or []):
            put('item', {**i, 'collections': after_cs, 'tags': after_tags, 'modified': now}, i)
            filed += 1
    for k in s.gone:
        put('collection', plan.colls[k], plan.colls[k], gone=True)
    return {'done': {'collections_made': made, 'collections_moved': moved, 'collections_renamed': renamed,
                     'collections_removed': len(s.gone), 'references_changed': filed}}


# ---- a step undone, or done again (corecat's steps): each change's `before` put back (redo: its `after`), unless it was changed since
_SAME_BUT = ('modified',) + MARKS


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return {k: v for k, v in a.items() if k not in _SAME_BUT} == {k: v for k, v in b.items() if k not in _SAME_BUT}


def _merged(now: dict, was: dict, to: dict):
    """`now` with only what the step changed (was → to) taken to `to`, field by field: a field changed since, by someone else, is kept
    as it is now; a list (tags, collections) gets just what the step put in taken out, and what it took out put back. (value, the fields
    changed since that the step changed too: left)"""
    out, clash = dict(now), []
    for k in sorted((set(was) | set(to)) - set(_SAME_BUT)):
        a, b, c = was.get(k), to.get(k), now.get(k)
        if a == b or c == b:
            continue
        if c == a:
            if b is None:
                out.pop(k, None)
            else:
                out[k] = b
        elif all(isinstance(x, list) or x is None for x in (a, b, c)) and all(isinstance(y, (str, int)) for x in (a, b, c) for y in x or []):
            gone, new = [x for x in a or [] if x not in (b or [])], [x for x in b or [] if x not in (a or [])]
            out[k] = [x for x in c or [] if x not in gone] + [x for x in new if x not in (c or [])]
        else:
            clash.append(k)
    return out, clash


@app.undo
def undo(user, changes, direction):
    core, uid, now = app.core, user['id'], _ms()
    lib, done, skipped = library_all(core, user['id']), 0, []
    # (references first: a collection the step made is taken away only once they are out of it)
    for ch in sorted(changes, key=lambda c: c.get('kind') != 'item'):
        kind, id = ch.get('kind'), ch.get('id')
        if kind == 'share-role':  # (a role in a share changed: sending.py's)
            from .sending import undo_role
            why = undo_role(user, ch, direction)
            if why:
                skipped.append({'id': str(id), 'why': why})
            else:
                done += 1
            continue
        if kind not in ('item', 'collection') or not isinstance(id, str):
            skipped.append({'id': str(id), 'why': 'not a change bibcat knows'})
            continue
        was, to = (ch.get('after'), ch.get('before')) if direction == 'undo' else (ch.get('before'), ch.get('after'))
        where = lib['items' if kind == 'item' else 'collections']
        now_is = where.get(id)
        if _same(now_is, to):
            done += 1  # (as it's to be already)
            continue
        if to is None or was is None or now_is is None:
            # (made or taken away by the step: only as the step left it)
            if not _same(now_is, was):
                skipped.append({'id': id, 'why': 'changed since'})
                continue
            if to is None and kind == 'collection' and any(id in (i.get('collections') or []) and not i.get('trashed') for i in lib['items'].values()):
                skipped.append({'id': id, 'why': 'references were put in it since'})
                continue
            value = to
        else:
            value, clash = _merged(now_is, was, to)
            if clash:
                skipped.append({'id': id, 'why': 'changed since: ' + ', '.join(clash)})
                if _same(value, now_is):
                    continue
        if value is None:
            write(core, uid, kind, now_is, 'undo', gone=True)
            where.pop(id, None)
        else:
            value = {**value, **({'share': now_is['share']} if now_is and now_is.get('share') else {}), **({'modified': now} if kind == 'item' else {})}
            write(core, uid, kind, value, 'undo')
            where[id] = value
        done += 1
    return {'done': done, 'skipped': skipped}
