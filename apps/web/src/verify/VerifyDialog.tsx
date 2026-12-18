// Checking references: pdfcat's check (Crossref, DataCite, Semantic Scholar), its look, over references in the library: whether each
// is there, as it's written down here. It goes on with the window closed (its progress at the page's foot: see CheckBar); what it finds
// is kept with each reference. What's found can be taken over into the reference; a report of it all written.
import { Button } from '@corecat/ui/components/button'
import { ChoiceMenu } from '@corecat/ui/components/choice-menu'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { Spinner } from '@corecat/ui/components/spinner'
import { Widest } from '@corecat/ui/components/widest'
import { transitions } from '@corecat/ui/motion'
import { cn } from 'cn'
import { Check, ChevronDown, FileText, CirclePause, ExternalLink, ListFilter, RotateCw, Share, Square, Wand2 } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState, type ComponentType } from 'react'
import { toast } from 'sonner'
import { currentLang, LANGS, t, type Lang } from '../i18n'
import { DocxIcon, HtmlIcon, MarkdownIcon, XlsxIcon } from '../icons'
import { authorsOf as namesOf, lastStep, setChecked, undo, useLibrary, webLink, type Item } from '../library'
import { VERDICTS, type Checked, type Verdict } from './check'
import { authorsOf, outIn, type Found } from './compare'
import { SOURCES, openReviewHere, sourceNames } from './lookup'
import { referenceOf, remarksOn } from './reference'
import { FORMATS, writeReport, type ReportFormat } from './report'
import { correct, correctAll, isToCorrect, offIn, type Off } from './correct'
import { checkedOf, recheck, stop, useRun } from './store'
import { LOOKS, VerdictBadge } from './verdicts'


