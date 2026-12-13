import { Button } from '@corecat/ui/components/button'
import { transitions } from '@corecat/ui/motion'
import { ShieldCheck, Square } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { t } from '../i18n'
import { stop, useRun } from './store'

/** A reference check going on with its window closed: at the list's foot (as pdfcat's work in the background), opened again or stopped there */
export function CheckBar({ hidden, onOpen }: { hidden: boolean; onOpen: () => void }) {
  const run = useRun(), shown = !!run?.running && !hidden, done = run ? run.total - run.waiting.size : 0, percent = run ? Math.round((100 * done) / Math.max(1, run.total)) : 0
  return (
    <AnimatePresence initial={false}>
      {shown && run && (
        <motion.section
          key="check" data-check-bar aria-label={t('verify')} initial={{ height: 0, opacity: 0 }} animate={{ height: 36, opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={transitions.base}
          className="bg-card relative z-20 w-full shrink-0 overflow-hidden border-t"
        >
          <div className="flex h-9 min-w-0 items-center gap-3 px-4 text-xs">
            <button type="button" onClick={onOpen} title={t('verify')} className="bg-selected text-primary hover:bg-primary/20 flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium transition-colors"><ShieldCheck className="size-3.5" /> {t('verify')}</button>
            <button type="button" onClick={onOpen} className="max-w-[40%] shrink-0 truncate hover:underline">{run.name}</button>
            <div role="progressbar" aria-label={run.name} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} className="bg-secondary h-1.5 min-w-10 flex-1 overflow-hidden rounded-full">
              <motion.div className="bg-primary h-full rounded-full" initial={false} animate={{ width: `${percent}%` }} transition={transitions.base} />
            </div>
            <span className="text-muted-foreground shrink-0 text-right tabular-nums">{done} / {run.total}</span>
            <Button variant="ghost" size="icon-xs" aria-label={t('refStop')} title={t('refStop')} className="text-muted-foreground hover:bg-primary/15 hover:text-primary" onClick={stop}><Square /></Button>
          </div>
        </motion.section>
      )}
    </AnimatePresence>
  )
}
