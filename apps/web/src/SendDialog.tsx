// References sent to another account (corecat's app mail: the share api's sendMail, { works }): to whom (by username, the people found as it's typed, as the Share dialog finds them,
// corecat's look), and a note. They're in that account's mailbox, to add to its library as it chooses.
import { AnimatePresence, motion } from 'motion/react'
import { Send } from 'lucide-react'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { toast } from 'sonner'
import { Button } from '@corecat/ui/components/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@corecat/ui/components/dialog'
import { Grows } from '@corecat/ui/components/grows'
import { Input } from '@corecat/ui/components/input'
import { ScrollArea } from '@corecat/ui/components/scroll-area'
import { transitions } from '@corecat/ui/motion'
import { Avatar } from '@corecat/ui/share'
import type { Person } from '@corecat/client/share'
import { authorsOf, yearOf, type Item } from './library'
import { api } from './shares'
import { ShareError } from '@corecat/client/share'
import { t } from './i18n'

const whoOf = (p: { name: string; username: string }) => p.name || p.username
const ERRORS: Record<number, 'sendNoUser' | 'sendSelf' | 'sendTooMany'> = { 404: 'sendNoUser', 409: 'sendSelf', 429: 'sendTooMany' }

export function SendDialog({ items, onClose }: { items: Item[] | null; onClose: () => void }) {
  const [user, setUser] = useState(''), [note, setNote] = useState(''), [error, setError] = useState(''), [sending, setSending] = useState(false)
  const [found, setFound] = useState<Person[]>([]), [at, setAt] = useState(-1)
  const input = useRef<HTMLInputElement>(null), timer = useRef(0), seq = useRef(0)
  useEffect(() => { if (items) { setUser(''); setNote(''); setError(''); setFound([]) } }, [items])
  useEffect(() => () => clearTimeout(timer.current), [])

  function show(people: Person[]) { setFound(people); setAt(people.length ? 0 : -1) }
  function typed(v: string) {
    setUser(v); setError('')
    clearTimeout(timer.current)
    const q = v.trim()
    if (!q) { seq.current++; show([]); return }
    timer.current = window.setTimeout(async () => {
      const n = ++seq.current
      const people = await api.search(q).catch(() => [] as Person[])
      if (n === seq.current && input.current?.value.trim() === q) show(people)
    }, 120)
  }
  function pick(p: Person) { setUser(p.username); seq.current++; show([]); input.current?.focus() }
  function keys(e: KeyboardEvent<HTMLInputElement>) {
    if (found.length && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault()
      setAt((k) => (k + (e.key === 'ArrowDown' ? 1 : found.length - 1)) % found.length)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      if (found.length && at >= 0) pick(found[at]!)
      else void go()
    }
  }
  async function go() {
    const to = user.trim()
    if (!items?.length || sending) return
    if (!to) { input.current?.focus(); return }
    setSending(true)
    try {
      const said = await api.sendMail(to, { works: items.map((i) => i.csl) }, note.trim())
      toast.success(t('sendDone', { n: String(items.length), name: whoOf(said.to) }))
      onClose()
    } catch (e) {
      setError(t((e instanceof ShareError && ERRORS[e.status]) || 'sendFailed'))
    } finally { setSending(false) }
  }

  const first = items?.[0]
  return (
    <Dialog open={!!items} onOpenChange={(v) => { if (!v) onClose() }}>
      <DialogContent id="send" className="share-dialog sm:max-w-[500px]" showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>{t('sendTitle', { n: String(items?.length ?? 0) })}</DialogTitle>
          <DialogDescription className="share-note">{items?.length === 1 && first ? [first.csl.title, authorsOf(first.csl), yearOf(first.csl)].filter(Boolean).join(' · ') : t('sendText')}</DialogDescription>
        </DialogHeader>
        <div id="send-to" className="share-invite">
          <div className="share-ask">
            <Input ref={input} id="send-user" autoFocus autoComplete="off" spellCheck={false} placeholder={t('sendUser')} aria-label={t('sendUser')}
              value={user} onChange={(e) => typed(e.target.value)} onKeyDown={keys} onBlur={() => window.setTimeout(() => { seq.current++; show([]) }, 100)} />
          </div>
          <Grows when={found.length > 0} gap={0}>
            <ScrollArea slim className="share-found-scroll">
              <ul id="send-found" className="share-found">
                {found.map((p, i) => (
                  <li key={p.id ?? p.username} className={`share-found-row${i === at ? ' on' : ''}`}
                    onPointerDown={(e) => e.preventDefault()} onClick={() => pick(p)} onPointerMove={() => { if (i !== at) setAt(i) }}>
                    <Avatar p={p} />
                    <span className="account-who">
                      <span className="account-name">{whoOf(p)}</span>
                      {p.name ? <span className="account-role">{p.username}</span> : null}
                    </span>
                  </li>
                ))}
              </ul>
            </ScrollArea>
          </Grows>
          <AnimatePresence initial={false} mode="wait">
            <motion.p key={error} id="send-error" className="share-error" role={error ? 'alert' : undefined} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={transitions.fast}>{error}</motion.p>
          </AnimatePresence>
        </div>
        <textarea id="send-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000} rows={3} placeholder={t('sendNote')} aria-label={t('sendNote')}
          className="border-input placeholder:text-muted-foreground min-h-16 w-full resize-y rounded-md border bg-transparent px-3 py-2 text-sm outline-none" />
        <DialogFooter className="share-foot">
          <Button type="button" variant="outline" onClick={onClose}>{t('cancel')}</Button>
          <Button type="button" id="send-go" disabled={sending} onClick={() => void go()}><Send />{t('sendGo')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
