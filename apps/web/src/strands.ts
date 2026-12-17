// The strands (갈래) of a field: the papers two steps out from one, parted into lines of work that run through the years, each with a
// name in words; and which few of them to show. Nothing is asked here: it works on what OpenAlex gave (related.ts: wide), and runs in a
// worker (strands.worker.ts), as it takes a second. Tried on six papers of six fields before it was written: .claude/tasks/46.
//
// How: papers are alike by their links (references in common, cited together, citing each other) and by what they say of themselves
// (title and keywords, with the short forms each field explains in its own abstracts: "ConvNets" = convolutional neural networks). Parted
// so that what papers of the same years have in common anyway doesn't count (else one gets periods, not strands); twelve times, a little
// differently each, keeping what comes out together in most; then each asked once more whether its words and its links agree. What makes
// the strands is strandsOf() alone, so something better can take its place.
import { runs, words } from './groups'
import type { Work } from './related'

export type Strand = { name: string | null; ids: string[] }
export type Field = { shown: string[]; strands: Strand[]; /** among those shown, the line of each strand and where strands meet: [older, newer] */ trunk: [string, string][] }

type Paper = Work & { abstract?: string }
const letters = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')
const familyOf = (w: Work) => letters((w.authors[0] ?? '').split(/\s+/).at(-1) ?? '')
type Data = { works: Paper[]; out: Map<string, Set<string>>; refs: Map<string, string[]>; centre: string }

/** The same paper once (a preprint beside its conference edition; a title too short to tell by, by its first author too) */
function joined(all: Paper[], centre: string): Data {
  const by = new Map<string, Paper>(), alias = new Map<string, string>()
  for (const w of [...all].sort((a, b) => b.cited - a.cited)) {
    const l = letters(w.title)
    if (!l) continue
    const k = l.length > 11 ? l : l + familyOf(w), had = by.get(k)
    if (had) { alias.set(w.id, had.id); had.refs = [...new Set([...(had.refs ?? []), ...(w.refs ?? [])])]; had.abstract ||= w.abstract }
    else by.set(k, { ...w, refs: [...(w.refs ?? [])] })
  }
  const works = [...by.values()], ids = new Set(works.map((w) => w.id)), to = (r: number) => alias.get(`W${r}`) ?? `W${r}`
  return { centre: alias.get(centre) ?? centre, works, out: new Map(works.map((w) => [w.id, new Set((w.refs ?? []).map(to).filter((r) => ids.has(r) && r !== w.id))])), refs: new Map(works.map((w) => [w.id, (w.refs ?? []).map(to)])) }
}

// ---- which to show: linked with many of these, for what their age lets them be; surveys half; a year that has many already gives way
function choose({ centre, works, out }: Data, n: number): Paper[] {
  const into = new Map(works.map((w) => [w.id, 0]))
  for (const s of out.values()) for (const r of s) into.set(r, into.get(r)! + 1)
  const near = new Set([centre, ...out.get(centre)!])
  for (const [a, s] of out) if (s.has(centre)) near.add(a)
  const years = works.map((w) => w.year ?? 0)
  const score = new Map(works.map((w) => {
    const younger = years.filter((y) => y >= (w.year ?? 0)).length, older = works.length - younger
    return [w.id, (into.get(w.id)! / Math.sqrt(younger + 15) + 0.6 * out.get(w.id)!.size / Math.sqrt(older + 15)) * (near.has(w.id) ? 1 : 0.85) * (/\b(survey|review|overview|tutorial|handbook|introduction|guide)\b/i.test(w.title) ? 0.5 : 1)]
  }))
  const best = [works.find((w) => w.id === centre)!].filter(Boolean), per = new Map<number, number>(), left = new Set(works.filter((w) => w.id !== centre && w.year))
  while (best.length < n && left.size) {
    let top: Paper | null = null, s = -1
    for (const w of left) { const y = w.year!, crowd = (per.get(y) ?? 0) + 0.4 * ((per.get(y - 1) ?? 0) + (per.get(y + 1) ?? 0)), x = score.get(w.id)! / (1 + 0.14 * crowd); if (x > s) { s = x; top = w } }
    best.push(top!); left.delete(top!); per.set(top!.year!, (per.get(top!.year!) ?? 0) + 1)
  }
  return best
}

