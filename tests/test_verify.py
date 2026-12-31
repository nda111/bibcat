"""The reference check on the server (bibcat_server/verify.py, the pages' verify/ ported): a library item checked as a page checks it, by
its DOI or its title at Crossref, DataCite, Semantic Scholar and OpenReview (through plugin.py's own), and put right as "Use what was
found" does. Nothing real is asked: every answer is the test's own (CASES), and the papers are invented.
Run: uv run python tests/test_verify.py"""
import json
from urllib.parse import parse_qs, quote, urlsplit

CR, DC = 'https://api.crossref.org', 'https://api.datacite.org'
SELECT = 'DOI,title,subtitle,author,issued,published-print,published-online,container-title,type,updated-by'
CSL = 'application/vnd.citationstyles.csl+json'
enc = lambda s: quote(s, safe="-_.!~*'()")
cr_doi = lambda doi: f'{CR}/works/{enc(doi)}'
cr_csl = lambda doi: f'{CR}/works/{enc(doi)}/transform/{CSL}'
cr_search = lambda q: f'{CR}/works?query.bibliographic={enc(q)}&rows=8&select={SELECT}'
dc_doi = lambda doi: f'{DC}/dois/{enc(doi)}'
quoted = lambda words, how: '(' + f' {how} '.join(f'"{w}"' for w in words) + ')'
dc_search = lambda words, who: f'{DC}/dois?query={enc("titles.title:" + quoted(words, "AND") + " AND creators.name:" + quoted(who, "OR"))}&page%5Bsize%5D=8'
ok = lambda body: [200, body]
DOWN = [503, None]


def item(id, title, people, year, **csl):
    return {'id': id, 'csl': {'type': csl.pop('type', 'article-journal'), 'title': title, 'author': [{'given': g, 'family': f} for g, f in people],
                              **({'issued': {'date-parts': [[year]]}} if year else {}), **csl},
            'tags': [], 'collections': [], 'files': [], 'note': '', 'added': 1, 'modified': 1}


def work(doi, title, people, year, venue, type='journal-article', **more):
    return {'DOI': doi, 'title': [title], 'author': [{'given': g, 'family': f, 'sequence': 'first'} for g, f in people], 'issued': {'date-parts': [[year]]},
            'container-title': [venue] if venue else [], 'type': type, **more}


