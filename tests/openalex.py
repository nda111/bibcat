"""OpenAlex as a test has it: a few papers made up, in the form of its answers (and Semantic Scholar's, and the registries'); nothing is asked of the
real ones. Used by test_related.py and test_lineage.py"""
import json, re, urllib.parse
from app import recorded

W = lambda n, title, year, cited, doi='', field='Computer Science', who=('Ada Lovelace', 'Alan Turing'), refs=(), where='A Journal', **k: {
    'id': f'https://openalex.org/W{n}', 'doi': f'https://doi.org/{doi}' if doi else None, 'display_name': title, 'publication_year': year, 'type': 'article', 'cited_by_count': cited,
    'primary_location': {'landing_page_url': None, 'source': {'display_name': where, 'type': 'journal'}}, 'authorships': [{'author': {'display_name': a}} for a in who],
    'topics': [{'id': 'https://openalex.org/T1', 'display_name': 'A topic', 'field': {'display_name': field}}], 'keywords': [{'display_name': 'a word'}], 'referenced_works': [f'https://openalex.org/W{r}' for r in refs], **k}
RES = W(1, 'Deep Residual Learning for Image Recognition', 2016, 5000, '10.1109/cvpr.2016.90', refs=[10, 11, 12])
OLD = [W(10, 'An old one, cited most', 1990, 900, '10.5555/old.1'), W(11, 'Attention is <i>all</i> you need &amp; more', 2012, 300, '10.5555/old.2', refs=[10], where='Oxford University Research Archive/Proceedings - Oxford University Research Archive'),
       W(12, 'A third that it cites, with no DOI', 2015, 20)]
# (who cites whom, for the drawing: 0 (2017) <- 1 (2018) <- 2 (2019), and each what's before it too; 3 and 4 only the paper)
NEW = [W(100 + k, f'Follower number {k}', 2017 + k % 8, 4000 - k, f'10.5555/new.{k}', refs=[1, *{1: [100, 10], 2: [100, 101, 11], 5: [101]}.get(k, [])]) for k in range(120)]
# one whose record has another's in it: ten of its own, six of another field, four from years later
MIX = W(50, 'A paper with two records in one', 2017, 80, '10.5555/mix')
MINE = [W(500 + k, f'A reference truly its own {k}', 2010 + k % 6, 100 - k, f'10.5555/own.{k}') for k in range(10)]
OTHERS = [W(600 + k, f'On quite another matter {k}', 2005, 95 - k, f'10.5555/far.{k}', field='Chemistry') for k in range(6)] + [W(700 + k, f'From years after it {k}', 2021, 90 - k, f'10.5555/late.{k}') for k in range(4)]
BY = {w['id'].split('/')[-1]: w for w in [RES, MIX, *OLD, *NEW, *MINE, *OTHERS]}
CITES = {'W1': OLD, 'W50': MINE + OTHERS, 'W100': [RES, OLD[0]], 'W10': []}; CITED = {'W1': NEW, 'W50': [], 'W100': [], 'W10': [RES]}
# the editions of two it cites: printed again in 2019, first at a conference in 2011 (a record of its own, with no DOI); and a preprint that came out later
RE = W(20, 'A thing of 2011, printed again', 2019, 700, '10.5555/again', where='Communications of the ACM')
PRE = W(21, 'First a preprint, then at a conference', 2013, 650, '10.48550/arxiv.1301.00001', type='preprint', primary_location={'landing_page_url': 'https://arxiv.org/abs/1301.00001', 'source': {'display_name': 'arXiv', 'type': 'repository'}},
        locations=[{'landing_page_url': 'https://example.org/x', 'raw_source_name': 'ICLR 2014: accepted papers', 'source': None}])
EDITIONS = [W(90, 'A thing of 2011, printed again', 2011, 90, type='conference-paper', primary_location={'landing_page_url': 'https://example.org/first.pdf', 'source': {'display_name': 'neural information processing systems', 'type': 'conference'}}),
            W(91, 'A thing of 2011, printed again', 2009, 30, who=('Somebody Else',))]  # (another's, of the same title: not it)
YEARS = W(60, 'One that cites an edition of each', 2016, 60, '10.5555/years', refs=[20, 21])
BY |= {w['id'].split('/')[-1]: w for w in (RE, PRE, YEARS)}; CITES['W60'] = [RE, PRE]; CITED['W60'] = [W(61, 'It came out before what it cites', 2012, 40, '10.5555/before', refs=[60, 21])]; BY['W61'] = CITED['W60'][0]
plain = lambda s: re.sub(r'\s+', ' ', re.sub(r'[^\w\s-]+', ' ', re.sub(r'<[^>]+>', '', s).replace('&amp;', '&'))).strip()
SELECT = {'id', 'doi', 'display_name', 'publication_year', 'type', 'cited_by_count', 'primary_location', 'locations', 'authorships', 'topics', 'keywords', 'referenced_works'}

