"""bibcat's wider tools for askcat (task 60): reading (collections, list, fulltext, notes, export, related, duplicates) and changing
(update, file, tag, untag, note, make_collection, trash, restore): each card says what the call then does; another account's never
reached. OpenAlex isn't asked: its answers are the test's. Invented papers.
Run: uv run python tests/test_ask_tools_more.py"""
import hashlib, json, os, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
from fastapi.testclient import TestClient
from corecat import ToolError, config as C
from corecat.server import create_app
import bibcat_server.tools as tools

PASSWORD = 'correct horse'
served = create_app(C.load(tempfile.mkdtemp())); core = served.state.core
boss = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50000)); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
boss.post('/api/core/admin/users', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
cat = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50001)); cat.post('/api/core/login', json={'username': 'cat', 'password': PASSWORD}).raise_for_status()
user = lambda name: core.db.one('select * from users where username = ?', name)
me = user('boss')
def push(who, *changes): who.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{time.time_ns()}{k}', 'body': c} for k, c in enumerate(changes)]}).raise_for_status()
item = lambda id, title, **k: {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'type': 'article-journal', 'title': title, **k.pop('csl', {})}, 'tags': [], 'collections': [], 'files': [], 'note': '', 'added': 1, 'modified': 1, **k}}
coll = lambda id, name, parent=None: {'kind': 'collection', 'id': id, 'value': {'id': id, 'name': name, 'parent': parent, 'added': 1}}
def call(name, args, who=None, lang='en'):
    with core.tools.call(who or me, 'bibcat', name, args, by='test', lang=lang) as r:
        return r.data if r.data is not None else r.text, [(f.pages, r.open(f).read()) for f in r.files]
def fails(name, args, code, who=None):
    try: call(name, args, who)
    except ToolError as e: assert e.code == code, (e.code, e.message); return e.message
    raise AssertionError(f'{name} {args}: no {code}')
card = lambda name, args, lang='en': core.tools.card(me, 'bibcat', name, args, lang)
lib = lambda: tools.library_of(core, me['id'])

specs = {s.name: s.kind for s in core.tools.list(me, apps=['bibcat'])}
assert specs == {'find': 'read', 'get': 'read', 'add': 'change', 'collections': 'read', 'list': 'read', 'fulltext': 'read', 'notes': 'read', 'export': 'read',
                 'related': 'read', 'duplicates': 'read', 'update': 'change', 'file': 'change', 'tag': 'change', 'untag': 'change', 'note': 'change',
                 'make_collection': 'change', 'trash': 'change', 'restore': 'change', 'rename_collection': 'change', 'move_collection': 'change', 'merge_collection': 'change', 'remove_collection': 'change', 'outline': 'read', 'organize': 'change', 'undo': 'change', 'share_collection': 'lasting', 'send': 'lasting', 'edit': 'change', 'fill': 'change', 'merge': 'change', 'retag': 'change', 'erase': 'lasting', 'detach': 'change', 'verify': 'read', 'correct': 'change', 'search_online': 'read', 'share_people': 'read', 'share_role': 'change', 'share_people_change': 'lasting', 'mailbox': 'read', 'answer_invite': 'lasting', 'attach': 'change', 'find_pdf': 'change', 'cite': 'read'}, specs

pdf = b'%PDF-1.7 whiskers'; h = hashlib.sha256(pdf).hexdigest(); boss.put(f'/api/bibcat/files/{h}', content=pdf).raise_for_status()
marrow = {'author': [{'given': 'Ilse', 'family': 'Marrow'}, {'given': 'Tom', 'family': 'Fennel'}], 'issued': {'date-parts': [[2023]]}, 'container-title': 'Journal of Feline Vision & Naps', 'DOI': '10.1234/whisk', 'page': '1-9'}
push(boss, coll('k1', 'Thesis'), coll('k2', 'Cats', 'k1'), coll('k3', 'Other'),
     item('r1', 'Self-slimmed Whisker Transformers', csl=marrow, collections=['k2'], tags=['vision'], note='First read.\nGood figures.', files=[{'hash': h, 'name': 'w.pdf', 'size': len(pdf)}], checked={'of': 'x'}),
     item('r2', 'Purring at Scale', csl={'author': [{'given': 'Dev', 'family': 'Kol'}], 'issued': {'date-parts': [[2021]]}}, collections=['k3'], rank=0),
     item('r3', 'Whiskers Forgotten', trashed=5),
     item('d1', 'Self slimmed whisker transformers', csl={**marrow, 'DOI': '10.1234/WHISK'}),
     item('s1', 'Napping Under Uncertainty', csl={'author': [{'family': 'Doze'}], 'issued': {'date-parts': [[2020]]}}),
     item('s2', 'Napping Under Uncertainties', csl={'author': [{'family': 'Doze'}], 'issued': {'date-parts': [[2020]]}}),
     *(item(f'n{k:02}', f'Kneading study {k}', rank=100 + k, collections=['k3']) for k in range(60)))