# Each: the item, what each address answers (any other: 404), what OpenReview has of a title ('fail': it doesn't answer)
CASES = {
    'confirmed': {
        'item': item('r1', 'Whisker Dynamics in Sleeping Felines', [('Ilse', 'Marrow'), ('Tomas', 'Purr')], 2021, **{'container-title': 'Journal of Feline Studies', 'DOI': '10.5555/whisk.2021.1'}),
        'answers': {cr_doi('10.5555/whisk.2021.1'): ok({'message': work('10.5555/whisk.2021.1', 'Whisker Dynamics in Sleeping Felines', [('Ilse', 'Marrow'), ('Tomas', 'Purr')], 2021, 'Journal of Feline Studies')})},
    },
    'differs': {
        'item': item('r2', 'Purring Networks for Low-Light Detection', [('Dev', 'Kol')], 2019, **{'container-title': 'CVPR', 'type': 'paper-conference'}),
        'answers': {
            cr_search('Purring Networks for Low-Light Detection Dev Kol'): ok({'message': {'items': [
                work('10.5555/purr.2022', 'Purring Networks for Low-Light Detection', [('Dev', 'Kol')], 2022, 'European Conference on Computer Vision', 'proceedings-article'),
                work('10.5555/other.1', 'Barking at Shadows', [('Rex', 'Hound')], 2010, 'Dog Letters')]}}),
            cr_csl('10.5555/purr.2022'): ok({'type': 'paper-conference', 'title': 'Purring Networks for Low-Light Detection', 'author': [{'given': 'Dev', 'family': 'Kol', 'sequence': 'first', 'affiliation': []}],
                                             'issued': {'date-parts': [[2022, 10, 23]]}, 'container-title': 'Computer Vision – ECCV 2022', 'page': '101-117', 'publisher': 'Springer Nature Switzerland',
                                             'DOI': '10.5555/PURR.2022', 'URL': 'https://doi.org/10.5555/purr.2022', 'reference': [{'key': 'x'}]}),
        },
    },
    'missing': {
        'item': item('r3', 'Quantum Yarn Ball Entanglement', [('Mia', 'Paw')], 2020),
        'answers': {cr_search('Quantum Yarn Ball Entanglement Mia Paw'): ok({'message': {'items': []}})},
    },
    'failed': {
        'item': item('r4', 'Tail Flicks as Social Signals', [('Bo', 'Tabby')], 2017),
        'answers': {cr_search('Tail Flicks as Social Signals Bo Tabby'): DOWN,
                    dc_search(['Tail', 'Flicks', 'Social', 'Signals'], ['Bo', 'Tabby']): DOWN,
                    'https://api.semanticscholar.org/graph/v1/paper/search/match?query=Tail%20Flicks%20as%20Social%20Signals&fields=title,year,venue,externalIds,authors,publicationTypes,publicationVenue,journal': DOWN},
        'openreview': {'Tail Flicks as Social Signals': 'fail'},
    },
    'published': {
        'item': item('r5', 'Self-Grooming Transformers', [('Lin', 'Mew')], 2021, DOI='10.48550/arXiv.2101.00001', type='article'),
        'answers': {
            dc_doi('10.48550/arXiv.2101.00001'): ok({'data': {'attributes': {'doi': '10.48550/arxiv.2101.00001', 'titles': [{'title': 'Self-Grooming Transformers'}],
                                                                             'creators': [{'name': 'Mew, Lin', 'givenName': 'Lin', 'familyName': 'Mew'}], 'publicationYear': 2021,
                                                                             'publisher': 'arXiv', 'types': {'resourceTypeGeneral': 'Preprint'}}}}),
            cr_search('Self-Grooming Transformers Lin Mew'): ok({'message': {'items': [
                work('10.5555/groom.2022', 'Self-Grooming Transformers', [('Lin', 'Mew')], 2022, 'Advances in Neural Information Processing Systems', 'proceedings-article')]}}),
        },
    },
    'retracted': {
        'item': item('r6', 'Catnip Effects on Short-Term Memory', [('Oda', 'Whisk')], 2018, **{'container-title': 'Journal of Feline Studies', 'DOI': '10.5555/nip.2018'}),
        'answers': {cr_doi('10.5555/nip.2018'): ok({'message': work('10.5555/nip.2018', 'Catnip Effects on Short-Term Memory', [('Oda', 'Whisk')], 2018, 'Journal of Feline Studies',
                                                                     **{'updated-by': [{'type': 'retraction', 'DOI': '10.5555/nip.2018.r', 'label': 'Retraction'}]})})},
    },
    'wrong id': {
        'item': item('r7', 'Feline Gait Analysis with Wearable Sensors', [('Ravi', 'Toe')], 2020, **{'container-title': 'Journal of Feline Studies', 'DOI': '10.5555/gait.2020'}),
        'answers': {
            cr_doi('10.5555/gait.2020'): ok({'message': work('10.5555/gait.2020', 'Canine Bark Classification at Night', [('Zed', 'Woof')], 2015, 'Dog Letters')}),
            cr_search('Feline Gait Analysis with Wearable Sensors Ravi Toe'): ok({'message': {'items': [
                work('10.5555/gait.2020b', 'Feline Gait Analysis with Wearable Sensors', [('Ravi', 'Toe')], 2020, 'Journal of Feline Studies', volume='12', page='1-9')]}}),
            cr_csl('10.5555/gait.2020b'): ok({'type': 'article-journal', 'title': 'Feline Gait Analysis with Wearable Sensors', 'author': [{'given': 'Ravi', 'family': 'Toe'}],
                                              'issued': {'date-parts': [[2020, 3]]}, 'container-title': 'Journal of Feline Studies', 'volume': '12', 'page': '1-9', 'DOI': '10.5555/gait.2020b',
                                              'URL': 'https://doi.org/10.5555/gait.2020b'}),
        },
    },
    'openreview': {
        'item': item('r8', 'Nap Scheduling via Reinforcement Learning', [('Sol', 'Purrington'), ('Kit', 'Mau')], 2024, **{'container-title': 'ICLR 2024', 'type': 'paper-conference'}),
        'answers': {cr_search('Nap Scheduling via Reinforcement Learning Sol Purrington'): ok({'message': {'items': []}})},
        'openreview': {'Nap Scheduling via Reinforcement Learning': [{'id': 'nApS1', 'title': 'Nap Scheduling via Reinforcement Learning', 'authors': ['Sol Purrington', 'Kit Mau'],
                                                                      'year': 2024, 'venue': 'ICLR 2024 Conference Withdrawn Submission',
                                                                      'venueid': 'ICLR.cc/2024/Conference/Withdrawn_Submission', 'doi': ''}]},
    },
    'web': {'item': item('r9', 'Litterbox Docs', [], None, type='webpage', URL='https://docs.example.org/litterbox'), 'answers': {}},
}


