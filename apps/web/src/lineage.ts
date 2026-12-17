// What's drawn of a paper's related works, worked out from what OpenAlex said (related.ts): which few of them matter most, what each stands
// on among them, and their places, by time. Nothing is asked here.
import type { Work } from './related'

const letters = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')

const numOf = (w: Work) => Number(w.id.slice(1))
/** Who cites whom among some: for each, those of them it cites (one may cite another of a later year: read as a preprint, before it came out; but not of many years later: another paper's record) */
export function citesAmong(works: Work[], centre?: { id: string; refs: ReadonlySet<string>; cites: ReadonlySet<string> }) {
  const at = new Map(works.map((w) => [numOf(w), w])), out = new Map<string, Set<string>>()
  for (const w of works) out.set(w.id, new Set((w.refs ?? []).flatMap((r) => { const to = at.get(r); return to && to !== w && (to.year ?? 0) <= (w.year ?? 9999) + 3 ? [to.id] : [] })))
  // (the paper in the middle: its lists say it, as they were put right)
  if (centre && out.has(centre.id)) {
    out.set(centre.id, new Set(works.filter((w) => centre.refs.has(w.id)).map((w) => w.id)))
    for (const w of works) if (centre.cites.has(w.id)) out.get(w.id)!.add(centre.id)
  }
  // (two that cite each other: the later one does)
  const years = new Map(works.map((w) => [w.id, w]))
  for (const [a, to] of out) for (const b of to) if (out.get(b)?.has(a)) { const [x, y] = [years.get(a)!, years.get(b)!]; if ((x.year ?? 0) <= (y.year ?? 0) && a !== centre?.id) to.delete(b); else out.get(b)!.delete(a) }
  return out
}

/** Those that matter most on either side of a paper, `n` in all: cited by others of what's around it, besides how often by everyone */
export function choose(centre: Work, refs: Work[], cites: Work[], n: number, /** more on either side, as asked (the time view's < and >) */ more = { past: 0, future: 0 }): { before: Work[]; after: Work[]; /** more there to show */ earlier: boolean; later: boolean } {
  const pool = [...refs, ...cites], into = new Map<number, number>(), older = new Set(refs.map(numOf))
  for (const w of pool) for (const r of w.refs ?? []) into.set(r, (into.get(r) ?? 0) + 1)
  const seen = new Set([letters(centre.title)])
  const rank = (list: Work[], more: (w: Work) => number) => {
    const most = Math.log(1 + Math.max(1, ...list.map((w) => w.cited))), near = Math.max(1, ...list.map((w) => into.get(numOf(w)) ?? 0)), other = Math.max(1, ...list.map(more))
    const score = new Map(list.map((w) => [w.id, Math.sqrt((into.get(numOf(w)) ?? 0) / near) + 0.5 * (Math.log(1 + w.cited) / most) + 0.6 * Math.sqrt(more(w) / other)]))
    // (some are there twice, as a preprint and as it came out, or on either side: once)
    return list.filter((w) => w.id !== centre.id && w.title).sort((a, b) => score.get(b.id)! - score.get(a.id)!).filter((w) => { const k = letters(w.title); return !seen.has(k) && !!seen.add(k) })
  }
  // (one that followed: also how much of what the paper itself stands on it stands on too)
  const before = rank(refs, () => 0), after = rank(cites, (w) => (w.refs ?? []).filter((r) => older.has(r)).length), half = Math.ceil(n / 2)
  const b = Math.min(before.length, Math.max(half, n - after.length)), a = Math.min(after.length, n - b), b2 = Math.min(before.length, b + more.past), a2 = Math.min(after.length, a + more.future)
  return { before: before.slice(0, b2), after: after.slice(0, a2), earlier: b2 < before.length, later: a2 < after.length }
}

/** Only the steps of the way: A cites B cites C, A's own line to C is left out (it's there as A is picked) */
export function steps(cites: Map<string, Set<string>>): [from: string, to: string][] {
  const reach = new Map<string, Set<string>>()
  const all = (id: string, seen: Set<string> = new Set()): Set<string> => {
    const had = reach.get(id)
    if (had) return had
    const out = new Set<string>()
    if (seen.has(id)) return out
    for (const b of cites.get(id) ?? []) { out.add(b); for (const c of all(b, new Set([...seen, id]))) out.add(c) }
    reach.set(id, out)
    return out
  }
  return [...cites].flatMap(([a, to]) => [...to].filter((b) => ![...to].some((c) => c !== b && all(c).has(b))).map((b): [string, string] => [a, b]))
}

