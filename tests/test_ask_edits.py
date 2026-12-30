"""bibcat's tools for changing many references at once (task 64): edit (many fields of many references, one card with a box per change,
one step, undone at once); fill (from a DOI or arXiv number as registered: empty fields ticked, others offered); merge (those
there twice made one, as Tidy up: what the others have that it lacks, the others to the trash); the page's smaller actions: find and list by year, type,
tag and PDF, unfiled; out of every collection; a collection's place; a tag renamed or deleted everywhere; erase; detach; RIS; add from text (BibTeX, RIS, CSL-JSON, as Import);
My files (corecat 1.13): export there, a PDF there attached, a .bib there imported. References named as a small model
names them: the start of an id, or a title; a collection made with references in it (one card); outline's short ids and its pointer to organize. Invented papers;
no registry asked: its answers are the test's.
Run: uv run python tests/test_ask_edits.py"""
import os, tempfile, time
for flag in ('CORECAT_NO_UPDATES', 'CORECAT_NO_DIALOG', 'CORECAT_NO_TAILSCALE', 'CORECAT_NO_MDNS'): os.environ.setdefault(flag, '1')
from fastapi.testclient import TestClient
from corecat import ToolError, config as C
from corecat.server import create_app
import bibcat_server.tools as tools

PASSWORD = 'correct horse'
served = create_app(C.load(tempfile.mkdtemp())); core = served.state.core
boss = TestClient(served, follow_redirects=False, client=('127.0.0.1', 50000)); boss.post('/api/core/setup', json={'username': 'boss', 'password': PASSWORD}).raise_for_status()
me = core.db.one('select * from users where username = ?', 'boss')
def push(*changes): boss.post('/api/bibcat/sync/ops', json={'device': 't', 'ops': [{'id': f'o{time.time_ns()}{k}', 'body': c} for k, c in enumerate(changes)]}).raise_for_status()
item = lambda id, title, **k: {'kind': 'item', 'id': id, 'value': {'id': id, 'csl': {'type': 'article-journal', 'title': title, **k.pop('csl', {})}, 'tags': [], 'collections': [], 'files': [], 'note': '', 'added': 1, 'modified': 1, **k}}
def call(name, args, answer=None, lang='en'):
    view = core.tools.card_view(me, 'bibcat', name, args, lang)['view'] if answer is not None else None
    with core.tools.call(me, 'bibcat', name, args, by='test', lang=lang, view=view, answer=answer) as r:
        return (r.data if r.data is not None else r.text), (r.undo.id if r.undo else None)
def fails(name, args, code):
    try: core.tools.card_view(me, 'bibcat', name, args, 'en')
    except ToolError as e: assert e.code == code, (e.code, e.message); return e.message
    raise AssertionError(f'{name} {args}: no {code}')
lib = lambda: tools.library_of(core, me['id'])['items']

push(item('r1', 'Purr Frequency', csl={'container-title': 'J. Feline Stud.', 'issued': {'date-parts': [[2017]]}}, checked={'of': 'x'}),
     item('r2', 'Sunbeam Naps', csl={'container-title': 'J. Feline Stud.'}), item('r3', 'Counting Whiskers'))

# the card: a box for each change, as it was → as it will be; one already so left out; Korean
changes = ['r1 | container-title | Journal of Feline Studies', 'r2 | container-title | Journal of Feline Studies', 'r2 | year | 2021', 'r3 | title | Counting Whiskers', 'r1 | author | Marrow, Ilse; Kol, Dev']
cv = core.tools.card_view(me, 'bibcat', 'edit', {'changes': changes}, 'en')
assert cv['text'].splitlines()[:3] == ['Change 4 fields of 2 references in your bibcat library:', '- Purr Frequency · Venue: J. Feline Stud. → Journal of Feline Studies',
                                       '- Sunbeam Naps · Venue: J. Feline Stud. → Journal of Feline Studies'], cv['text']
