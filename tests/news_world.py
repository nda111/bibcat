"""A made-up world of papers for the "What's new" pictures (tests/news_pictures.py): invented titles, people, venues, years and numbers,
in four strands, citing each other; OpenAlex answered from it, nothing real anywhere. Never used for anything but pictures."""
import json, random, re, urllib.parse

rnd = random.Random(7)
FIRST = ['Ilse', 'Dev', 'Sun-hee', 'Oren', 'Mara', 'Tomas', 'Yuki', 'Ada', 'Kofi', 'Lena', 'Jae-won', 'Priya', 'Hugo', 'Noor', 'Iris', 'Bo']
LAST = ['Marrow', 'Kol', 'Park', 'Vale', 'Quill', 'Brandt', 'Saito', 'Fenn', 'Mensah', 'Holt', 'Choi', 'Rao', 'Lind', 'Haddad', 'Moss', 'Wren']
STRANDS = {
    'purr': ('Purring and vocal cues', ['Purring', 'Meow Pitch', 'Vocal Cues', 'Chirps and Trills', 'Purr Frequency', 'Feline Calls'], ['purring', 'vocal cue', 'meow']),
    'whisk': ('Whisker sensing', ['Whisker Touch', 'Whisker Fatigue', 'Counting Whiskers', 'Vibrissal Maps', 'Whisker Reach'], ['whisker sensing', 'vibrissae', 'touch']),
    'tail': ('Tails and posture', ['Tail Posture', 'Ear Angle', 'Slow Blinks', 'Arched Backs', 'Tail Flicks'], ['tail posture', 'body language', 'blink']),
    'nap': ('Sleep and naps', ['Sunbeam Naps', 'Loaf Position', 'Nap Timing', 'Box Sleeping', 'Dream Twitches'], ['napping', 'sleep', 'loaf']),
}
FORMS = ['{t} in Housecats', 'A Study of {t}', '{t} at Scale', 'Learning {t} from Video', 'On {t} and Hunger', '{t}: A Survey', 'Measuring {t} at Home', '{t} Across Breeds', 'Fast {t} Detection', 'Revisiting {t}']
VENUES = ['Journal of Feline Studies', 'Proceedings of the Cat Vision Conference', 'Transactions on Whisker Science', 'Purr Letters', 'Annals of Napping Research']
W = {}
def made(n, title, year, strand, cited, refs=(), doi=None):
    who = [f'{rnd.choice(FIRST)} {rnd.choice(LAST)}' for _ in range(rnd.randint(1, 4))]
    words = STRANDS[strand][2]
    W[f'W{n}'] = {'id': f'https://openalex.org/W{n}', 'doi': f'https://doi.org/{doi or f"10.5555/made.{n}"}', 'display_name': title, 'publication_year': year, 'type': 'article', 'cited_by_count': cited,
        'primary_location': {'landing_page_url': None, 'source': {'display_name': rnd.choice(VENUES), 'type': 'journal'}}, 'locations': [], 'authorships': [{'author': {'display_name': a}} for a in who],
        'topics': [{'id': f'https://openalex.org/T{strand}', 'display_name': STRANDS[strand][0], 'field': {'display_name': 'Veterinary Science'}}], 'keywords': [{'display_name': k} for k in words],
        'referenced_works': [f'https://openalex.org/W{r}' for r in refs],
        'abstract_inverted_index': {w: [i] for i, w in enumerate(f'We study {words[0]} and {words[1]} in {title.lower()} with {words[2]} across many cats'.split())}}