/** Of some papers with none in the middle (a collection's): those tied to the most others, and how many are tied to none */
export function chooseAmong(works: Work[], n: number): { some: Work[]; tied: number } {
  const cites = citesAmong(works), ties = new Map(works.map((w) => [w.id, cites.get(w.id)!.size]))
  for (const to of cites.values()) for (const b of to) ties.set(b, ties.get(b)! + 1)
  const tied = works.filter((w) => ties.get(w.id)).sort((a, b) => ties.get(b.id)! - ties.get(a.id)! || b.cited - a.cited)
  return { some: tied.slice(0, n), tied: tied.length }
}

// ---------- places ----------
export type Box = { x: number; y: number; w: number; h: number }
export type Head = { key: string; text: string; /** how many are under it */ n?: number; x: number; y: number; w: number }
/** A strand's lane (the Field view): its name, where it is, and its colour's number */
export type Lane = { key: string; name: string | null; y: number; h: number; hue: number; n: number }
export type Layout = { boxes: Map<string, Box>; heads: Head[]; width: number; height: number; /** time goes down, not to the right */ down: boolean; lanes?: Lane[]; /** the lanes' names' room, at the left */ side?: number; /** the Field's: lines straight from one card to the other, under the cards */ field?: boolean; /** each card's lane */ laneOf?: Map<string, number>; /** the time view's window: how far along the columns it has slid */ shift?: number }
export const CARD = 66
const ROW = CARD + 14, TOP = 44

/** Its place in time: by year, and in a year by who stands on whom. */
function inTime(works: Work[], cites: Map<string, Set<string>>) {
  const depth = new Map<string, number>()
  const deep = (id: string, on: Set<string>): number => {
    if (depth.has(id)) return depth.get(id)!
    if (on.has(id)) return 0
    const d = Math.max(0, ...[...(cites.get(id) ?? [])].map((b) => deep(b, new Set([...on, id])) + 1))
    depth.set(id, d)
    return d
  }
  const year = (w: Work) => w.year ?? 9999
  return [...works].sort((a, b) => year(a) - year(b) || deep(a.id, new Set()) - deep(b.id, new Set()) || b.cited - a.cited)
}
/** Some in order, in at most `most` columns: years kept together where they can be, few to a column, none citing one it's beside */
function columns(works: Work[], most: number, cites: Map<string, Set<string>>): Work[][] {
  const n = works.length, memo = new Map<string, [number, number[]]>()
  const cost = (i: number, j: number) => {
    const some = works.slice(i, j); let c = some.length ** 2 * 0.35
    for (const a of some) for (const b of some) if (cites.get(a.id)?.has(b.id)) c += 0.8
    return c + (j < n && works[j]!.year === works[j - 1]!.year ? 1.6 : 0) + ((some.at(-1)!.year ?? 0) - (some[0]!.year ?? 0)) * 0.08
  }
  const best = (i: number, left: number): [number, number[]] => {
    if (i === n) return [0, []]
    if (left === 0) return [Infinity, []]
    const key = `${i} ${left}`, had = memo.get(key)
    if (had) return had
    let out: [number, number[]] = [Infinity, []]
    for (let j = i + 1; j <= n; j++) { const [c, cuts] = best(j, left - 1), all = c + cost(i, j); if (all < out[0]) out = [all, [j, ...cuts]] }
    memo.set(key, out)
    return out
  }
  let from = 0
  return best(0, most)[1].map((to) => { const some = works.slice(from, to); from = to; return some })
}
const span = (some: Work[]) => { const y = some.flatMap((w) => (w.year ? [w.year] : [])); return y.length ? (Math.min(...y) === Math.max(...y) ? `${y[0]}` : `${Math.min(...y)}–${Math.max(...y)}`) : '?' }

