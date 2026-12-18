// The reference check that's going on, if one is: on with its window closed too (its progress at the foot of the page, where it can be
// stopped). What it finds is kept with each reference (library.ts: `checked`), and so on the server.
import { useSyncExternalStore } from 'react'
import { checkKey, libraryStore, setChecked, type Item } from '../library'
import { check, RULES, type Checked } from './check'
import { forgetAnswers } from './lookup'
import { referenceOf } from './reference'

export type Run = {
  /** those it's of, and what they're called together */
  ids: string[]; name: string
  /** still to be looked up; stopped before they were */
  waiting: ReadonlySet<string>; stopped: ReadonlySet<string>
  running: boolean
  /** how many were to be looked up when it began */
  total: number
}

let run: Run | null = null, stopper: AbortController | null = null
const listeners = new Set<() => void>()
const set = (next: Run | null) => { run = next; listeners.forEach((tell) => tell()) }
export const runStore = { get: () => run, subscribe: (l: () => void) => { listeners.add(l); return () => void listeners.delete(l) } }
export const useRun = () => useSyncExternalStore(runStore.subscribe, runStore.get)

// (found by an older check, which let more through: not known any more, but for what was said by hand)
const isOld = ({ result, own }: NonNullable<Item['checked']>) => !own && (result.rules ?? 0) < RULES
/** What's known of one, if what it says is as it was then */
export const checkedOf = (i: Item) => (i.checked && i.checked.of === checkKey(i.csl) && !isOld(i.checked) ? i.checked : undefined)
const needs = (i: Item) => {
  const c = checkedOf(i)
  return !c || c.result.why === 'failed'
}

/** Those given checked (those known already, as they are; `again`: those too), one after another as the registries let them be asked */
export function start(ids: string[], name: string, again: (i: Item) => boolean = needs) {
  stop()
  const items = libraryStore.get().items, todo = ids.filter((id) => { const i = items.get(id); return i && again(i) })
  const stop$ = (stopper = new AbortController())
  pending = 0
  set({ ids, name, waiting: new Set(todo), stopped: new Set(), running: todo.length > 0, total: todo.length })
  if (!todo.length) return
  look(todo, stop$)
}

/** Each looked up, as part of the run that's going on; the last one done ends it */
let pending = 0
function look(ids: string[], stop$: AbortController) {
  pending += ids.length
  for (const id of ids) void (async () => {
    const item = libraryStore.get().items.get(id)
    if (item) {
      const result: Checked = await check(referenceOf(item), stop$.signal)
      if (stop$.signal.aborted) return
      const now = libraryStore.get().items.get(id)
      // (changed while it was looked up: what was found is of what it said then)
      if (now) setChecked(id, { result, of: checkKey(item.csl), at: Date.now() })
    }
    if (run && stopper === stop$) { const waiting = new Set(run.waiting); waiting.delete(id); set({ ...run, waiting }) }
  })().catch(() => {}).finally(() => { if (stopper === stop$ && --pending === 0 && run) set({ ...run, running: false }) }) // (caught: stopped)
}

/** Some of the run's looked up once more, whatever was known of them (a verdict given by hand too): put with those waiting if it's going on */
export function recheck(ids: string[]) {
  if (!run || !ids.length) return
  forgetAnswers()
  if (!run.running || !stopper) return start(run.ids, run.name, (i) => ids.includes(i.id))
  const more = ids.filter((id) => !run!.waiting.has(id))
  set({ ...run, waiting: new Set([...run.waiting, ...more]), stopped: new Set([...run.stopped].filter((id) => !more.includes(id))), total: run.total + more.length })
  look(more, stopper)
}

/** Stopped: those not looked up yet are left so (marked: stopped), what's known stays */
export function stop() {
  if (!run?.running) return
  stopper?.abort()
  set({ ...run, running: false, stopped: new Set([...run.stopped, ...run.waiting]), waiting: new Set() })
}

/** Closed, and nothing going on: forgotten */
export const forget = () => { if (run && !run.running) set(null) }