b = cv['view']['blocks'][0]; rows = {r['id']: r for r in b['rows']}
assert b['type'] == 'changes' and [f['key'] for f in b['fields']] == ['container-title', 'year', 'author'] and b['fields'][0]['label'] == 'Venue', b
assert list(rows) == ['r1', 'r2'] and rows['r2']['cells']['year'] == {'was': '(none)', 'now': '2021'} and set(rows['r1']['cells']) == {'container-title', 'author'} and 'on' not in rows['r1'], rows
assert core.tools.card_view(me, 'bibcat', 'edit', {'changes': changes}, 'ko')['view']['blocks'][0]['fields'][0]['label'] == '학회·저널'
assert core.tools.card_view(me, 'bibcat', 'edit', {'changes': changes}, 'ko')['text'].startswith('bibcat 서재의 참고문헌 2개에서 4곳 고치기:')
# what can't be done stops it all, said by its number; none to change; twice the same
assert fails('edit', {'changes': [changes[0], 'r2 | year | soon']}, 'bad-args').startswith('Change 2 (year of r2):')
assert 'No reference' in fails('edit', {'changes': ['nope | title | x']}, 'not-found')
fails('edit', {'changes': [changes[3]]}, 'bad-args'); fails('edit', {'changes': []}, 'bad-args')
assert 'twice' in fails('edit', {'changes': [changes[0], 'r1 | container-title | Other']}, 'bad-args')

# done: only those left ticked; a reference's fields together, its check gone; one step
was = lib()
done, step = call('edit', {'changes': changes}, answer={'changes': {'r1': ['container-title', 'author'], 'r2': ['year']}})
assert done == {'changed': [{'id': 'r1', 'field': 'container-title', 'before': 'J. Feline Stud.', 'after': 'Journal of Feline Studies'},
                            {'id': 'r1', 'field': 'author', 'before': '', 'after': 'Ilse Marrow; Dev Kol'},
                            {'id': 'r2', 'field': 'year', 'before': '', 'after': '2021'}], 'references': 2}, done
now = lib(); assert now['r1']['csl']['container-title'] == 'Journal of Feline Studies' and now['r1']['csl']['author'][1] == {'family': 'Kol', 'given': 'Dev'} and 'checked' not in now['r1']
assert now['r2']['csl']['container-title'] == 'J. Feline Stud.' and now['r2']['csl']['issued'] == {'date-parts': [[2021]]}, now['r2']
# undone as one step: both references as they were
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and r.json()['skipped'] == [], r.text
now = lib(); assert all(now[k]['csl'] == was[k]['csl'] for k in ('r1', 'r2')) and now['r1']['checked'] == {'of': 'x'}, now
# no card (MCP, the terminal): all of them
done, _ = call('edit', {'changes': changes[:3]}); assert len(done['changed']) == 3 and lib()['r2']['csl']['container-title'] == 'Journal of Feline Studies'

# fill: from its DOI (or the arXiv number given); empty fields ticked, a different one offered unticked; one with neither, said
ANSWERS = {'https://api.crossref.org/works/10.5555%2Fpurr/transform/application/vnd.citationstyles.csl+json': {'type': 'journal-article', 'title': ['Purr Frequency'], 'author': [{'given': 'Ilse', 'family': 'Marrow'}],
               'issued': {'date-parts': [[2018]]}, 'container-title': ['Journal of Feline Studies'], 'volume': '12', 'page': '41-58', 'DOI': '10.5555/PURR'},
           'https://api.datacite.org/dois/application/vnd.citationstyles.csl+json/10.48550%2FarXiv.2401.00002': {'type': 'article', 'title': 'Counting Whiskers', 'author': [{'given': 'Yuki', 'family': 'Saito'}], 'issued': {'date-parts': [[2024]]}}}