/** By time: from left to right, a column a year or a few, the paper in the middle in one of its own; where it's narrow, down the page */
export function byTime(works: Work[], cites: Map<string, Set<string>>, way: [string, string][], width: number, centre?: string): Layout {
  const order = inTime(works, cites), boxes = new Map<string, Box>(), heads: Head[] = []
  if (width < 720) {
    let y = 4, year: number | null | undefined
    for (const w of order) {
      if (w.year !== year) { heads.push({ key: `y${w.id}`, text: `${w.year ?? '?'}`, x: 0, y: y + 8, w: 40 }); year = w.year }
      boxes.set(w.id, { x: 78, y, w: width - 78, h: CARD }); y += ROW - 4
    }
    return { boxes, heads, width, height: y, down: true }
  }
  const at = order.findIndex((w) => w.id === centre), each = width >= 1290 ? 3 : 2, GAP = width >= 1000 ? 52 : 34
  const before = at < 0 ? [] : order.slice(0, at), after = at < 0 ? order : order.slice(at + 1)
  const cols = [...columns(before, after.length ? each : each * 2, cites), ...(at < 0 ? [] : [[order[at]!]]), ...columns(after, at < 0 ? each * 2 : before.length ? each : each * 2, cites)].filter((c) => c.length)
  const w = Math.min(250, (width - GAP * (cols.length - 1)) / cols.length), left = (width - (w * cols.length + GAP * (cols.length - 1))) / 2, tall = w < 185 ? 104 : w < 230 ? 86 : CARD /* (the narrower, the more lines a title takes) */, row$ = tall + 16, high = Math.max(...cols.map((c) => c.length)) * row$ - 16
  // (in a column, each near what it's joined to: a few sweeps to and fro)
  const row = new Map<string, number>(), near = new Map<string, string[]>()
  for (const [a, b] of way) { near.set(a, [...(near.get(a) ?? []), b]); near.set(b, [...(near.get(b) ?? []), a]) }
  const put = (c: Work[]) => c.forEach((x, k) => row.set(x.id, k - (c.length - 1) / 2))
  cols.forEach(put)
  for (let n = 0; n < 6; n++) for (const c of n % 2 ? [...cols].reverse() : cols) {
    const want = new Map(c.map((x) => { const to = (near.get(x.id) ?? []).filter((y) => !c.some((z) => z.id === y)); return [x.id, to.length ? to.reduce((s, y) => s + row.get(y)!, 0) / to.length : row.get(x.id)!] }))
    c.sort((a, b) => want.get(a.id)! - want.get(b.id)!)
    put(c)
  }
  cols.forEach((c, k) => {
    const x = left + k * (w + GAP), y = TOP + (high - (c.length * row$ - 16)) / 2
    heads.push({ key: `k${k - cols.findIndex((x) => x.some((y) => y.id === centre))}`, text: span(c), x, y: 0, w })
    c.forEach((one, i) => boxes.set(one.id, { x, y: y + i * row$, w, h: tall }))
  })
  return { boxes, heads, width, height: TOP + high + 12, down: false }
}

/** By topic: a group beside the other, each in order of time; where it's narrow, one under another */
export function byTopic(works: Work[], groups: { name: string | null; ids: string[] }[], width: number, others: string): Layout {
  const boxes = new Map<string, Box>(), heads: Head[] = [], year = new Map(works.map((w) => [w.id, w.year ?? 9999]))
  const sets = groups.map((g) => ({ text: g.name ?? others, key: `g${g.name ?? ''}`, ids: [...g.ids].sort((a, b) => year.get(a)! - year.get(b)!) })), HEAD = 48
  const GAP = 24, across = width < 720 ? 1 : Math.min(sets.length, Math.max(2, Math.floor((width + GAP) / (190 + GAP)))), w = across === 1 ? width : Math.min(290, (width - GAP * (across - 1)) / across), left = (width - (w * across + GAP * (across - 1))) / 2
  const side = across === 1 ? 30 : 0 // (one under another: room beside them for the lines of one that's picked)
  // (more than fit side by side: under the shortest so far)
  const down = Array.from({ length: across }, () => 0)
  for (const s of sets) {
    const c = down.indexOf(Math.min(...down)), x = left + c * (w + GAP), y = down[c]!
    heads.push({ key: s.key, text: s.text, n: s.ids.length, x, y, w })
    s.ids.forEach((id, i) => boxes.set(id, { x: x + side, y: y + HEAD + i * (ROW - 4), w: w - side, h: CARD }))
    down[c] = y + HEAD + s.ids.length * (ROW - 4) + 20
  }
  return { boxes, heads, width, height: Math.max(...down), down: across === 1 }
}