// ---- alike: by links
type Sims = Map<string, Map<string, number>>
type Vec = Map<string, number>
const lengthOf = (v: Vec) => Math.sqrt([...v.values()].reduce((s, x) => s + x * x, 0)) || 1
const dot = (a: Vec, b: Vec) => { let s = 0; const [x, y] = a.size < b.size ? [a, b] : [b, a]; for (const [k, v] of x) s += v * (y.get(k) ?? 0); return s }
function linked({ works, refs, out }: Data): Sims {
  const df = new Map<string, number>()
  for (const r of refs.values()) for (const x of new Set(r)) df.set(x, (df.get(x) ?? 0) + 1)
  const N = works.length, idf = (x: string) => Math.log((N + 1) / (df.get(x)! + 0.5)), citedBy = new Map(works.map((w) => [w.id, new Map<string, number>()]))
  for (const [a, s] of out) for (const r of s) citedBy.get(r)!.set(a, 1 / Math.sqrt(Math.max(5, s.size)))
  const rv = new Map(works.map((w) => [w.id, new Map([...new Set(refs.get(w.id))].filter((x) => df.get(x)! > 1).map((x) => [x, idf(x)]))]))
  const lr = new Map([...rv].map(([k, v]) => [k, lengthOf(v) + 1])), lc = new Map([...citedBy].map(([k, v]) => [k, lengthOf(v) + 0.3]))
  const sim: Sims = new Map(works.map((w) => [w.id, new Map()]))
  for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) {
    const a = works[i]!.id, b = works[j]!.id, c = out.get(a)!.has(b) || out.get(b)!.has(a)
    const s = dot(rv.get(a)!, rv.get(b)!) / (lr.get(a)! * lr.get(b)!) + 1.2 * dot(citedBy.get(a)!, citedBy.get(b)!) / (lc.get(a)! * lc.get(b)!) + (c ? 0.12 : 0)
    if (s > 0.02) { sim.get(a)!.set(b, s); sim.get(b)!.set(a, s) }
  }
  return sim
}

// ---- alike: by what they say of themselves
const STOP = new Set('a an and are as at based be been both but by can do does for from further has have here how however in into is it its more most much new not novel of on one only or our over paper propose proposed present results show shows such than that the their them then these they this those three through to toward towards two using used use via was we well were what when which while who will with within without approach method methods model models study work works data large high first second between also during other many some each all under after about across per non et al'.split(' '))
const stem = (w: string) => { w = w.toLowerCase(); return w.length > 4 ? w.replace(/(ations?|ational|ing|ings|ies|ers?|ed|es|s|al|ally|ly|ive|ment|ments)$/, '') : w }
const tokens = (s: string) => s.normalize('NFKD').replace(/[^\p{L}\p{N}\s-]/gu, ' ').split(/[\s-]+/).filter((w) => w.length > 1 && !STOP.has(w.toLowerCase()) && !/^\d/.test(w))
/** The short forms the papers explain themselves, "convolutional neural networks (ConvNets)": what they stand for */
function shorts(works: Paper[]) {
  const votes = new Map<string, Map<string, number>>()
  for (const w of works) for (const m of `${w.title}. ${w.abstract ?? ''}`.matchAll(/((?:\p{L}[\p{L}-]*\s+){1,6}\p{L}[\p{L}-]*)\s*\(([A-Za-z][A-Za-z-]{1,11})\)/gu)) {
    const ab = m[2]!.replace(/s$/, ''), caps = ab.match(/[A-Z][a-z]*/g) ?? []
    if (caps.length < 2) continue
    const all = m[1]!.split(/[\s-]+/)
    for (let n = 1; n <= Math.min(6, all.length); n++) {
      const some = all.slice(-n), starts = (word: string, c: string) => word.toLowerCase().startsWith(c.toLowerCase())
      let i = 0
      const spelt = (caps.length === n && caps.every((c, j) => starts(some[j]!, c))) || (caps.length < n && starts(some[0]!, caps[0]!) && caps.slice(1).every((c) => { while (++i < n) if (starts(some[i]!, c)) return true; return false }) && i === n - 1)
      if (spelt) { const v = votes.get(ab.toLowerCase()) ?? new Map<string, number>(), k = some.map((x) => x.toLowerCase()).join(' '); v.set(k, (v.get(k) ?? 0) + 1); votes.set(ab.toLowerCase(), v); break }
    }
  }
  return new Map([...votes].map(([k, v]) => [k, [...v].sort((a, b) => b[1] - a[1])[0]![0]]))
}
function said(works: Paper[], short: Map<string, string>, title: number, keywords: number): Map<string, Vec> {
  const open = (s: string) => tokens(s).flatMap((t) => { const f = short.get(t.toLowerCase()) ?? short.get(t.toLowerCase().replace(/s$/, '')); return f ? tokens(f) : [t] }).map(stem)
  const raw = new Map(works.map((w) => {
    const m: Vec = new Map(), add = (s: string, v: number) => { const c = new Map<string, number>(); for (const t of open(s)) c.set(t, (c.get(t) ?? 0) + 1); for (const [t, n] of c) m.set(t, (m.get(t) ?? 0) + v * (1 + Math.log(n))) }
    add(w.title, title); if (keywords) add((w.keywords ?? []).join(' . '), keywords)
    return [w.id, m]
  }))
  const df = new Map<string, number>()
  for (const m of raw.values()) for (const t of m.keys()) df.set(t, (df.get(t) ?? 0) + 1)
  return new Map([...raw].map(([id, m]) => {
    const v: Vec = new Map([...m].filter(([t]) => df.get(t)! > 1 && df.get(t)! < works.length * 0.6).map(([t, x]) => [t, x * Math.log(works.length / df.get(t)!)])), l = lengthOf(v)
    for (const [t, x] of v) v.set(t, x / l)
    return [id, v]
  }))
}

