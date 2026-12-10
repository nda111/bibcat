// The reference check that's going on, if one is: on with its window closed too (its progress at the foot of the page, where it can be
// stopped). What it finds is kept with each reference (library.ts: `checked`), and so on the server.
import { useSyncExternalStore } from 'react'
import { checkKey, libraryStore, setChecked, type Item } from '../library'
import { check, type Checked } from './check'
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

/** What's known of one, if what it says is as it was then */
export const checkedOf = (i: Item) => (i.checked && i.checked.of === checkKey(i.csl) ? i.checked : undefined)
const needs = (i: Item) => { const c = checkedOf(i); return !c || c.result.why === 'failed' }

/** Those given checked (those known already, as they are; `again`: those too), one after another as the registries let them be asked */
export function start(ids: string[], name: string, again: (i: Item) => boolean = needs) {
  stop()
  const items = libraryStore.get().items, todo = ids.filter((id) => { const i = items.get(id); return i && again(i) })
  const stop$ = (stopper = new AbortController())
  set({ ids, name, waiting: new Set(todo), stopped: new Set(), running: todo.length > 0, total: todo.length })
  if (!todo.length) return
  void Promise.all(todo.map(async (id) => {
    const item = libraryStore.get().items.get(id)
    if (!item) return
    let result: Checked
    try { result = await check(referenceOf(item), stop$.signal) } catch { return } // (stopped)
    if (stop$.signal.aborted) return
    const now = libraryStore.get().items.get(id)
    if (now) setChecked(id, { result, of: checkKey(now.csl), at: Date.now() })
    if (run && stopper === stop$) { const waiting = new Set(run.waiting); waiting.delete(id); set({ ...run, waiting }) }
  })).finally(() => { if (stopper === stop$ && run) set({ ...run, running: false }) })
}

/** Stopped: those not looked up yet are left so (marked: stopped), what's known stays */
export function stop() {
  if (!run?.running) return
  stopper?.abort()
  set({ ...run, running: false, stopped: new Set([...run.stopped, ...run.waiting]), waiting: new Set() })
}

/** Closed, and nothing going on: forgotten */
export const forget = () => { if (run && !run.running) set(null) }