/** The line from an older one to one that stands on it: from its side to the other's, past the cards between them by the ways free between
 *  those; in one column, or down the page, out to the side and back */
export function line(layout: Layout, older: string, newer: string): string {
  const from = layout.boxes.get(older)!, to = layout.boxes.get(newer)!, a = from.y + from.h / 2, b = to.y + to.h / 2
  if (layout.down) { const out = Math.min(30, 8 + Math.abs(b - a) / 22); return `M${from.x} ${a} C${from.x - out * 1.3} ${a} ${to.x - out * 1.3} ${b} ${to.x} ${b}` }
  if (layout.field && Math.abs(from.x - to.x) >= 4) { const [l, r, la, ra] = from.x < to.x ? [from, to, a, b] : [to, from, b, a], x1 = l.x + l.w, x2 = r.x, bend = Math.max(24, (x2 - x1) * 0.45); return `M${x1} ${la} C${x1 + bend} ${la} ${x2 - bend} ${ra} ${x2} ${ra}` }
  if (Math.abs(from.x - to.x) < 4) { const x = from.x + from.w, out = 14 + Math.min(20, Math.abs(b - a) / 16); return `M${x} ${a} C${x + out} ${a} ${x + out} ${b} ${x} ${b}` }
  const [l, r, la, ra] = from.x < to.x ? [from, to, a, b] : [to, from, b, a]
  let x = l.x + l.w, y = la, d = `M${x} ${y}`
  const go = (x2: number, y2: number) => { const bend = (x2 - x) / 2; d += ` C${x + bend} ${y} ${x2 - bend} ${y2} ${x2} ${y2}`; x = x2; y = y2 }
  const between = [...new Map([...layout.boxes.values()].filter((c) => c.x > l.x + 4 && c.x < r.x - 4).map((c) => [Math.round(c.x), c.x])).values()].sort((p, q) => p - q)
  for (const at of between) {
    const there = [...layout.boxes.values()].filter((c) => Math.abs(c.x - at) < 4).sort((p, q) => p.y - q.y), want = y + (ra - y) * ((at + there[0]!.w / 2 - x) / (r.x - x))
    const free = [there[0]!.y - 9, ...there.slice(1).map((c, k) => (there[k]!.y + there[k]!.h + c.y) / 2), there.at(-1)!.y + there.at(-1)!.h + 9]
    const pass = free.reduce((p, q) => (Math.abs(q - want) < Math.abs(p - want) ? q : p))
    go(at - 4, pass)
    d += ` H${at + there[0]!.w + 4}`; x = at + there[0]!.w + 4
  }
  go(r.x, ra)
  return d
}

/** The Field: years across, strands down, each a lane with its name at its left (a score, an underground map); in a lane, those of a year
 *  one under another, the most leaned on first. Lanes next to each other where they're most linked, Others last. Where it's narrow, years
 *  down the page, each card marked with its strand's colour. `weight`: how much each is leaned on (the larger, the taller its card) */