push(cat, item('c1', 'Whiskers of another account'), coll('ck', 'Theirs'))

# collections: the tree, with counts
tree = call('collections', {})[0]
assert [c['name'] for c in tree['collections']] == ['Other', 'Thesis'] and tree['collections'][1]['inside'][0] == {'id': 'k2', 'name': 'Cats', 'path': 'Thesis/Cats', 'references': 1, 'with_inside': 1}, tree
assert tree['collections'][1]['references'] == 0 and tree['collections'][1]['with_inside'] == 1 and tree['collections'][0]['references'] == 61 and tree['total'] == 3, tree

# list: a collection's (those inside too), by pages in the library's order; a tag; the trash
assert [r['id'] for r in call('list', {'collection': 'Thesis'})[0]['references']] == ['r1']
page = call('list', {'collection': 'other', 'limit': 20, 'offset': 40})[0]
assert page['total'] == 61 and [r['id'] for r in page['references']][:2] == ['n39', 'n40'] and page['more'] == '1 more: ask again with offset 60', page
assert list(page)[0] == 'shown' and page['shown'] == '41–60 of 61: NOT the whole list; 1 more come with offset 60', page
assert 'shown' not in call('list', {'collection': 'Thesis'})[0]
assert call('list', {'collection': 'k3', 'limit': 1})[0]['references'][0]['id'] == 'r2'
assert [r['id'] for r in call('list', {'tag': 'Vision'})[0]['references']] == ['r1'] and [r['id'] for r in call('list', {'trash': True})[0]['references']] == ['r3']
assert 'Thesis' in fails('list', {'collection': 'Theirs'}, 'not-found')

# fulltext: the PDF through the result, the pages asked; none, or a wrong one, said
text, files = call('fulltext', {'id': 'r1', 'pages': '2-3'}); assert files == [([2, 3], pdf)] and 'pages 2, 3' in text, (text, files)
assert call('fulltext', {'id': 'r1'})[1][0][0] == [1, 2, 3]
fails('fulltext', {'id': 'r2'}, 'not-found'); fails('fulltext', {'id': 'r1', 'pages': '1-11'}, 'too-big'); fails('fulltext', {'id': 'r1', 'pages': 'two'}, 'bad-args'); fails('fulltext', {'id': 'r1', 'pdf': 2}, 'bad-args')

# notes
assert call('notes', {'ids': ['r1', 'r2']})[0]['notes'] == [{'id': 'r1', 'title': 'Self-slimmed Whisker Transformers', 'note': 'First read.\nGood figures.'}, {'id': 'r2', 'title': 'Purring at Scale', 'note': ''}]
fails('notes', {'ids': ['c1']}, 'not-found')