BIB = """@inproceedings{a, title={Deep Residual Learning for Image Recognition}, author={He, Kaiming}, year={2016}, doi={10.1109/CVPR.2016.90}}
@article{b, title={An old one, cited most}, author={Lovelace, Ada}, year={1990}, doi={10.5555/OLD.1}}
@article{c, title={A paper with two records in one}, author={Lovelace, Ada}, year={2017}}
@article{d, title={Nobody has heard of this paper at all}, author={Nobody, N.}, year={2001}}
@article{f, title={One that cites an edition of each}, author={Lovelace, Ada}, year={2016}, doi={10.5555/years}}
@misc{e, author={Untitled, U.}, year={2002}}"""


class OpenAlex:
    """Its answers; `no`: a status it gives to all; `asked`: what was"""
    def __init__(self, ctx):
        self.asked, self.no, self.semantic, self.looked, self.theirs = [], None, [], [], [m['display_name'] for m in MINE]
        ctx.route(re.compile(r'https://api\.openalex\.org/.*'), self.answer); ctx.route(re.compile(r'https://api\.semanticscholar\.org/.*'), self.other)
        ctx.route(re.compile(r'https://api\.(crossref|datacite)\.org/.*'), self.registry)
    def give(self, route, body, status=200, **headers):
        route.fulfill(status=status, headers={'access-control-allow-origin': '*', 'access-control-expose-headers': 'X-RateLimit-Remaining, X-RateLimit-Reset', 'content-type': 'application/json', **headers}, body=json.dumps(body))
    def answer(self, route):
        u = urllib.parse.urlsplit(route.request.url); q = dict(urllib.parse.parse_qsl(u.query))
        if not q.get('filter', '').startswith('title.search:"'): self.asked.append(urllib.parse.unquote(u.path) + (f"?{q['filter']}&{q.get('sort')}&{q.get('page', 1)}" if 'filter' in q else ''))
        other = q.get('filter', '').startswith('title.search:"')  # (other editions, many titles at once)
        assert (other or set(q['select'].split(',')) - {'abstract_inverted_index'} == SELECT) and 'referer' not in route.request.headers, q
        if self.no: return self.give(route, {'error': 'no'}, self.no, **{'X-RateLimit-Remaining': '0', 'X-RateLimit-Reset': '7200'})
        if 'filter' not in q:
            doi = urllib.parse.unquote(u.path).split('doi:')[1]; it = next((w for w in BY.values() if (w['doi'] or '').endswith('/' + doi)), None)
            return self.give(route, it or {'error': 'none'}, 200 if it else 404)
        kind, what = q['filter'].split(':', 1)
        if other:
            names = [x.strip('"') for x in what.split(',cited_by_count')[0].split('|')]; self.looked.append(names)
            return self.give(route, {'meta': {'count': 0}, 'results': [w for w in [*BY.values(), *EDITIONS] if plain(w['display_name']) in names]})
        if kind == 'doi': return self.give(route, {'meta': {'count': 0}, 'results': [w for w in BY.values() if (w['doi'] or '').removeprefix('https://doi.org/') in what.split('|')]})
        if kind == 'title.search': found = [w for w in BY.values() if w['display_name'].lower().replace(',', '') == what.lower()]
        elif kind == 'openalex': found = [BY[x] for x in what.split('|') if x in BY]
        else: found = list({w['id']: w for x in what.split('|') for w in {'cited_by': CITES, 'cites': CITED}[kind].get(x, [])}.values())
        found = sorted(found, key=(lambda w: -w['cited_by_count']) if 'cited' in q['sort'] else (lambda w: (-w['publication_year'], -w['cited_by_count']))); n, each = int(q.get('page', 1)), int(q['per-page'])
        self.give(route, {'meta': {'count': len(found)}, 'results': found[(n - 1) * each:n * each]})
    def other(self, route):
        self.semantic.append(route.request.url)
        if self.theirs is None or '/references' not in route.request.url: return self.give(route, {'error': 'none'}, 404)
        self.give(route, {'data': [{'citedPaper': {'paperId': str(k), 'title': t, 'year': 2012, 'authors': []}} for k, t in enumerate(self.theirs)]})
    def registry(self, route):
        body = recorded(route.request.url); doi = re.search(r'10\.5555/(?:(?:new|old|own)\.\d+|again)', urllib.parse.unquote(route.request.url))
        if not body and doi and 'crossref' in route.request.url: body = json.dumps({'type': 'article-journal', 'title': next(w['display_name'] for w in BY.values() if (w['doi'] or '').endswith(doi[0])), 'DOI': doi[0], 'volume': '7', 'issued': {'date-parts': [[next(w['publication_year'] for w in BY.values() if (w['doi'] or '').endswith(doi[0]))]]}, 'author': [{'family': 'Registered', 'given': 'R.'}]})
        route.fulfill(status=200 if body else 404, headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body=body or '{}')