export function byField(works: Work[], strands: { name: string | null; ids: string[] }[], cites: Map<string, Set<string>>, weight: Map<string, number>, width: number): Layout {
  const at = new Map(works.map((w) => [w.id, w])), lanes0 = strands.map((s, k) => ({ ...s, k, ids: s.ids.filter((i) => at.has(i)) })).filter((s) => s.ids.length)
  // (an order of lanes: from the one most linked with others, each next to the one it's most linked with, at either end)
  const of = new Map(lanes0.flatMap((s) => s.ids.map((i) => [i, s.k] as const))), tie = new Map<string, number>()
  for (const [a, to] of cites) for (const b of to) { const x = of.get(a), y = of.get(b); if (x !== undefined && y !== undefined && x !== y) { const k = [x, y].sort().join(' '); tie.set(k, (tie.get(k) ?? 0) + 1) } }
  const t = (x: number, y: number) => tie.get([x, y].sort().join(' ')) ?? 0, named = lanes0.filter((s) => s.name), rest = lanes0.filter((s) => !s.name)
  const order: typeof lanes0 = []
  if (named.length) {
    const first = [...named].sort((a, b) => named.reduce((s, x) => s + t(b.k, x.k), 0) - named.reduce((s, x) => s + t(a.k, x.k), 0))[0]!
    order.push(first)
    let left = named.filter((s) => s !== first)
    while (left.length) {
      const head = order[0]!, tail = order.at(-1)!, best = left.map((s) => ({ s, h: t(s.k, head.k), e: t(s.k, tail.k) })).sort((a, b) => Math.max(b.h, b.e) - Math.max(a.h, a.e))[0]!
      if (best.h > best.e) order.unshift(best.s); else order.push(best.s)
      left = left.filter((s) => s !== best.s)
    }
  }
  order.push(...rest)
  const hue = new Map(lanes0.map((s, k) => [s.k, s.name ? k : 7]))
  const boxes = new Map<string, Box>(), heads: Head[] = [], lanes: Lane[] = [], laneOf = new Map<string, number>(), heavy = [...works].sort((a, b) => (weight.get(b.id) ?? 0) - (weight.get(a.id) ?? 0)).slice(0, Math.ceil(works.length / 4)).map((w) => w.id)
  const tall = (id: string) => (heavy.includes(id) ? 74 : 58), GAP = 8, PAD = 10
  for (const s of order) for (const i of s.ids) laneOf.set(i, hue.get(s.k)!)
  if (width < 720) {
    const rank = new Map(order.map((s, k) => [s.k, k])), list = [...works].sort((a, b) => (a.year ?? 0) - (b.year ?? 0) || rank.get(of.get(a.id)!)! - rank.get(of.get(b.id)!)! || (weight.get(b.id) ?? 0) - (weight.get(a.id) ?? 0))
    let y = 4, year: number | null | undefined
    for (const w of list) { if (w.year !== year) { heads.push({ key: `y${w.id}`, text: `${w.year ?? '?'}`, x: 0, y: y + 8, w: 40 }); year = w.year } boxes.set(w.id, { x: 78, y, w: width - 78, h: 56 }); y += 56 + GAP }
    order.forEach((s) => lanes.push({ key: `l${s.k}`, name: s.name, y: 0, h: 0, hue: hue.get(s.k)!, n: s.ids.length }))
    return { boxes, heads, width, height: y, down: true, lanes, laneOf }
  }
  // (years in columns, as many as the window holds, each a year or a few: the whole field at a glance; a year is never cut)
  const SIDE = 140, COLGAP = 16, TOP = 36, years = [...new Set(works.map((w) => w.year ?? 0))].sort((a, b) => a - b), count = new Map<number, number>()
  for (const w of works) count.set(w.year ?? 0, (count.get(w.year ?? 0) ?? 0) + 1)
  const fit = Math.max(3, Math.floor((width - SIDE + COLGAP) / (168 + COLGAP))), k = Math.min(years.length, fit), groups: number[][] = []
  let sum = 0, now: number[] = []
  for (const y of years) { now.push(y); sum += count.get(y)!; if (sum >= (works.length * (groups.length + 1)) / k && groups.length < k - 1) { groups.push(now); now = [] } }
  if (now.length) groups.push(now)
  const cw = Math.min(230, (width - SIDE - COLGAP * (groups.length - 1)) / groups.length), col = new Map(groups.flatMap((g, k) => g.map((y) => [y, SIDE + k * (cw + COLGAP)] as const)))
  let y = TOP
  for (const s of order) {
    const byCol = new Map<number, string[]>()
    for (const i of s.ids) { const x = col.get(at.get(i)!.year ?? 0)!; byCol.set(x, [...(byCol.get(x) ?? []), i]) }
    let high = 0
    for (const [x, ids] of byCol) { let down = y + PAD; for (const i of ids.sort((a, b) => (at.get(a)!.year ?? 0) - (at.get(b)!.year ?? 0) || (weight.get(b) ?? 0) - (weight.get(a) ?? 0))) { boxes.set(i, { x, y: down, w: cw, h: tall(i) }); down += tall(i) + GAP } high = Math.max(high, down - GAP - y - PAD) }
    lanes.push({ key: `l${s.k}`, name: s.name, y, h: high + PAD * 2, hue: hue.get(s.k)!, n: s.ids.length })
    y += high + PAD * 2 + 6
  }
  groups.forEach((g, k) => heads.push({ key: `y${g[0]}`, text: g.length > 1 ? `${g[0]}–${g.at(-1)}` : String(g[0] || '?'), x: SIDE + k * (cw + COLGAP), y: 0, w: cw }))
  return { boxes, heads, width, height: y + 4, down: false, lanes, side: SIDE, laneOf, field: true }
}