# export: BibTeX (keys as the page's, made unique) and CSL-JSON; by ids or a collection
bib = call('export', {'format': 'bibtex', 'ids': ['r1', 'd1']})[0]
assert bib.startswith('@article{Marrow2023Self,\n  author = {Marrow, Ilse and Fennel, Tom},\n  title = {Self-slimmed Whisker Transformers},\n  journal = {Journal of Feline Vision \\& Naps},\n  year = {2023},\n  pages = {1--9},\n  doi = {10.1234/whisk}\n}'), bib
assert '@article{Marrow2023Selfa,' in bib and '@misc{refa,' in tools.bibtex([{'csl': {}}, {'csl': {}}]), bib
# an arXiv preprint as @misc with its eprint (none of journal, publisher arXiv, number arXiv:); a word with an inner capital in braces
pre = tools.bibtex([{'csl': {'type': 'article', 'title': 'WhiskLoRA: Low-Rank Purrs for CATS-2', 'number': 'arXiv:2106.01234', 'publisher': 'arXiv', 'DOI': '10.48550/arXiv.2106.01234', 'issued': {'date-parts': [[2021]]}}}])
assert pre.startswith('@misc{') and 'eprint = {2106.01234}' in pre and 'archivePrefix = {arXiv}' in pre and 'publisher' not in pre and 'number' not in pre, pre
assert 'title = {{WhiskLoRA}: Low-Rank Purrs for {CATS-2}}' in pre, pre
assert '@article{' in tools.bibtex([{'csl': {'type': 'article-journal', 'title': 'x', 'container-title': 'Purr Letters', 'number': 'arXiv:2106.01234'}}])
assert [x['title'] for x in json.loads(call('export', {'format': 'csl-json', 'collection': 'Thesis'})[0])] == ['Self-slimmed Whisker Transformers']
fails('export', {'format': 'bibtex'}, 'bad-args'); fails('export', {'format': 'bibtex', 'collection': 'Other', 'ids': ['r1']}, 'bad-args')

# related: OpenAlex by the DOI alone; those in the library said; by pages
asked = []
WORK = {'id': 'https://openalex.org/W1', 'display_name': 'Self-slimmed Whisker Transformers', 'doi': 'https://doi.org/10.1234/whisk', 'publication_year': 2023}
LIST = {'meta': {'count': 45}, 'results': [{'id': 'https://openalex.org/W2', 'display_name': 'Purring at Scale', 'doi': 'https://doi.org/10.1/PURR', 'publication_year': 2021, 'cited_by_count': 7,
                                            'authorships': [{'author': {'display_name': 'Dev Kol'}}], 'primary_location': {'source': {'display_name': 'Cat Letters'}}}]}
push(boss, item('r2', 'Purring at Scale', csl={'DOI': '10.1/purr'}, collections=['k3'], rank=0))
tools._get = lambda url: (asked.append(url), WORK if '/works/doi:' in url else LIST)[1]
got = call('related', {'id': 'r1', 'which': 'cited_by'})[0]
assert asked[0].startswith('https://api.openalex.org/works/doi:10.1234/whisk?') and 'filter=cites:W1&sort=cited_by_count:desc' in asked[1] and 'Marrow' not in ''.join(asked), asked
assert got['works'] == [{'openalex': 'W2', 'title': 'Purring at Scale', 'authors': ['Dev Kol'], 'year': 2021, 'venue': 'Cat Letters', 'doi': '10.1/purr', 'cited': 7, 'in_library': 'r2'}] and got['more'] == '25 more: ask for page 2', got
assert got['note'].startswith('Outside works from OpenAlex: 0 of these 1 are not in the bibcat library'), got
call('related', {'id': 'r1', 'which': 'cites', 'order': 'year', 'page': 3}); assert 'filter=cited_by:W1&sort=publication_date:desc&per-page=20&page=3' in asked[-1], asked
tools._get = lambda url: None; fails('related', {'id': 'r1', 'which': 'cites'}, 'not-found')
def down(url): raise OSError('no network')
tools._get = down; assert 'OpenAlex' in fails('related', {'id': 'r1', 'which': 'cites'}, 'failed')

# duplicates: the same DOI (case aside), titles nearly alike; the trash left out
groups = call('duplicates', {})[0]
assert sorted((g['why'], sorted(r['id'] for r in g['references'])) for g in groups['groups']) == [('same DOI', ['d1', 'r1']), ('titles nearly alike, same first author and year', ['s1', 's2'])], groups
assert all(g['merge_line'].count(':') == 1 for g in groups['groups']) and 'bibcat_merge' in groups['then'], groups