# ---- the outside world, as each case has it
class FetchError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class Core:
    FetchError = FetchError

    def __init__(self):
        self.case, self.asked = {}, []

    def fetch(self, url, most=0, seconds=0, headers=None, app=''):
        assert app == 'bibcat' and set(headers or {}) <= {'Accept'} and seconds <= 10, (headers, seconds)
        self.asked.append(url)
        status, body = self.case.get('answers', {}).get(url, [404, None])
        return {'status': status, 'type': 'application/json', 'bytes': b'' if body is None else json.dumps(body).encode(), 'url': url, 'name': ''}


def setup():
    """verify with the test's outside world: core.fetch and OpenReview (plugin.py's _or_works) answer from the case being run"""
    from fastapi import HTTPException
    import bibcat_server.plugin as plugin
    import bibcat_server.verify as verify
    core = Core()
    plugin.app.core = core

    def or_works(which, title):
        core.asked.append(f'openreview {which} {title}')
        got = core.case.get('openreview', {}).get(title, [])
        if got == 'fail':
            raise HTTPException(502, 'openreview')
        return json.loads(json.dumps(got)) if which == 'newer' else []
    plugin._or_works = or_works
    verify.hurry(1000)
    return core, verify


def run(core, verify, name):
    """A case's item checked, and (found) put right: (its Checked, the CSL then, what's kept then)"""
    core.case, core.asked = CASES[name], []
    verify.forget_answers()
    r = verify.check_item(json.loads(json.dumps(CASES[name]['item'])))
    put = verify.corrected(CASES[name]['item'], r, at=0) if r.get('found') else None
    return r, put