# (asked through corecat's safe fetch: the registry's type asked for, bibcat named; not there: None; refused: said)
seen = []; core.fetch = lambda url, **k: (seen.append((url, k)), {'status': 404, 'type': '', 'bytes': b'', 'url': url, 'name': ''})[1]
assert tools._ask('https://api.crossref.org/works/x') is None and seen[0][1]['headers'] == {'Accept': 'application/vnd.citationstyles.csl+json'} and seen[0][1]['app'] == 'bibcat', seen
def refused(url, **k): raise core.FetchError('not-allowed', 'not on the public internet')
core.fetch = refused
try: tools._get('https://api.openalex.org/works'); raise AssertionError('not refused')
except RuntimeError as e: assert 'public internet' in str(e)
asked = []; tools._ask = lambda url: (asked.append(url), ANSWERS.get(url))[1]
push(item('f1', 'Purr Frequency', csl={'DOI': '10.5555/purr', 'issued': {'date-parts': [[2017]]}}), item('f2', 'Counting Whiskers'), item('f3', 'Sunbeam Naps'))
cv = core.tools.card_view(me, 'bibcat', 'fill', {'ids': ['f1', 'f3']}, 'en')
[row] = cv['view']['blocks'][0]['rows']
assert row['id'] == 'f1' and set(row['cells']) == {'author', 'issued', 'container-title', 'volume', 'page'} and set(row['on']) == {'author', 'container-title', 'volume', 'page'}, row
assert row['cells']['issued'] == {'was': '2017', 'now': '2018'} and cv['text'].splitlines()[-1] == 'Left: Sunbeam Naps (no DOI or arXiv number: give one with from)', cv['text']
assert core.tools.card_view(me, 'bibcat', 'fill', {'ids': ['f1']}, 'ko')['text'].startswith('bibcat 서재의 참고문헌 1개를 DOI·arXiv 등록 정보로 채우기')
done, step = call('fill', {'ids': ['f1', 'f3']}, answer={'changes': {'f1': ['volume', 'page', 'issued']}})
f1 = lib()['f1']['csl']; assert f1['volume'] == '12' and f1['page'] == '41-58' and f1['issued'] == {'date-parts': [[2018]]} and 'author' not in f1, f1
assert done['left'] == [{'id': 'f3', 'why': 'no DOI or arXiv number: give one with from'}] and len(done['changed']) == 3, done
# from: one reference by the arXiv number given (a bare one too); with no card, the empty ones only
done, _ = call('fill', {'ids': ['f2'], 'from': '2401.00002'}); assert [x['field'] for x in done['changed']] == ['author', 'issued', 'publisher', 'URL'] and lib()['f2']['csl']['author'] == [{'given': 'Yuki', 'family': 'Saito'}], done
fails('fill', {'ids': ['f1', 'f2'], 'from': '2401.00002'}, 'bad-args'); fails('fill', {'ids': ['f2'], 'from': 'soon'}, 'bad-args')
assert 'already as registered' in fails('fill', {'ids': ['f2'], 'from': '2401.00002'}, 'bad-args')
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and lib()['f1']['csl'].get('volume') is None, r.text

# merge: the one kept takes what the others lack (empty fields, tags, collections, PDFs, notes); the ticked go to the trash; one step
push(item('m1', 'Loaf Positions', csl={'DOI': '10.5555/loaf'}, tags=['naps'], collections=['k9'], note='Mine.'),
     item('m2', 'Loaf Positions', csl={'DOI': '10.5555/loaf', 'volume': '3', 'container-title': 'Annals of Napping Research'}, tags=['loaf', 'naps'], files=[{'hash': 'h1', 'name': 'l.pdf', 'size': 1}], note='From pdfcat.'),
     item('m3', 'Loaf positions', collections=['k8']))
cv = core.tools.card_view(me, 'bibcat', 'merge', {'groups': ['m1: m2, m3']}, 'en')
assert [r['id'] for r in cv['view']['blocks'][1]['rows']] == ['m2', 'm3'] and cv['text'].splitlines()[1] == '- Loaf Positions ← Loaf Positions, Loaf positions', cv['text']
assert 'twice in one' in fails('merge', {'groups': ['m1: m2, m2']}, 'bad-args') and 'the one kept first' in fails('merge', {'groups': ['m1']}, 'bad-args')
done, step = call('merge', {'groups': ['m1: m2, m3']}, answer={'gone': ['m2']})
now = lib(); m1 = now['m1']
assert done == {'merged': [{'kept': 'm1', 'trashed': ['m2']}]} and now['m2']['trashed'] and not now['m3'].get('trashed'), done
assert m1['csl']['volume'] == '3' and m1['tags'] == ['naps', 'loaf'] and m1['collections'] == ['k9'] and m1['files'][0]['hash'] == 'h1' and m1['note'] == 'Mine.\n\nFrom pdfcat.', m1
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and not lib()['m2'].get('trashed') and lib()['m1']['note'] == 'Mine.', r.text