// ---- parted, against what papers so many years apart have in common anyway
function parted(d: Data, sim: Sims, gamma: number, k = 12): Map<string, number> {
  const ids = d.works.map((w) => w.id), N = ids.length, ix = new Map(ids.map((x, i) => [x, i])), yr = d.works.map((w) => w.year ?? 2000), A = Array.from({ length: N }, () => new Float64Array(N))
  for (const [a, v] of sim) for (const [b, s] of [...v].sort((x, y) => y[1] - x[1]).slice(0, k)) { const i = ix.get(a)!, j = ix.get(b)!; A[i]![j] = A[j]![i] = s }
  const deg = A.map((r) => r.reduce((s, x) => s + x, 0)), bin = (g: number) => (g < 2 ? g : g < 4 ? 2 : g < 7 ? 3 : g < 12 ? 4 : 5), num = new Float64Array(6), den = new Float64Array(6)
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) if (i !== j) { const b = bin(Math.abs(yr[i]! - yr[j]!)); num[b] = num[b]! + A[i]![j]!; den[b] = den[b]! + deg[i]! * deg[j]! }
  const f = [...num].map((x, b) => (den[b] ? x / den[b]! : 0))
  let B = A.map((r, i) => r.map((x, j) => (i === j ? 0 : x - gamma * deg[i]! * deg[j]! * f[bin(Math.abs(yr[i]! - yr[j]!))]!)))
  let of = ids.map((_, i) => i), n = N
  for (;;) {
    const com = Array.from({ length: n }, (_, i) => i)
    let moved = false
    for (let pass = 0; pass < 40; pass++) {
      let any = false
      for (let i = 0; i < n; i++) {
        const to = new Map<number, number>()
        for (let j = 0; j < n; j++) if (j !== i) to.set(com[j]!, (to.get(com[j]!) ?? 0) + B[i]![j]!)
        let best = com[i]!, g = to.get(com[i]!) ?? 0
        for (const [c, x] of to) if (x > g + 1e-9) { g = x; best = c }
        if (best !== com[i]) { com[i] = best; any = moved = true }
      }
      if (!any) break
    }
    if (!moved) break
    const name = new Map<number, number>()
    for (const c of com) if (!name.has(c)) name.set(c, name.size)
    of = of.map((x) => name.get(com[x]!)!)
    const m = name.size, C = Array.from({ length: m }, () => new Float64Array(m))
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { const r = C[name.get(com[i]!)!]!, c = name.get(com[j]!)!; r[c] = r[c]! + B[i]![j]! }
    for (let i = 0; i < m; i++) C[i]![i] = 0
    B = C; n = m
  }
  return new Map(ids.map((x, i) => [x, of[i]!]))
}
const sets = (of: Map<string, number>, ids: string[]) => { const m = new Map<number, string[]>(); for (const i of ids) m.set(of.get(i)!, [...(m.get(of.get(i)!) ?? []), i]); return [...m.values()].sort((a, b) => b.length - a.length) }