# update: the card before → after, then that; text by exact replacement; its check gone; year and people
args = {'id': 'r1', 'field': 'title', 'old': 'Whisker', 'value': 'Whiskered'}
assert card('update', args).splitlines() == ['Change title of "Self-slimmed Whisker Transformers" in your bibcat library:', '- Self-slimmed Whisker Transformers', '→ Self-slimmed Whiskered Transformers'], card('update', args)
assert card('update', args, 'ko').startswith('bibcat 서재의 "Self-slimmed Whisker Transformers"에서 title 바꾸기:')
assert call('update', args)[0] == {'id': 'r1', 'field': 'title', 'before': 'Self-slimmed Whisker Transformers', 'after': 'Self-slimmed Whiskered Transformers'}
r1 = lib()['items']['r1']; assert r1['csl']['title'] == 'Self-slimmed Whiskered Transformers' and 'checked' not in r1 and r1['modified'] > 1 and r1['tags'] == ['vision'], r1
assert 'not once' in fails('update', {'id': 'r1', 'field': 'title', 'old': 's', 'value': 'z'}, 'bad-args')
fails('update', {'id': 'r1', 'field': 'title', 'old': 'Nope', 'value': 'z'}, 'bad-args'); fails('update', {'id': 'r1', 'field': 'year', 'value': 'last year'}, 'bad-args')
call('update', {'id': 'r1', 'field': 'year', 'value': '2024-06'}); call('update', {'id': 'r1', 'field': 'author', 'value': 'Marrow, Ilse; Tom Fennel; Cat Lab'})
csl = lib()['items']['r1']['csl']; assert csl['issued'] == {'date-parts': [[2024, 6]]} and csl['author'] == [{'family': 'Marrow', 'given': 'Ilse'}, {'family': 'Fennel', 'given': 'Tom'}, {'family': 'Lab', 'given': 'Cat'}], csl
call('update', {'id': 'r1', 'field': 'page', 'value': ''}); assert 'page' not in lib()['items']['r1']['csl']
fails('update', {'id': 'c1', 'field': 'title', 'value': 'Mine now'}, 'not-found')

# file: into and out of a collection; those already there not changed
args = {'ids': ['r1', 'r2'], 'collection': 'Thesis/Cats'}
assert card('file', args).splitlines() == ['Put 1 in the collection "Cats":', '- Purring at Scale'], card('file', args)
call('file', args); assert lib()['items']['r2']['collections'] == ['k3', 'k2']
call('file', {'ids': ['r2'], 'collection': 'Other', 'out': True}); assert lib()['items']['r2']['collections'] == ['k2']
assert card('file', {'ids': ['r2'], 'collection': 'Other', 'out': True}) == 'Nothing to change'

# tag, untag
assert card('tag', {'ids': ['r1', 'r2'], 'tags': ['vision', 'to read']}).splitlines()[0] == 'Tag 2 with #vision, #to read:'
call('tag', {'ids': ['r1', 'r2'], 'tags': ['vision', 'to read']}); assert lib()['items']['r1']['tags'] == ['vision', 'to read'] and lib()['items']['r2']['tags'] == ['vision', 'to read']
call('untag', {'ids': ['r1'], 'tags': ['vision', 'never']}); assert lib()['items']['r1']['tags'] == ['to read']

# note: added after what's there; a piece replaced exactly
assert card('note', {'id': 'r1', 'text': 'Cite in ch. 2.'}).splitlines() == ['Add to the note of "Self-slimmed Whiskered Transformers" in your bibcat library:', '+ Cite in ch. 2.']
assert call('note', {'id': 'r1', 'text': 'Cite in ch. 2.'})[0]['note'] == 'First read.\nGood figures.\n\nCite in ch. 2.'
assert call('note', {'id': 'r1', 'old': 'Good figures.', 'text': 'Great figures.'})[0]['note'] == 'First read.\nGreat figures.\n\nCite in ch. 2.'
assert call('note', {'id': 'r2', 'text': 'Short.'})[0]['note'] == 'Short.'
fails('note', {'id': 'r1', 'old': 'Missing', 'text': 'x'}, 'bad-args'); fails('note', {'id': 'r1', 'text': ' '}, 'bad-args')

# make_collection: at the top or inside one; one of that name there already not again
assert card('make_collection', {'name': 'Kittens', 'inside': 'Thesis'}) == 'Make the collection "Kittens" in your bibcat library (inside "Thesis")'
made = call('make_collection', {'name': 'Kittens', 'inside': 'Thesis'})[0]; c = lib()['collections'][made['id']]
assert c['name'] == 'Kittens' and c['parent'] == 'k1' and call('collections', {})[0]['collections'][1]['inside'][1]['name'] == 'Kittens', c
fails('make_collection', {'name': 'kittens', 'inside': 'Thesis'}, 'bad-args'); fails('make_collection', {'name': 'a/b'}, 'bad-args')
call('make_collection', {'name': 'Kittens'})