# find and list by the advanced search's conditions; unfiled
push(item('s1', 'Nap Timing', csl={'issued': {'date-parts': [[2019]]}, 'type': 'paper-conference'}, tags=['naps'], files=[{'hash': 'h2', 'name': 'n.pdf', 'size': 1}], collections=['k1']),
     item('s2', 'Nap Timing II', csl={'issued': {'date-parts': [[2023]]}}, tags=['naps']), {'kind': 'collection', 'id': 'k1', 'value': {'id': 'k1', 'name': 'Sleep', 'parent': None, 'added': 1, 'rank': 0}},
     {'kind': 'collection', 'id': 'k2', 'value': {'id': 'k2', 'name': 'Purring', 'parent': None, 'added': 1, 'rank': 1}}, {'kind': 'collection', 'id': 'k3', 'value': {'id': 'k3', 'name': 'Whiskers', 'parent': None, 'added': 1, 'rank': 2}})
ids = lambda name, a: [r['id'] for r in call(name, a)[0]['references']]
assert ids('find', {'words': 'nap timing', 'year_from': 2020})[0] == 's2' and 's1' not in ids('find', {'words': 'nap timing', 'year_from': 2020}) and ids('find', {'words': 'nap timing', 'has_pdf': True})[0] == 's1' and 's2' not in ids('find', {'words': 'nap timing', 'has_pdf': True}) and ids('find', {'words': 'nap', 'type': 'paper-conference'}) == ['s1']
assert set(ids('list', {'tag': 'naps', 'year_to': 2020})) == {'s1'} and 's2' in ids('list', {'unfiled': True}) and 's1' not in ids('list', {'unfiled': True}) and ids('find', {'words': 'nap', 'tag': 'naps', 'has_pdf': False}) == ['s2', 'm1']
# out of every collection (no collection with out)
push(item('u1', 'Tail Flicks', collections=['k1', 'k2']))
assert core.tools.card(me, 'bibcat', 'file', {'ids': ['u1', 's2'], 'out': True}, 'en').splitlines()[0] == 'Take 1 out of every collection (they stay in the library, unfiled):'
call('file', {'ids': ['u1'], 'out': True}); assert lib()['u1']['collections'] == []
# a collection's place among those beside it
assert core.tools.card(me, 'bibcat', 'move_collection', {'collection': 'Whiskers', 'before': 'Sleep'}, 'en') == 'Move the collection "Whiskers" in your bibcat library to the top, before "Sleep"'
call('move_collection', {'collection': 'Whiskers', 'before': 'Purring'})
order = sorted((c for c in tools.library_of(core, me['id'])['collections'].values() if isinstance(c, dict)), key=lambda c: c.get('rank', 99)); assert [c['name'] for c in order][:3] == ['Sleep', 'Whiskers', 'Purring'], order
fails('move_collection', {'collection': 'Whiskers', 'before': 'Whiskers'}, 'bad-args')
# a tag renamed everywhere, then deleted; one step each
_, step = call('retag', {'tag': 'Naps', 'to': 'sleep'}); assert lib()['s1']['tags'] == ['sleep'] and lib()['s2']['tags'] == ['sleep']
assert core.tools.card(me, 'bibcat', 'retag', {'tag': 'sleep'}, 'en').startswith('Delete the tag "sleep": taken off 4 references:')
call('retag', {'tag': 'sleep'}); assert lib()['s1']['tags'] == [] and 'No reference has the tag' in fails('retag', {'tag': 'sleep'}, 'not-found')
# detach: by name; the file isn't asked about here (it stays in the person's files)
assert call('get', {'id': 's1'})[0]['attached'] == ['n.pdf']
assert core.tools.card(me, 'bibcat', 'detach', {'id': 's1', 'file': 'n.pdf'}, 'en') == 'Detach n.pdf from "Nap Timing" (the file stays in your files)'
assert 'its files are' in fails('detach', {'id': 's1', 'file': 'x.pdf'}, 'not-found')
call('detach', {'id': 's1'}); assert lib()['s1']['files'] == []
# erase: from the trash only, for good; a lasting tool (no step)
specs = {s.name: s for s in core.tools.list(me, apps=['bibcat'])}; assert specs['erase'].kind == 'lasting' and specs['retag'].kind == 'change'
assert 'trash first' in fails('erase', {'ids': ['s2']}, 'bad-args')
call('trash', {'ids': ['s2']}); assert core.tools.card(me, 'bibcat', 'erase', {'all_trash': True}, 'en').startswith('Erase ')
done, step = call('erase', {'ids': ['s2']}); assert done['erased'][0]['id'] == 's2' and 's2' not in lib() and step is None, done
# RIS
got = call('export', {'format': 'ris', 'ids': ['s1', 'f1']})[0]
assert got.splitlines()[:3] == ['TY  - CPAPER', 'TI  - Nap Timing', 'PY  - 2019'] and 'DO  - 10.5555/purr' in got and got.count('ER  - ') == 2, got