/** Each asked once more: of the strand it's linked with, or the one it says it is? Both as shares over the strands */
function again(d: Data, of: Map<string, number>, link: Sims, text: Map<string, Vec>, lam: number) {
  const big = sets(of, d.works.map((w) => w.id)).filter((s) => s.length >= 8), out = new Map(of)
  const cen = big.map((s) => { const m: Vec = new Map(); for (const i of s) for (const [t, x] of text.get(i)!) m.set(t, (m.get(t) ?? 0) + x); return m }), mid: Vec = new Map()
  for (const c of cen) { const n = lengthOf(c); for (const [t, x] of c) mid.set(t, (mid.get(t) ?? 0) + x / n / cen.length) }
  const own = cen.map((c) => { const n = lengthOf(c), m: Vec = new Map(); for (const [t, x] of c) { const v = x / n - (mid.get(t) ?? 0); if (v > 0) m.set(t, v) } const k = lengthOf(m); for (const [t, x] of m) m.set(t, x / k); return m })
  const share = (v: number[]) => { const p = v.map((x) => Math.max(0, x) ** 2), s = p.reduce((a, b) => a + b, 0) || 1; return p.map((x) => x / s) }
  for (const w of d.works) {
    const L = share(big.map((s) => { let a = 0; for (const i of s) if (i !== w.id) a += link.get(w.id)!.get(i) ?? 0; return a / Math.sqrt(s.length) })), T = share(own.map((c) => dot(text.get(w.id)!, c)))
    const S = L.map((x, k) => x + lam * T[k]!), k = S.indexOf(Math.max(...S)), was = big.findIndex((s) => s.includes(w.id))
    if (k >= 0 && was !== k && (was < 0 || S[k]! > S[was]! * 1.1)) out.set(w.id, of.get(big[k]![0]!)!)
  }
  return out
}

/** The strands of all that's known: parted twelve ways, kept what agrees */
export function strandsOf(d: Data): { of: Map<string, number>; link: Sims; sim: Sims } {
  const ids = d.works.map((w) => w.id), N = ids.length, co = Array.from({ length: N }, () => new Float64Array(N)), short = shorts(d.works), text = said(d.works, short, 1, 1), plain = said(d.works, short, 4, 2), link = linked(d)
  let runs = 0, middle: Sims = link
  for (const beta of [0.7, 1, 1.4]) {
    const sim: Sims = new Map([...link].map(([a, v]) => [a, new Map(v)]))
    for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) { const a = ids[i]!, b = ids[j]!, s = (link.get(a)!.get(b) ?? 0) + beta * dot(plain.get(a)!, plain.get(b)!); if (s > 0.03) { sim.get(a)!.set(b, s); sim.get(b)!.set(a, s) } }
    if (beta === 1) middle = sim
    for (const g of [0.65, 0.8, 1, 1.2]) { const of = again(d, parted(d, sim, g), link, text, 0.8); runs++; for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) if (of.get(ids[i]!) === of.get(ids[j]!)) { co[i]![j]!++; co[j]![i]!++ } }
  }
  // (the two most often together made one, till none are together half the time)
  const S = co.map((r) => Float64Array.from(r, (x) => x / runs)), group = ids.map((_, i) => [i]), alive = ids.map((_, i) => i)
  for (;;) {
    let b: [number, number, number] = [0.5, -1, -1]
    for (let x = 0; x < alive.length; x++) for (let y = x + 1; y < alive.length; y++) { const i = alive[x]!, j = alive[y]!, s = S[i]![j]! / (group[i]!.length * group[j]!.length); if (s > b[0] + 1e-9) b = [s, i, j] }
    if (b[1] < 0) break
    const [, i, j] = b
    group[i] = [...group[i]!, ...group[j]!]
    for (const k of alive) if (k !== i && k !== j) { S[i]![k]! += S[j]![k]!; S[k]![i] = S[i]![k]! }
    alive.splice(alive.indexOf(j), 1)
  }
  const of = new Map<string, number>()
  alive.forEach((i, k) => group[i]!.forEach((x) => of.set(ids[x]!, k)))
  return { of: again(d, of, link, text, 0.8), link, sim: middle }
}

