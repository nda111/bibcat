// What makes the groups of the "By topic" view: papers in, named groups out. By itself, so something better can take its place without
// the view knowing: groupsOf() is all that's used of it.
import type { Work } from './related'

/** A group, under a name in words; `name` null: those of no group with a name of its own */
export type Group = { name: string | null; ids: string[] }

const STOP = new Set('a an and are as at based be by for from in into is it its model models method methods new novel of on or study the their this to toward towards using via we with within without approach approaches analysis system systems results review introduction theory application applications data learning deep neural network networks algorithm algorithms paper technique techniques research advanced science computational'.split(' '))
export const words = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}\s-]/gu, ' ').split(/[\s-]+/).map((w) => (w.length > 4 && w.endsWith('s') && !w.endsWith('ss') ? w.slice(0, -1) : w)).filter((w) => w.length > 2 && !STOP.has(w))

/** Two and three words running in a title, none of them a small one ("genome editing", "gravitational wave transient") */
export const runs = (title: string) => {
  const out: string[] = []
  for (const part of title.split(/[:;,.?!()"“”]|\s[-–—]\s/)) {
    const all = part.trim().split(/\s+/)
    for (let n = 2; n <= 3; n++) for (let i = 0; i + n <= all.length; i++) { const some = all.slice(i, i + n); if (some.every((w) => words(w).length)) out.push(some.map((w) => (/^[A-Z][a-z-]+$/.test(w) ? w.toLowerCase() : w)).join(' ')) }
  }
  return out
}

type Vector = Map<string, number>
const length = (v: Vector) => Math.sqrt([...v.values()].reduce((s, x) => s + x * x, 0)) || 1
const cos = (a: Vector, b: Vector) => { let s = 0; const [x, y] = a.size < b.size ? [a, b] : [b, a]; for (const [k, v] of x) s += v * (y.get(k) ?? 0); return s / (length(a) * length(b)) }
/** Weighed by how few of all around have it */
const weighed = (of: string[][]) => { const n = new Map<string, number>(); for (const list of of) for (const x of new Set(list)) n.set(x, (n.get(x) ?? 0) + 1); return (x: string) => Math.log((of.length + 1) / ((n.get(x) ?? 0) + 0.5)) }

/** The papers in a few groups (at most `most`), each under what sets it apart. `around`: all that was found, to tell the common from the telling */
export function groupsOf(works: Work[], around: Work[] = works, most = 5): Group[] {
  const all = [...new Map([...works, ...around].map((w) => [w.id, w])).values()]
  const refs = (w: Work) => [...(w.refs ?? []).map(String), w.id.slice(1)], topics = (w: Work) => (w.topics ?? []).map((x) => x.id), said = (w: Work) => words(`${w.title} ${(w.keywords ?? []).join(' ')}`)
  const [wr, wt, ws] = [refs, topics, said].map((f) => weighed(all.map(f))) as [(x: string) => number, (x: string) => number, (x: string) => number]
  const v = new Map(works.map((w) => [w.id, {
    refs: new Map(refs(w).map((x) => [x, wr(x)])) as Vector,
    topics: new Map(topics(w).map((x, k) => [x, wt(x) * [1, 0.7, 0.5][k]!])) as Vector, // (the first is what it's mostly about)
    said: new Map(said(w).map((x) => [x, ws(x)])) as Vector,
  }]))
  const alike = (a: Work, b: Work) => { const x = v.get(a.id)!, y = v.get(b.id)!; return 0.9 * cos(x.refs, y.refs) + 1 * cos(x.topics, y.topics) + 0.8 * cos(x.said, y.said) }
  const sim = new Map(works.map((a) => [a.id, new Map(works.map((b) => [b.id, a === b ? 1 : alike(a, b)]))]))
  const between = (a: Work[], b: Work[]) => a.reduce((s, x) => s + b.reduce((t, y) => t + sim.get(x.id)!.get(y.id)!, 0), 0) / (a.length * b.length)
  // (the two nearest made one, again and again; a little against one that swallows all)
  let sets = works.map((w) => [w])
  const big = Math.max(3, Math.ceil(works.length * 0.5))
  for (;;) {
    let best: [number, number, number] | null = null
    for (let i = 0; i < sets.length; i++) for (let j = i + 1; j < sets.length; j++) {
      const size = sets[i]!.length + sets[j]!.length
      if (size > big) continue
      const s = between(sets[i]!, sets[j]!)
      if (!best || s > best[0]) best = [s, i, j]
    }
    const groups = sets.filter((s) => s.length > 1).length
    if (!best || best[0] < (groups > most || sets.length > most + 3 ? 0.22 : 0.42)) break
    sets = sets.flatMap((s, k) => (k === best![1] ? [[...s, ...sets[best![2]]!]] : k === best![2] ? [] : [s]))
  }
  sets.sort((a, b) => b.length - a.length)
  // a name: what most of the group says of itself and few of the others do. A paper's keywords, and runs of words in its title; of its
  // topics only the first (the others are often beside the point: "CAR-T cell therapy" of papers on genome editing)
  const tags = (w: Work) => [...(w.keywords ?? []).map((name) => ({ name, less: 0 })), ...runs(w.title).map((name) => ({ name, less: 0.08 })), ...(w.topics ?? []).slice(0, 1).map((x) => ({ name: x.name, less: 0.15 }))]
    .map((x) => ({ ...x, name: x.name.replace(/\s*\(.*?\)\s*/g, ' ').trim(), key: words(x.name).join(' ') })).filter((x) => x.key && x.name.length <= 44)
  const has = new Map(works.map((w) => [w.id, { text: ` ${words(`${w.title}`).join(' ')} | ${[...(w.keywords ?? []), w.topics?.[0]?.name ?? ''].map((k) => words(k).join(' ')).join(' | ')} `, said: new Set(words(`${w.title} ${(w.keywords ?? []).join(' ')}`)) }]))
  // (says it, word after word; or only all its words, here and there)
  const is = (o: Work, key: string) => { const h = has.get(o.id)!; return h.text.includes(` ${key} `) ? 1 : key.includes(' ') && key.split(' ').every((k) => h.said.has(k)) ? 0.7 : 0 }
  const shown: string[] = [], out: Group[] = [], rest: Work[] = []
  for (const set of sets) {
    const others = works.filter((w) => !set.includes(w)), found = new Map<string, { name: string; score: number; n: number }>()
    if (set.length > 1 && out.length < most) for (const w of set) for (const x of tags(w)) {
      const inside = set.reduce((s, o) => s + is(o, x.key), 0) / set.length, outside = others.length ? others.reduce((s, o) => s + is(o, x.key), 0) / others.length : 0
      // (of a group that's most of them, what it says is said by the rest too, now and then; two words tell more than one)
      const score = inside - outside - x.less + (x.key.includes(' ') ? 0.12 : 0) - (x.name.length > 30 ? 0.08 : 0) - (/\d/.test(x.name) ? 0.15 : 0), had = found.get(x.key)
      if (inside * set.length >= 1.7 && inside >= (set.length > 5 ? 0.33 : 0.45) && inside > outside * 1.6 && score > 0.25 && !shown.some((k) => k === x.key)) found.set(x.key, { name: had && had.score >= score ? had.name : x.name, score: Math.max(score, had?.score ?? 0), n: (had?.n ?? 0) + 1 })
    }
    const name = [...found.entries()].sort((a, b) => b[1].score - a[1].score || b[1].n - a[1].n || a[1].name.length - b[1].name.length)[0]
    // (much the same by another name, "genome editing" and "genome engineering": one group, under the bigger one's)
    const twin = name && out.findIndex((g, k) => { const a = name[0].split(' '), b = shown[k]!.split(' '); return a.some((x) => b.includes(x)) && between(set, works.filter((w) => g.ids.includes(w.id))) > 0.3 })
    if (name && twin !== undefined && twin >= 0) out[twin]!.ids.push(...set.map((w) => w.id))
    else if (name) { shown.push(name[0]); out.push({ name: name[1].name[0]!.toUpperCase() + name[1].name.slice(1), ids: set.map((w) => w.id) }) } else rest.push(...set)
  }
  if (rest.length) out.push({ name: null, ids: rest.map((w) => w.id) })
  return out
}