# add from text: BibTeX (LaTeX undone, a @string, arXiv's eprint), RIS, CSL-JSON; one there already by its DOI offered to merge; a tick for each
bib = r"""@string{fs = "Journal of Feline Studies"}
@article{marrow2017, title={Purr Frequency as a {Signal}}, author={M{\"u}ller, J{\"o}rg and Kol, Dev}, year={2017}, month=mar, journal=fs, pages={41--58}, doi={10.5555/PURR}}
@inproceedings{wren2021, title = "A Field Guide to {Sunbeam} Naps", author = {Iris Wren and Hugo van der Lind}, booktitle = {Proceedings of the Cat Vision Conference}, year = 2021}
@misc{saito2024, title={Whisker Reach}, author={Saito, Yuki}, year={2024}, eprint={2401.00009}, archivePrefix={arXiv}}"""
cv = core.tools.card_view(me, 'bibcat', 'add', {'text': bib}, 'en'); lines = cv['text'].splitlines()
assert lines[:3] == ['Add 2 to your bibcat library:', '- A Field Guide to Sunbeam Naps (2021)', '- Whisker Reach (2024)'] and lines[3].startswith('Already in the library'), lines
assert [b['type'] for b in cv['view']['blocks']][:2] == ['checks', 'choice'], cv['view']
done, step = call('add', {'text': bib}, answer={'new': ['n0'], 'all': 'keep'})
got = {i['csl']['title']: i['csl'] for i in lib().values() if i['csl'].get('title') == 'A Field Guide to Sunbeam Naps'}
assert len(done['added']) == 1 and got['A Field Guide to Sunbeam Naps']['author'][1] == {'given': 'Hugo', 'non-dropping-particle': 'van der', 'family': 'Lind'}, (done, got)
assert got['A Field Guide to Sunbeam Naps']['container-title'] == 'Proceedings of the Cat Vision Conference' and not any(i['csl'].get('title') == 'Whisker Reach' for i in lib().values())
from bibcat_server.formats import parse
m = parse(bib)[1][0]
assert m['author'][0] == {'family': 'Müller', 'given': 'Jörg'} and m['issued'] == {'date-parts': [[2017, 3]]} and m['container-title'] == 'Journal of Feline Studies' and m['page'] == '41-58' and m['DOI'] == '10.5555/purr', m
assert parse(bib)[1][2]['number'] == 'arXiv:2401.00009' and parse(bib)[1][2]['type'] == 'article'
ris_text = 'TY  - JOUR\nTI  - Loaf Geometry\nAU  - Holt, Lena\nPY  - 2020/05\nT2  - Annals of Napping Research\nSP  - 3\nEP  - 9\nER  - \n'
assert parse(ris_text) == ('ris', [{'type': 'article-journal', 'title': 'Loaf Geometry', 'author': [{'family': 'Holt', 'given': 'Lena'}], 'issued': {'date-parts': [[2020, 5]]}, 'container-title': 'Annals of Napping Research', 'page': '3-9'}]), parse(ris_text)
done, _ = call('add', {'text': '[{"type": "book", "title": "Written by Hand", "author": [{"family": "Moss", "given": "Bo"}]}]'}); assert done['added'][0]['title'] == 'Written by Hand'
assert 'No reference could be read' in fails('add', {'text': 'just some words'}, 'bad-args')

# My files: an export put there (a file to open); a PDF there attached by its name (one step); a .bib there imported
from corecat.storage.store import Who
who = Who(me, 'bibcat', picks=True)
with core.tools.call(me, 'bibcat', 'export', {'format': 'bibtex', 'ids': ['f1'], 'to_files': True, 'name': 'Thesis refs'}, by='test') as r:
    assert r.data['file'] == 'Thesis refs.bib' and r.files and r.open(r.files[0]).read().startswith(b'@article{'), (r.data, r.files)