// ---- names: what the strand says of itself (all known of it, not only those shown) and the others don't; a subject rather than a thing
function named(d: Data, shown: string[][], of: Map<string, number>, into: Map<string, number>): (string | null)[] {
  const tags = new Map(d.works.map((w) => {
    const all = new Map<string, { name: string; v: number }>()
    for (const [list, v] of [[w.keywords ?? [], 1], [runs(w.title), 1], [(w.topics ?? []).slice(0, 1).map((t) => t.name), 0.5]] as const) for (const x of list) {
      const k = words(x).join(' ')
      if (k && x.length < 40 && !/\d/.test(x)) all.set(k, { name: x.replace(/\s*\(.*?\)\s*/g, ' ').trim(), v: Math.max(v, all.get(k)?.v ?? 0) })
    }
    return [w.id, all]
  }))
  const text = new Map(d.works.map((w) => [w.id, ` ${words(w.title).join(' ')} | ${(w.keywords ?? []).map((k) => words(k).join(' ')).join(' | ')} `])), has = (i: string, k: string) => text.get(i)!.includes(` ${k} `)
  const at = new Map(d.works.map((w) => [w.id, w]))
  const main = (s: string[]) => { const m = new Map<number, number>(); for (const i of s) m.set(of.get(i)!, (m.get(of.get(i)!) ?? 0) + 1); return [...m].sort((a, b) => b[1] - a[1])[0]![0] }
  const lists = shown.map((s) => {
    const all = d.works.filter((w) => s.includes(w.id) || of.get(w.id) === main(s)), rest = d.works.filter((w) => !all.includes(w)), cand = new Map<string, { name: string; v: number; n: number }>()
    for (const w of all) for (const [k, t] of tags.get(w.id)!) { const e = cand.get(k) ?? { name: t.name, v: t.v, n: 0 }; e.n++; e.v = Math.max(e.v, t.v); cand.set(k, e) }
    const share = (ws: Work[], k: string, wt: (w: Work) => number) => { let a = 0, b = 0; for (const w of ws) { const m = wt(w); b += m; if (has(w.id, k)) a += m } return a / (b || 1) }
    const others = shown.filter((x) => x !== s)
    const ranked = [...cand].filter(([, e]) => e.n > 1 || s.length < 4).map(([k, e]) => {
      const mine = share(all, k, (w) => (s.includes(w.id) ? 3 : 1) * (1 + Math.log(1 + (into.get(w.id) ?? 0)))), here = share(s.map((i) => at.get(i)!), k, () => 1), out = share(rest, k, () => 1)
      const next = Math.max(0, ...others.map((x) => x.filter((i) => has(i, k)).length / x.length)), c = 0.5 * mine + 0.5 * here
      // (what another strand says as much is no name for one; two words over one, none with a lone letter, a thing's name less)
      const score = c ** 1.2 * Math.log((c + 0.03) / (Math.max(out, 0.3 * next) + 0.03)) * e.v * (k.includes(' ') ? 1.45 : 1) * (/(^| )\p{L}( |$)/u.test(k) ? 0 : 1) * (/^\p{Lu}\p{Ll}*\p{Lu}/u.test(e.name) && !k.includes(' ') ? 0.6 : 1)
      return { name: e.name, k, here, score }
    }).sort((a, b) => b.score - a.score)
    // (cut short, "binary black": the longer, where nearly all that say the one say the other)
    for (const r of ranked.slice(0, 12)) { const l = ranked.find((x) => x !== r && ` ${x.k} `.includes(` ${r.k} `) && x.k.split(' ').length === r.k.split(' ').length + 1 && x.here >= 0.75 * r.here && x.name.length <= 32); if (l) l.score = Math.max(l.score, r.score + 1e-6) }
    return { s, ranked: ranked.sort((a, b) => b.score - a.score) }
  })
  const used: string[] = [], clash = (k: string) => { const a = new Set(k.split(' ')); return used.some((u) => { const b = new Set(u.split(' ')); return [...a].filter((x) => b.has(x)).length === Math.min(a.size, b.size) }) }, names = new Map<string[], string | null>()
  for (const { s, ranked } of [...lists].sort((a, b) => (b.ranked[0]?.score ?? 0) - (a.ranked[0]?.score ?? 0))) { const pick = ranked.find((r) => r.here >= 0.2 && r.score > 0 && !clash(r.k)); if (pick) used.push(pick.k); names.set(s, pick ? pick.name.charAt(0).toUpperCase() + pick.name.slice(1) : null) }
  return lists.map(({ s }) => names.get(s) ?? null)
}