// ---------- the time view on a computer: a window of five columns sliding over the years ----------
/** All the time round a paper, as columns: what it builds on (P1 next to it, P2…), itself, what followed (F1, F2…); `per` to a column, about.
 *  Laid out once: they're the same columns as the window slides over them */
export function timeline(centre: Work, before: Work[], after: Work[], per: number, cites: Map<string, Set<string>>): { cols: Work[][]; at: number } {
  // (by when they came out, as By time always is: one cited before it came out, as a preprint, stands at its year, the line going back)
  const order = inTime([...before, centre, ...after], cites), at = order.findIndex((w) => w.id === centre.id), was = order.slice(0, at), then = order.slice(at + 1)
  // (two columns either side at least, where there are two to put there: the window as it opens is full)
  const many = (n: number) => Math.max(Math.min(2, n), Math.ceil(n / per))
  const past = was.length ? columns(was, many(was.length), cites) : [], next = then.length ? columns(then, many(then.length), cites) : []
  return { cols: [...past, [centre], ...next].filter((c) => c.length), at: past.filter((c) => c.length).length }
}
export const SLOTS = 5
/** Where the window starts in its state `o`: 0 as it opens (P2 P1 C F1 F2); -1, the first back (P4 P3 P2 P1 C: no future), then a column
 *  a press; +1, the first on (C F1 F2 F3 F4), then a column a press. Never C with F1 alone beside it */
export function startOf(o: number, at: number, all: number) {
  const s = o === 0 ? at - 2 : o < 0 ? at - 3 + o : at + o - 1
  return Math.max(0, Math.min(s, all - SLOTS))
}
/** The margin at either side, for the < and > */
export const MARGIN = 30
/** The columns laid out, those in the window in their five places, the others beyond its sides (they glide in as it slides); the heads
 *  are the window's five places, each with the years of the column in it */
export function byWindow(cols: Work[][], start: number, width: number, way: [string, string][]): Layout {
  const boxes = new Map<string, Box>(), heads: Head[] = [], GAP = width >= 1000 ? 52 : 34, slots = Math.min(SLOTS, cols.length)
  const w = Math.min(250, (width - 2 * MARGIN - GAP * (slots - 1)) / slots), left = MARGIN + (width - 2 * MARGIN - (w * slots + GAP * (slots - 1))) / 2
  const tall = w < 185 ? 104 : w < 230 ? 86 : CARD, row$ = tall + 16, seen = cols.slice(start, start + slots), high = Math.max(...seen.map((c) => c.length)) * row$ - 16
  const row = new Map<string, number>(), near = new Map<string, string[]>()
  for (const [a, b] of way) { near.set(a, [...(near.get(a) ?? []), b]); near.set(b, [...(near.get(b) ?? []), a]) }
  const put = (c: Work[]) => c.forEach((x, k) => row.set(x.id, k - (c.length - 1) / 2))
  cols.forEach(put)
  for (let n = 0; n < 6; n++) for (const c of n % 2 ? [...cols].reverse() : cols) {
    const want = new Map(c.map((x) => { const to = (near.get(x.id) ?? []).filter((y) => !c.some((z) => z.id === y)); return [x.id, to.length ? to.reduce((s, y) => s + row.get(y)!, 0) / to.length : row.get(x.id)!] }))
    c.sort((a, b) => want.get(a.id)! - want.get(b.id)!)
    put(c)
  }
  cols.forEach((c, k) => {
    const x = left + (k - start) * (w + GAP), y = TOP + (high - (c.length * row$ - 16)) / 2
    c.forEach((one, i) => boxes.set(one.id, { x, y: y + i * row$, w, h: tall }))
  })
  seen.forEach((c, s) => heads.push({ key: `s${s}`, text: span(c), x: left + s * (w + GAP), y: 0, w }))
  return { boxes, heads, width, height: TOP + Math.max(high, 0) + 12, down: false, shift: start * (w + GAP) }
}