def main():
    core, verify = setup()
    got = {}
    for name, case in CASES.items():
        got[name] = run(core, verify, name)
        missed = [u for u in case['answers'] if u not in core.asked]
        assert not missed, (name, missed)  # (every answer of the case was asked for: none of its addresses is mistyped)
        r = got[name][0]
        assert r['rules'] == verify.RULES == 3 and set(r) <= {'verdict', 'found', 'differences', 'wrongId', 'why', 'corrected', 'published', 'rules', 'edition', 'asked', 'kind'}, r
        json.dumps(r)

    # confirmed by its DOI: nothing else asked
    r, put = got['confirmed']
    assert r['verdict'] == 'confirmed' and r['differences'] == [] and r['asked'] == [{'source': 'crossref', 'answer': 'found'}] and r['kind'] == 'journal', r
    assert r['found']['doi'] == '10.5555/whisk.2021.1' and r['found']['source'] == 'crossref' and r['corrected'] is False and 'wrongId' not in r, r
    # differs: its year and where it came out, both listed; "Use what was found" writes the record's (looked up by its DOI) and it's confirmed then
    r, put = got['differs']
    assert r['verdict'] == 'differs' and r['differences'] == [{'field': 'year', 'cited': '2019', 'found': '2022'}, {'field': 'venue', 'cited': 'CVPR', 'found': 'European Conference on Computer Vision'}], r
    assert [a['source'] for a in r['asked']] == ['crossref', 'datacite', 'semantic', 'openreview'] and r['asked'][0]['answer'] == 'found', r['asked']
    assert verify.off_in(CASES['differs']['item'], r) == ['year', 'venue', 'doi'], verify.off_in(CASES['differs']['item'], r)
    core.case = CASES['differs']
    csl = verify.corrected_csl(CASES['differs']['item'], r)
    assert csl == {'type': 'paper-conference', 'title': 'Purring Networks for Low-Light Detection', 'author': [{'given': 'Dev', 'family': 'Kol'}], 'issued': {'date-parts': [[2022, 10, 23]]},
                   'container-title': 'Computer Vision – ECCV 2022', 'DOI': '10.5555/purr.2022', 'page': '101-117', 'publisher': 'Springer Nature Switzerland'}, csl  # (no address: its DOI is one)
    assert put['csl'] == csl and put['checked']['result']['verdict'] == 'confirmed' and put['checked']['result']['differences'] == [] and put['checked']['of'] == verify.check_key(csl)
    assert put['checked']['result']['found']['venue'] == 'Computer Vision – ECCV 2022' and put['checked']['result']['found']['year'] == 2022
    assert verify.checked_of({**CASES['differs']['item'], 'csl': csl, 'checked': put['checked']}) == put['checked']  # (kept: it's of what it says now)
    # missing: nobody has it
    r, _ = got['missing']
    assert r['verdict'] == 'missing' and 'why' not in r and all(a['answer'] == 'none' for a in r['asked']) and len(r['asked']) == 4, r
    # unsure: none of them answered (each asked as often as it allows)
    r, _ = got['failed']
    assert r['verdict'] == 'unsure' and r['why'] == 'failed' and [a['answer'] for a in r['asked']] == ['failed'] * 4, r
    run(core, verify, 'failed')
    assert sum(u.startswith(f'{CR}/works?') for u in core.asked) == 3 and sum('semanticscholar' in u for u in core.asked) == 4 and sum(u.startswith('openreview') for u in core.asked) == 3, core.asked
    # a preprint that came out later: published, said where; not that it differs
    r, put = got['published']
    assert r['verdict'] == 'confirmed' and r['published'] == 'Advances in Neural Information Processing Systems 2022' and r['found']['kind'] == 'conference' and r['kind'] == 'arxiv', r
    assert [a['source'] for a in r['asked']] == ['datacite', 'crossref'], r['asked']
    # retracted, as Crossref says
    r, _ = got['retracted']
    assert r['verdict'] == 'retracted' and r['found']['updates'] == [{'type': 'retraction', 'doi': '10.5555/nip.2018.r'}], r
    # its DOI is another work's: said, and the right one found by its title
    r, put = got['wrong id']
    assert r['wrongId'] == {'id': '10.5555/gait.2020', 'title': 'Canine Bark Classification at Night', 'url': 'https://doi.org/10.5555/gait.2020'}, r
    assert r['verdict'] == 'differs' and r['differences'] == [{'field': 'doi', 'cited': '10.5555/gait.2020', 'found': '10.5555/gait.2020b'}] and r['found']['doi'] == '10.5555/gait.2020b', r
    assert put['csl']['DOI'] == '10.5555/gait.2020b' and put['csl']['volume'] == '12' and 'wrongId' not in put['checked']['result'], put
    # only OpenReview has it, withdrawn: where it was cited isn't where it is
    r, _ = got['openreview']
    assert r['verdict'] == 'differs' and r['found']['venue'] == 'ICLR 2024 (Withdrawn)' and r['found']['status'] == 'withdrawn' and r['found']['url'] == 'https://openreview.net/forum?id=nApS1', r
    assert r['differences'] == [{'field': 'venue', 'cited': 'ICLR 2024', 'found': 'ICLR 2024 (Withdrawn)'}] and r['asked'][-1] == {'source': 'openreview', 'answer': 'found'}, r
    # a web page: not looked for
    r, _ = got['web']
    assert r == {'verdict': 'unsure', 'why': 'web', 'differences': [], 'asked': [], 'kind': 'web', 'rules': 3}, r

    # stored as a page stores it; an older check's is not known any more, one said by hand still is
    i = CASES['confirmed']['item']
    s = verify.stored(got['confirmed'][0], i, at=5)
    assert s == {'result': got['confirmed'][0], 'of': verify.check_key(i['csl']), 'at': 5} and verify.checked_of({**i, 'checked': s}) == s
    assert verify.check_key({'type': 'x', 'title': 'T', 'abstract': 'gone', 'issued': {'date-parts': [[2020]]}}) == '[["issued",{"date-parts":[[2020]]}],["title","T"],["type","x"]]'
    assert verify.checked_of({**i, 'csl': {**i['csl'], 'title': 'Else'}, 'checked': s}) is None
    old = {**s, 'result': {**s['result'], 'rules': 1}}
    assert verify.checked_of({**i, 'checked': old}) is None and verify.checked_of({**i, 'checked': {**old, 'own': 'confirmed'}})
    assert verify.is_to_correct({**CASES['differs']['item'], 'checked': verify.stored(got['differs'][0], CASES['differs']['item'])})
    assert not verify.is_to_correct({**CASES['confirmed']['item'], 'checked': s})
    print('ok')


if __name__ == '__main__':
    main()