/** The field round a paper: `works`, all known of it (two steps out); `n` shown */
export function fieldOf(all: Paper[], centre: string, n: number): Field {
  const d = joined(all, centre), best = choose(d, n), ids = best.map((w) => w.id), { of, sim } = strandsOf(d), into = new Map<string, number>()
  for (const s of d.out.values()) for (const r of s) into.set(r, (into.get(r) ?? 0) + 1)
  // (shown, a strand of one or two goes to the one it's most like, where many more known aren't of it too; else Others)
  const whole = new Map<number, number>()
  for (const v of of.values()) whole.set(v, (whole.get(v) ?? 0) + 1)
  let groups = sets(of, ids)
  const between = (a: string[], b: string[]) => { let s = 0; for (const x of a) for (const y of b) s += sim.get(x)!.get(y) ?? 0; return s / (a.length * b.length) }
  const big = groups.filter((s) => s.length > 2 || (s.length === 2 && whole.get(of.get(s[0]!)!)! >= 12)), others: string[] = []
  const low = big.length ? 0.35 * big.reduce((s, x) => s + between(x, x) * x.length / Math.max(1, x.length - 1), 0) / big.length : 0
  for (const s of groups.filter((g) => !big.includes(g))) for (const i of s) { const t = [...big].sort((a, b) => between([i], b) - between([i], a))[0]; if (t && between([i], t) > low) t.push(i); else others.push(i) }
  groups = big
  while (groups.length > 7) { let m: [number, number, number] = [-1, 0, 0]; for (let i = 0; i < groups.length; i++) for (let j = i + 1; j < groups.length; j++) { const s = between(groups[i]!, groups[j]!); if (s > m[0]) m = [s, i, j] } groups[m[1]]!.push(...groups[m[2]]!); groups.splice(m[2], 1) }
  const names = named(d, groups, of, into)
  const strands: Strand[] = [...groups.map((ids, k) => ({ name: names[k] ?? null, ids })), ...(others.length ? [{ name: null, ids: others }] : [])]
  // the trunk: in each strand, each paper's one strongest older one there (most cited of those it cites); and, between two strands, the one link that ties them most
  const at = new Map(d.works.map((w) => [w.id, w])), lane = new Map(strands.flatMap((s, k) => s.ids.map((i) => [i, k] as const))), trunk: [string, string][] = []
  for (const i of ids) {
    const older = [...d.out.get(i)!].filter((r) => lane.get(r) === lane.get(i) && lane.has(r))
    const up = older.sort((a, b) => (into.get(b) ?? 0) - (into.get(a) ?? 0))[0]
    if (up) trunk.push([up, i])
  }
  const across = new Map<string, [string, string, number]>()
  for (const i of ids) for (const r of d.out.get(i)!) {
    if (!lane.has(r) || lane.get(r) === lane.get(i)) continue
    const key = [lane.get(r), lane.get(i)].sort().join(' '), w = (into.get(r) ?? 0) + (into.get(i) ?? 0)
    if (w > (across.get(key)?.[2] ?? -1)) across.set(key, [r, i, w])
  }
  for (const [a, b] of across.values()) trunk.push([a, b])
  void at
  return { shown: ids, strands, trunk }
}