pdf = b'%PDF-1.4 sunbeams\n%%EOF'; n = core.store.put_file(who, 'Sunbeam field guide.pdf', pdf, 'application/pdf')
assert core.tools.card(me, 'bibcat', 'attach', {'id': 'f3', 'file': 'sunbeam field'}, 'en') == 'Attach Sunbeam field guide.pdf from your files to "Sunbeam Naps"'
done, step = call('attach', {'id': 'f3', 'file': 'sunbeam field'}); f = lib()['f3']['files'][0]
assert f['node'] == n['id'] and f['name'] == 'Sunbeam field guide.pdf' and f['size'] == len(pdf) and step, f
assert 'attached to it already' in fails('attach', {'id': 'f3', 'file': n['id']}, 'bad-args') and 'No file' in fails('attach', {'id': 'f3', 'file': 'nothing like it'}, 'not-found')
assert call('get', {'id': 'f3'})[0]['attached'] == ['Sunbeam field guide.pdf']
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and lib()['f3']['files'] == [], r.text
b = core.store.put_file(who, 'from-zotero.bib', b'@book{moss2019, title={Box Sleeping}, author={Moss, Bo}, year={2019}, publisher={Purr Press}}', 'application/x-bibtex')
done, _ = call('add', {'file': b['id']}); assert [x['title'] for x in done['added']] == ['Box Sleeping'], done

# a reference by the start of its id, or its title; more than one: said
push(item('3f2a9c41-7d1e-4b8e-9a55-0c1d2e3f4a5b', 'Chirp Timing in Kittens'), item('3f2a9c99-1111-4b8e-9a55-0c1d2e3f4a5b', 'Chirp Timing in Adults'))
assert call('get', {'id': '3f2a9c41'})[0]['csl']['title'] == 'Chirp Timing in Kittens' and call('get', {'id': 'chirp timing in adults'})[0]['id'].startswith('3f2a9c99')
assert 'more than one' in fails('trash', {'ids': ['3f2a9c']}, 'bad-args')
assert 'bibcat_make_collection' in fails('file', {'ids': ['3f2a9c41'], 'collection': 'To read'}, 'not-found')
# a collection made with references in it: one card (a box for each), one step
cv = core.tools.card_view(me, 'bibcat', 'make_collection', {'name': 'Chirps', 'ids': ['3f2a9c41', 'Chirp Timing in Adults']}, 'en')
assert cv['text'].splitlines()[0] == 'Make the collection "Chirps" in your bibcat library, with 2 references in it:' and len(cv['view']['blocks'][1]['rows']) == 2, cv
done, step = call('make_collection', {'name': 'Chirps', 'ids': ['3f2a9c41', 'Chirp Timing in Adults']})
assert [x['title'] for x in done['filed']] == ['Chirp Timing in Kittens', 'Chirp Timing in Adults'] and all(done['id'] in lib()[k]['collections'] for k in lib() if k.startswith('3f2a9c')), done
r = boss.post(f'/api/bibcat/_steps/{step}/undo'); assert r.status_code == 200 and not any(lib()[k]['collections'] for k in lib() if k.startswith('3f2a9c')), r.text
# outline: what to do next, first; short ids, which a plan takes back
got = [r['id'] for r in call('find', {'words': 'chirp timing'})[0]['references']]; assert got[:2] == ['3f2a9c41', '3f2a9c99'], got
assert '3f2a9c41' in [r['id'] for r in call('list', {'limit': 200})[0]['references']]
o = call('outline', {})[0]; assert list(o)[0] == 'then' and 'bibcat_organize' in o['now'] and 'bibcat_organize' in o['then'], list(o)
row = next(x for x in o['references'] if x.startswith('Chirp Timing in Kittens')); assert row.endswith('id: 3f2a9c41'), row
done, _ = call('organize', {'plan': ['new: Chirps again', 'file: 3f2a9c41, 3f2a9c99 => Chirps again']})
assert sum(1 for k in lib() if k.startswith('3f2a9c') and lib()[k]['collections']) == 2, done
print('ok')