n = 10; byStrand = {k: [] for k in STRANDS}; TAKEN = set()
for year in range(2004, 2025):
    for s in STRANDS:
        for _ in range(rnd.choice((1, 1, 2))):
            t = rnd.choice(FORMS).format(t=rnd.choice(STRANDS[s][1]))
            while t in TAKEN: t = rnd.choice(FORMS).format(t=rnd.choice(STRANDS[s][1])) + ('' if rnd.random() < 0.7 else ' II')
            TAKEN.add(t); older = byStrand[s][-6:]
            refs = rnd.sample(older, min(len(older), rnd.randint(1, 3))) + ([rnd.choice(byStrand[o])] if (o := rnd.choice(list(STRANDS))) != s and byStrand[o] and rnd.random() < 0.3 else [])
            made(n, t, year, s, int(4000 * rnd.random() ** 2 / (1 + (year - 2004) / 6)) + 12, refs); byStrand[s].append(n); n += 1
CENTRE = 'W1'
older = [int(k[1:]) for k, w in W.items() if w['publication_year'] < 2017]; newer = [int(k[1:]) for k, w in W.items() if w['publication_year'] > 2017]
made(1, 'Purr Frequency as a Signal of Contentment', 2017, 'purr', 2861, rnd.sample(older, 30))
for k in rnd.sample(newer, min(len(newer), 45)): W[f'W{k}']['referenced_works'].append('https://openalex.org/W1')
made(2, 'Counting Whiskers at Scale', 2025, 'whisk', 64, rnd.sample(older + newer, 26), doi='10.48550/arxiv.2501.01234')
for k in rnd.sample(newer, 12): W[f'W{k}']['referenced_works'].append('https://openalex.org/W2') if W[f'W{k}']['publication_year'] >= 2025 else None
BIB = """@article{a, title={Purr Frequency as a Signal of Contentment}, author={Marrow, Ilse and Kol, Dev}, year={2017}, doi={10.5555/made.1}, journal={Journal of Feline Studies}}
@article{b, title={A Field Guide to Sunbeam Naps}, author={Wren, Iris}, year={2020}, journal={Annals of Napping Research}}"""

def cites(of): return [w for w in W.values() if f'https://openalex.org/{of}' in w['referenced_works']]
def answer(route, asked):
    u = urllib.parse.urlsplit(route.request.url); q = dict(urllib.parse.parse_qsl(u.query)); asked.append(route.request.url)
    give = lambda body, status=200: route.fulfill(status=status, headers={'access-control-allow-origin': '*', 'access-control-expose-headers': 'X-RateLimit-Remaining', 'X-RateLimit-Remaining': '900', 'content-type': 'application/json'}, body=json.dumps(body))
    if 'filter' not in q:
        doi = urllib.parse.unquote(u.path).split('doi:')[-1].lower(); it = next((w for w in W.values() if w['doi'].lower().endswith('/' + doi)), None); return give(it or {'error': 'none'}, 200 if it else 404)
    kind, what = q['filter'].split(':', 1)
    if kind == 'title.search': return give({'meta': {'count': 0}, 'results': []})
    if kind == 'openalex': found = [W[x] for x in what.split('|') if x in W]
    elif kind == 'doi': found = [w for w in W.values() if w['doi'].lower().removeprefix('https://doi.org/') in what.lower().split('|')]
    elif kind == 'cited_by': found = list({r: W[r.split('/')[-1]] for x in what.split('|') for r in W.get(x, {}).get('referenced_works', []) if r.split('/')[-1] in W}.values())
    else: found = list({w['id']: w for x in what.split('|') for w in cites(x)}.values())
    found.sort(key=(lambda w: -w['cited_by_count']) if 'cited' in q.get('sort', 'cited') else (lambda w: (-w['publication_year'], -w['cited_by_count'])))
    page, each = int(q.get('page', 1)), int(q.get('per-page', 25))
    give({'meta': {'count': len(found)}, 'results': found[(page - 1) * each:page * each]})
def route(ctx, asked, outside):
    """OpenAlex answered from the made-up world; anything else outside refused, and noted"""
    ctx.route(re.compile(r'https://api\.openalex\.org/.*'), lambda r: answer(r, asked))
    ctx.route(re.compile(r'^https?://(?!localhost|127\.0\.0\.1|api\.openalex\.org).*'), lambda r: (outside.append(r.request.url), r.abort()))