/** The check that's going on, or was last: those it's of, as each stands */
export function VerifyDialog({ open, onClose, onShow }: { open: boolean; onClose: () => void; onShow: (id: string) => void }) {
  const library = useLibrary(), now = useRun(), [filter, setFilter] = useState<Verdict | 'all'>('all')
  // (the run as it was, kept while the dialog closes: it's forgotten as it's closed, and the dialog would go at once, not fading away)
  const [last, setLast] = useState(now)
  useEffect(() => { if (now) setLast(now) }, [now])
  const [putting, setPutting] = useState<{ n: number; of: number; stop: () => void } | null>(null) // (all being put right: how many are looked up; on with the window closed too)
  const run = now ?? last
  if (!run) return null
  const items = run.ids.map((id) => library.items.get(id)).filter((i): i is Item => !!i)
  const kept = (i: Item) => checkedOf(i), verdictOf = (i: Item) => { const k = kept(i); return k ? k.own ?? k.result.verdict : undefined }
  const counts = Object.fromEntries(VERDICTS.map((v) => [v, items.filter((i) => verdictOf(i) === v).length])) as Record<Verdict, number>
  const done = run.total - run.waiting.size,
    // (not found to be there, nor differing: not looked up, no answer, can't tell, or called so by hand; but those waiting to be looked up)
    again = items.filter((i) => { const v = verdictOf(i); return v !== 'confirmed' && v !== 'differs' && !(run.running && run.waiting.has(i.id)) }).map((i) => i.id)
  const toPut = items.filter((i) => !(run.running && run.waiting.has(i.id)) && isToCorrect(i))
  async function putAll() {
    const stopper = new AbortController(), at = (n: number) => { if (!stopper.signal.aborted) setPutting({ n, of: toPut.length, stop: () => { stopper.abort(); setPutting(null) } }) }
    at(0)
    try {
      const n = await correctAll(toPut, at, stopper.signal), step = lastStep()
      if (n) toast.success(t('refUsedAll', { n: String(n) }), { duration: 12_000, action: { label: t('undo'), onClick: () => { if (lastStep() === step) undo() } } })
    } finally { if (!stopper.signal.aborted) setPutting(null) }
  }
  // (those to be looked at first)
  const order = (i: Item) => { const v = verdictOf(i); return v ? VERDICTS.indexOf(v) : VERDICTS.length }
  const shown = items.filter((i) => filter === 'all' || verdictOf(i) === filter).sort((a, b) => order(a) - order(b))
  const chip = (value: Verdict | 'all', n: number) => {
    const look = value === 'all' ? null : LOOKS[value], on = filter === value
    return (
      <button
        key={value} type="button" role="radio" aria-checked={on} disabled={value !== 'all' && !n} onClick={() => setFilter(on ? 'all' : value)}
        className={cn('ease-out-soft flex min-w-16 flex-1 flex-col items-start gap-0.5 rounded-lg border px-3 py-2 text-left transition-[border-color,background-color,opacity] duration-200 outline-none disabled:opacity-45 max-sm:min-w-0 max-sm:basis-[30%] max-sm:px-2 max-sm:py-1.5', on ? cn('border-current', look?.ink, look?.soft ?? 'bg-muted') : 'hover:bg-muted')}
      >
        <span className={cn('flex items-center gap-1.5 text-lg leading-tight font-semibold tabular-nums', look?.ink)}>{look && <look.icon className="size-4" />}{n}</span>
        <span className="text-muted-foreground max-w-full truncate text-xs whitespace-nowrap">{value === 'all' ? t('refEvery') : t(`ref_${value}`)}</span>
      </button>
    )
  }
  return (
    <Dialog open={open} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent aria-describedby={undefined} className="flex max-h-[min(860px,calc(100dvh-2rem))] flex-col gap-0 overflow-hidden p-0 sm:max-w-[min(900px,94vw)]">
        <div className="flex shrink-0 flex-col gap-3 border-b px-6 pt-5 pb-4 max-sm:px-4">
          <DialogTitle className="pr-8 text-base">{t('refResultTitle', { name: run.name })}</DialogTitle>
          <div role="radiogroup" aria-label={t('refFilter')} className="flex flex-wrap gap-2">{chip('all', items.length)}{VERDICTS.map((v) => chip(v, counts[v]))}</div>
          <AnimatePresence initial={false}>
            {run.running && (
              <motion.div key="going" initial={{ height: 0, opacity: 0 }} animate={{ height: 24, opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={transitions.base} className="flex items-center gap-3 overflow-hidden text-xs">
                <div role="progressbar" aria-valuenow={done} aria-valuemin={0} aria-valuemax={run.total} aria-label={t('refChecking')} className="bg-secondary h-1.5 flex-1 overflow-hidden rounded-full"><motion.div className="bg-primary h-full rounded-full" initial={false} animate={{ width: `${(100 * done) / Math.max(1, run.total)}%` }} transition={transitions.base} /></div>
                <span className="text-muted-foreground tabular-nums">{done} / {run.total}</span><Button size="xs" variant="ghost" onClick={stop}><Square /> {t('refStop')}</Button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        <ScrollArea className="min-h-0 flex-1">
          <ul className="flex flex-col gap-2 px-6 py-4 max-sm:px-3">
            {shown.map((i) => (
              <Result
                key={i.id} item={i} result={kept(i)?.result} own={kept(i)?.own} state={run.waiting.has(i.id) ? 'waiting' : run.stopped.has(i.id) ? 'stopped' : null}
                onOwn={(v) => { const k = kept(i); if (k) setChecked(i.id, { ...k, own: v }) }}
                onShow={() => { onClose(); onShow(i.id) }}
                onUse={() => correct(i, kept(i)!.result).then(() => void toast.success(t('refUsed')))}
              />
            ))}
          </ul>
        </ScrollArea>
        <div className="bg-muted/50 flex shrink-0 flex-wrap items-center gap-2 border-t px-6 py-3 max-sm:px-4">
          <p className="text-muted-foreground min-w-0 flex-1 basis-60 text-xs break-keep">{t('refSends', { names: sourceNames() })}{openReviewHere() && <> {t('refSendsOpenReview')}</>}</p>
          {again.length > 0 && <Button variant="outline" size="sm" data-again title={t('refAgainText')} onClick={() => recheck(again)}><RotateCw /> {t('refAgain', { n: String(again.length) })}</Button>}
          {putting
            ? <Button variant="outline" size="sm" data-put-stop title={t('refPutStop')} onClick={putting.stop}><Spinner /> <span className="tabular-nums">{t('refPutting', { n: String(putting.n), of: String(putting.of) })}</span> <Square /> {t('refStop')}</Button>
            : toPut.length > 0 && <Button variant="outline" size="sm" data-put-all title={t('refUseAllText')} onClick={() => void putAll()}><Wand2 /> {t('refUseAll', { n: String(toPut.length) })}</Button>}
          <Button variant="outline" onClick={onClose}>{t('close')}</Button>
          <ReportMenu name={run.name} disabled={!items.some(kept)} write={(as, lang) => writeReport(items, run.name, as, lang)} />
        </div>
      </DialogContent>
    </Dialog>
  )
}

const ICONS: Record<ReportFormat, ComponentType<{ className?: string }>> = { docx: DocxIcon, xlsx: XlsxIcon, pdf: FileText, html: HtmlIcon, markdown: MarkdownIcon }

/** A report: as what, and in which language (pdfcat's); saved as a download */
function ReportMenu({ name: whose, disabled, write }: { name: string; disabled?: boolean; write: (as: ReportFormat, lang: Lang) => Promise<Blob> }) {
  const [open, setOpen] = useState(false), [lang, setLang] = useState<Lang>(currentLang), [as, setAs] = useState<ReportFormat>('docx'), [busy, setBusy] = useState(false)
  async function save() {
    const { ending, name: kind } = FORMATS[as], name = `${whose.replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'bibcat'} - ${t('refReport')}.${ending}`
    setBusy(true)
    try {
      const blob = await write(as, lang), a = document.createElement('a')
      a.href = URL.createObjectURL(blob); a.download = name; a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
      setOpen(false)
      toast.success(t('saved', { name }))
      void kind
    } catch (e) {
      console.error(e)
      toast.error(t('refReportFailed'))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Button disabled={disabled} onClick={() => { setLang(currentLang()); setOpen(true) }}><Share /> {t('refExport')}</Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent showCloseButton={false} aria-describedby={undefined} className="sm:max-w-md">
          <DialogHeader><DialogTitle>{t('refExport')}</DialogTitle></DialogHeader>
          <div role="radiogroup" aria-label={t('format')} className="grid grid-cols-5 gap-2">
            {(Object.keys(FORMATS) as ReportFormat[]).map((each) => {
              const Icon = ICONS[each]
              return (
                <button
                  key={each} type="button" role="radio" aria-checked={as === each} onClick={() => setAs(each)}
                  className={cn('ease-out-soft flex flex-col items-center gap-2 rounded-lg border px-1 py-3.5 transition-[color,background-color,border-color] duration-200 outline-none', as === each ? 'border-primary bg-selected text-primary' : 'bg-card text-muted-foreground hover:border-primary/50 hover:text-foreground')}
                >
                  <Icon className="size-6" /> <span className="text-xs font-medium">{FORMATS[each].name}</span>
                </button>
              )
            })}
          </div>
          <div className="flex items-center gap-3 text-sm">
            <span className="text-muted-foreground">{t('refReportLang')}</span>
            <ChoiceMenu label={t('refReportLang')} value={lang} options={LANGS} onChange={setLang}><Button type="button" variant="outline" size="sm" aria-label={t('refReportLang')}><Widest text={LANGS.find((l) => l.value === lang)!.label} of={LANGS.map((l) => l.label)} /> <ChevronDown /></Button></ChoiceMenu>
          </div>
          <DialogFooter><Button variant="outline" onClick={() => setOpen(false)}>{t('cancel')}</Button><Button disabled={busy} onClick={() => void save()}>{t('exportDo')}</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

function Result({ item, result: r, own, state, onOwn, onShow, onUse }: { item: Item; result?: Checked; own?: Verdict; state: 'waiting' | 'stopped' | null; onOwn: (v: Verdict | undefined) => void; onShow: () => void; onUse: () => Promise<void> }) {
  const ref = referenceOf(item), verdict = own ?? r?.verdict, field = 'grid grid-cols-[4rem_1fr_1fr] gap-x-4 text-xs'
  const offs = r ? offIn(item, r) : new Set<Off>(), [using, setUsing] = useState(false)
  // (what makes it differ: all of it side by side; only details besides: those)
  const row = (name: Off, cited: string, found: string, always = false) => {
    const off = offs.has(name)
    if (!off && !(always && r!.differences.length)) return null
    return (
      <div key={name} data-field={name} data-differs={off || undefined} className={cn(field, 'py-1')}>
        <span className="text-muted-foreground">{t(name === 'venue' ? 'refVenue' : `refField_${name}`)}</span>
        <span className={cn('break-words', off && '-mx-1 rounded-sm bg-[light-dark(#b42318,#ff8a7d)]/10 px-1 line-through decoration-[light-dark(#b42318,#ff8a7d)]')}>{cited || '–'}</span>
        <span className={cn('break-words', off && '-mx-1 rounded-sm bg-[light-dark(#1e7b45,#6fce95)]/14 px-1 font-medium')}>{found || '–'}</span>
      </div>
    )
  }
  const found: Found | undefined = r?.found
  return (
    <motion.li layout="position" transition={transitions.base} data-ref={item.id} data-verdict-of={verdict} className="rounded-lg border px-4 py-3 max-sm:px-3">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1 max-sm:basis-full">
          <p className="text-sm leading-snug font-medium break-words">{ref.title || <span className="text-muted-foreground">{t('refUntitled')}</span>}</p>
          <p className="text-muted-foreground mt-0.5 text-xs break-words">{[namesOf(item.csl), ref.year, ref.venue].filter(Boolean).join(' · ')}</p>
        </div>
        <span className="bg-muted text-muted-foreground rounded-full px-2 py-0.5 text-xs whitespace-nowrap">{t(`refKind_${r?.kind ?? ref.kind}`)}</span>
        {verdict && r && state !== 'waiting' ? (
          <ChoiceMenu<Verdict | 'auto'> label={t('refVerdict')} value={own ?? 'auto'} options={[{ value: 'auto', label: t('refAsApp', { verdict: t(`ref_${r.verdict}`) }) }, ...VERDICTS.map((v) => ({ value: v, label: t(`ref_${v}`) }))]} onChange={(to) => onOwn(to === 'auto' ? undefined : to)}>
            <button type="button" aria-label={t('refSetVerdict', { verdict: t(`ref_${verdict}`) })} className=" group flex shrink-0 items-center gap-0.5 rounded-full outline-none"><VerdictBadge verdict={verdict} /><ChevronDown className="text-muted-foreground size-3.5 opacity-50 transition-opacity duration-200 group-hover:opacity-100" /></button>
          </ChoiceMenu>
        ) : state === 'waiting' ? <span className="text-muted-foreground flex items-center gap-1.5 text-xs"><Spinner className="size-3.5" /> {t('refWaiting')}</span>
          : <span data-stopped className="text-muted-foreground bg-muted-foreground/12 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium"><CirclePause className="size-3.5" /> {t('refStopped')}</span>}
      </div>
      {r && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={transitions.base} className="mt-2 flex flex-col gap-2">
          {remarksOn(r).map((m) => <p key={m} data-remark className={cn('text-xs font-medium break-words', LOOKS[r.wrongId || r.verdict === 'retracted' ? (r.verdict === 'retracted' ? 'retracted' : 'differs') : 'unsure'].ink)}>{m}</p>)}
          {r.verdict === 'missing' && <p className="text-muted-foreground text-xs break-keep">{t('refNotFoundText')}</p>}
          {found && offs.size > 0 && (
            <div className="bg-muted/60 rounded-md px-3 py-2 select-text">
              <div className={cn(field, 'text-muted-foreground border-b pb-1.5 font-medium')}><span /><span>{t('refCitedAs')}</span><span>{t('refFoundAs')}</span></div>
              {row('title', ref.title, found.title, true)}{row('authors', ref.authors, authorsOf(found), true)}{row('year', ref.year, String(found.year ?? ''), true)}{row('venue', ref.venue, found.venue, true)}
              {row('doi', String(item.csl.DOI ?? ''), found.doi)}{row('url', String(item.csl.URL ?? ''), found.url)}
            </div>
          )}
          {found && !offs.size && <p className="text-muted-foreground text-xs break-words">{[found.title, outIn(found)].filter(Boolean).join(' · ')}</p>}
          <div className="text-muted-foreground -ml-2 flex flex-wrap items-center gap-x-1 gap-y-1 text-xs">
            <Button size="xs" variant="ghost" onClick={onShow}><ListFilter /> {t('refShowIt')}</Button>
            {found && webLink(found.url) && <Button size="xs" variant="ghost" title={found.url} onClick={() => window.open(webLink(found.url), '_blank', 'noopener,noreferrer')}><ExternalLink /> {found.doi ? 'DOI' : SOURCES[found.source].name}</Button>}
            {!found && webLink(item.csl.URL) && <Button size="xs" variant="ghost" title={item.csl.URL} onClick={() => window.open(webLink(item.csl.URL), '_blank', 'noopener,noreferrer')}><ExternalLink /> {t('refOpenUrl')}</Button>}
            {found && offs.size > 0 && <Button size="xs" variant="ghost" className="text-primary" disabled={using} onClick={() => { setUsing(true); void onUse().finally(() => setUsing(false)) }}>{using ? <Spinner /> : <Wand2 />} {t('refUseFound')}</Button>}
            {r.verdict === 'confirmed' && !offs.size && own === undefined && <Check className="text-primary ml-1 size-3.5" />}
            <span className="ml-auto">{own && <span data-by-hand className="text-foreground mr-2 font-medium">{t('refByHand')}</span>}{r.asked.map((a) => `${SOURCES[a.source].name} ${t(`refAnswer_${a.answer}`)}`).join(' · ')}</span>
          </div>
        </motion.div>
      )}
    </motion.li>
  )
}
