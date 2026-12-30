// References being added that the library has already (task 63): asked once, before anything's added. One choice for all at the top,
// and each row's own: merged into the one there, put over it, or the one there kept. Each row shows what differs (there → new).
import { Button } from '@corecat/ui/components/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { Segmented } from '@corecat/ui/components/segmented'
import { ArrowRight, Combine, CopyPlus, Lock, Replace } from 'lucide-react'
import { useState, useSyncExternalStore } from 'react'
import { t, useLang } from './i18n'
import { changeable, CHOICES, differences, type Choice, type Incoming } from './same'
import type { Item } from './library'

export type SameRow = { inc: Incoming; have: Item }
type Asking = { rows: SameRow[]; done: (choices: Choice[] | null) => void }
let asking: Asking | null = null
const told = new Set<() => void>()
const tell = () => told.forEach((l) => l())

/** What to do with each: null if the person didn't go on (nothing's added then). None there: [] at once */
export function chooseSame(rows: SameRow[]): Promise<Choice[] | null> {
  if (!rows.length) return Promise.resolve([])
  asking?.done(null)
  return new Promise((done) => { asking = { rows, done: (c) => { asking = null; tell(); done(c) } }; tell() })
}

const ICONS = { merge: Combine, overwrite: Replace, keep: Lock, apart: CopyPlus }
const words = (c: Choice) => t(c === 'merge' ? 'sameMerge' : c === 'overwrite' ? 'sameOverwrite' : c === 'keep' ? 'sameKeep' : 'sameApart')
const hints = (c: Choice) => t(c === 'merge' ? 'sameMergeHint' : c === 'overwrite' ? 'sameOverwriteHint' : c === 'keep' ? 'sameKeepHint' : 'sameApartHint')
const options = () => CHOICES.map((value) => ({ value, label: words(value), title: hints(value), icon: ICONS[value] }))

export function SameHost() {
  useLang()
  const now = useSyncExternalStore((l) => { told.add(l); return () => void told.delete(l) }, () => asking)
  return now ? <Asked key={now.rows.length + (now.rows[0]?.have.id ?? '')} asking={now} /> : <Dialog open={false} />
}

function Asked({ asking: { rows, done } }: { asking: Asking }) {
  // (merged to begin with: it changes nothing the one there has filled, only adds)
  const [all, setAll] = useState<Choice | null>('merge'), [each, setEach] = useState<Choice[]>(() => rows.map((r) => (changeable(r.have) ? 'merge' : 'keep')))
  const choose = (c: Choice) => { setAll(c); setEach(rows.map((r) => (changeable(r.have) ? c : 'keep'))) }
  const one = (k: number, c: Choice) => { const next = each.map((x, j) => (j === k ? c : x)); setEach(next); setAll(next.every((x, j) => x === next[0] || !changeable(rows[j]!.have)) ? next[0]! : null) }
  return (
    <Dialog open onOpenChange={(o) => { if (!o) done(null) }}>
      <DialogContent data-same className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{rows.length === 1 ? t('thereTitleOne') : t('thereTitle', { n: String(rows.length) })}</DialogTitle>
          <DialogDescription>{t('sameText')}</DialogDescription>
        </DialogHeader>
        <div data-same-all className="flex items-center gap-2.5 text-sm">
          <span className="text-muted-foreground">{t('sameAll')}</span>
          <Segmented label={t('sameAll')} value={all ?? ('' as Choice)} options={options()} onChange={choose} />
          <span className="font-medium">{all ? words(all) : t('sameMixed')}</span>
          <span className="text-muted-foreground max-sm:hidden truncate text-xs">{all && hints(all)}</span>
        </div>
        <ScrollArea className="-mx-2 max-h-[55vh]">
          <ul className="flex flex-col gap-1 px-2">
            {rows.map((r, k) => {
              const diff = differences(r.have.csl, r.inc.csl), locked = !changeable(r.have)
              return (
                <li key={k} data-same-row className="hover:bg-accent/40 flex items-start gap-3 rounded-md px-1.5 py-1.5">
                  <div className="min-w-0 flex-1">
                    <div className="line-clamp-2 text-sm font-medium break-words">{String(r.have.csl.title ?? r.inc.csl.title ?? '')}</div>
                    {diff.length === 0 && <div className="text-muted-foreground text-xs">{t('sameNoDiff')}</div>}
                    {diff.slice(0, 6).map((d) => (
                      <div key={d.field} data-same-diff={d.field} className="text-muted-foreground flex min-w-0 items-baseline gap-1.5 text-xs">
                        <span className="text-foreground/80 shrink-0">{d.label}</span>
                        <span className="min-w-0 truncate" title={d.was}>{d.was || t('sameNone')}</span>
                        <ArrowRight className="size-3 shrink-0 self-center" />
                        <span className="text-foreground min-w-0 truncate" title={d.now}>{d.now}</span>
                      </div>
                    ))}
                    {diff.length > 6 && <div className="text-muted-foreground text-xs">{t('sameMore', { n: String(diff.length - 6) })}</div>}
                  </div>
                  {locked
                    ? <span className="text-muted-foreground shrink-0 text-xs">{t('sameViewOnly')}</span>
                    : <div className="flex shrink-0 items-center gap-2"><span className="text-xs max-sm:hidden">{words(each[k]!)}</span><Segmented label={`${t('sameOne')}: ${String(r.have.csl.title ?? '')}`} value={each[k]!} options={options()} onChange={(c) => one(k, c)} /></div>}
                </li>
              )
            })}
          </ul>
        </ScrollArea>
        <DialogFooter>
          <Button variant="outline" onClick={() => done(null)}>{t('cancel')}</Button>
          <Button data-same-go onClick={() => done(each)}>{t('sameGo')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