# trash, restore
assert card('trash', {'ids': ['r2', 'r3']}).splitlines() == ['Move 1 to the trash (they can be restored in bibcat):', '- Purring at Scale']
call('trash', {'ids': ['r2', 'r3']}); assert lib()['items']['r2']['trashed'] > 5 and lib()['items']['r3']['trashed'] == 5
assert call('find', {'words': 'purring'})[0]['references'] == []
call('restore', {'ids': ['r2', 'r3']}); assert 'trashed' not in lib()['items']['r2'] and 'trashed' not in lib()['items']['r3']
fails('trash', {'ids': ['c1']}, 'not-found'); fails('trash', {'ids': []}, 'bad-args')

# each change askcat makes is one step: bibcat's Undo (and askcat's) puts it back at once, Redo does it again; labelled by who and what
def did(name, args):
    with core.tools.call(me, 'bibcat', name, args, by='askcat') as r:
        return r.data, r.undo
plainly = lambda l: {k: {i: {f: x for f, x in v.items() if f != 'modified'} for i, v in l[k].items()} for k in ('items', 'collections')}
def undone(name, args, label):
    was = plainly(lib()); _, step = did(name, args); assert step and core.steps.get(me, 'bibcat', step.id)['label']['en'] == f'askcat: {label}', (name, step)
    now = plainly(lib()); assert now != was, name
    r = boss.post(f'/api/bibcat/_steps/{step.id}/undo'); assert r.status_code == 200 and r.json()['skipped'] == [], r.text; assert plainly(lib()) == was, name
    r = boss.post(f'/api/bibcat/_steps/{step.id}/redo'); assert r.status_code == 200 and r.json()['skipped'] == [], r.text; assert plainly(lib()) == now, name
undone('tag', {'ids': ['r1', 'r2'], 'tags': ['undo me']}, 'Tag references')
undone('update', {'id': 'r2', 'field': 'title', 'value': 'Purring, Undone'}, 'Change a reference')
undone('file', {'ids': ['r2'], 'collection': 'Other'}, 'File into or out of a collection')
undone('make_collection', {'name': 'Undo Box'}, 'Make a collection')
undone('trash', {'ids': ['r2']}, 'Move to the trash')
undone('rename_collection', {'collection': 'Undo Box', 'name': 'Redo Box'}, 'Rename a collection')
undone('merge_collection', {'collection': 'Redo Box', 'into': 'Other'}, 'Merge collections')
# (the card names each reference, one tick each: only those kept ticked changed)
did('make_collection', {'name': 'Picks'})
for name, args in (('tag', {'ids': ['r1', 'r2'], 'tags': ['picked']}), ('file', {'ids': ['r1', 'r2'], 'collection': 'Picks'})):
    v = core.tools.card_view(me, 'bibcat', name, args, 'ko')['view']; rows = v['blocks'][1]['rows']
    assert v['blocks'][1]['type'] == 'checks' and [r['id'] for r in rows] == ['r1', 'r2'] and rows[0]['text'] == 'Self-slimmed Whiskered Transformers' and rows[0]['aside'] == '2024', v
    with core.tools.call(me, 'bibcat', name, args, by='test', view=v, answer={'refs': ['r2']}) as r: assert [x['id'] for x in r.data['changed']] == ['r2'], r.data
assert 'picked' in lib()['items']['r2']['tags'] and 'picked' not in lib()['items']['r1']['tags']
assert core.steps.get(me, 'bibcat', did('tag', {'ids': ['r1'], 'tags': ['once']})[1].id)['label']['ko'] == 'askcat: 태그 달기'
assert did('tag', {'ids': ['r1'], 'tags': ['once']})[1] is None  # (nothing changed: no step)

# the other account's library as it was; the changes the server's own
assert tools.library_of(core, user('cat')['id'])['items']['c1']['csl']['title'] == 'Whiskers of another account'
assert boss.get('/api/bibcat/sync/state').json()['ops'][-1]['device'] == 'bibcat-server'
print('ok')
