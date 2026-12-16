// Shared collections and the mailbox on bibcat's screen, as tabcat has them for workspaces: the sidebar's Mailbox button (once connected),
// the collections shared with this account apart, below the account's own; a collection's heading: who's in it (the people button, its
// count) and what this account may do in it (a chip); a collection's menu: Share…, and Leave for one shared with this account. The
// dialogs are corecat's (@corecat/ui/share), given bibcat's nouns. References sent by another account are corecat's app mail ({ works }):
// in the mailbox with "Add", which asks as references offered from elsewhere do (the Offered dialog) and is answered 'added' once they are.
import { useEffect, useState, useSyncExternalStore, type ReactNode } from 'react'
import { SIDE_LABEL } from '@corecat/ui/components/app-sidebar'
import { toast } from 'sonner'
import { fillNodes, MailboxDialog, MailButton as CorecatMailButton, RoleChip, ShareButton, ShareDialog, ShareUiProvider, type ShareUiConfig, type WordKey } from '@corecat/ui/share'
import type { Mail } from '@corecat/client/share'
import { offer } from './Offered'
import type { Csl } from './library'
import { useConn } from './hub'
import { libraryStore, type Collection } from './library'
import { deleteShared, isRoot, leave, live, roleOf, shareCollection } from './shares'
import { confirmDialog } from './Confirm'
import { currentLang, t, useLang } from './i18n'

/** Connected to a server, as an account: shares and the mailbox are there */
export function useSharing() {
  const c = useConn()
  return !!(c.hub.server && c.hub.user)
}

// (corecat's words, with bibcat's noun: a collection; the Share dialog's title as the user wanted it, "Shared collection")
const WORDS: Record<'en' | 'ko', Partial<Record<WordKey, string>>> = { en: { 'share.title': 'Shared collection' }, ko: { 'share.title': '공유 컬렉션' } }
const whoOf = (p: { name: string; username: string }) => p.name || p.username
/** References sent by another account: "{name} sent you 3 references", and Add (the Offered dialog; closed without adding: nothing kept) */
function appMail(m: Mail): ReturnType<NonNullable<ShareUiConfig['appMail']>> {
  const works = ((m.body as { works?: unknown } | null)?.works ?? []) as Csl[]
  return {
    text: fillNodes(t('mailRefs', { n: String(works.length) }), { name: <b>{whoOf(m.from)}</b> }),
    act: {
      label: t('mailAdd'),
      run: () => new Promise<string | null>((done) => {
        set(null) // (the mailbox closed: the Offered dialog in its place)
        offer(works.map((csl) => ({ csl })), { from: { name: whoOf(m.from), note: m.note ?? '' }, taken: () => done('added'), dropped: () => done(null) })
      }),
    },
    done: () => t('mailAdded'),
  }
}
const config = (lang: 'en' | 'ko'): ShareUiConfig => ({
  live, lang, words: WORDS[lang], nouns: { root: t('collectionNoun'), roots: t('collectionsNoun') }, appMail,
  confirm: (o) => confirmDialog(o),
  // (an invite accepted: the share's data at once, not at the next look)
  answered: (_m, accept) => { if (accept) void import('./shares').then((s) => s.streams.changed()) },
})
/** corecat's sharing dialogs and pieces, given bibcat's ways (its language, confirm dialog) */
export function SharingProvider({ children }: { children: ReactNode }) {
  useLang()
  return <ShareUiProvider config={config(currentLang())}>{children}</ShareUiProvider>
}

// ---------- which dialog is open (one at a time: the mailbox, or a collection's Share) ----------
type Open = { what: 'mail' } | { what: 'share'; id: string } | null
let open: Open = null
const told = new Set<() => void>()
const set = (o: Open) => { open = o; told.forEach((f) => f()) }
const useOpen = () => useSyncExternalStore((f) => { told.add(f); return () => { told.delete(f) } }, () => open)
export const openMailbox = () => set({ what: 'mail' })
export const openShare = (c: Collection) => set({ what: 'share', id: c.id })

/** The mailbox and the Share dialog, on the page once */
export function SharingDialogs() {
  const o = useOpen(), now = o?.what === 'share' ? libraryStore.get().collections.get(o.id) : undefined
  // (the Share dialog kept on the page as it closes, with the collection it was for: else it would go at once, not fading away)
  const [c, setC] = useState<Collection | undefined>(now)
  useEffect(() => { if (now) setC(now) }, [now])
  return (
    <>
      <MailboxDialog open={o?.what === 'mail'} onClose={() => set(null)} />
      {c && (
        <ShareDialog open={!!now} onClose={() => set(null)} root={{ id: c.id, name: c.name, symbol: '', share: now?.share ?? c.share }}
          onShare={(id) => shareCollection(id)} onLeave={async (sid) => { set(null); await endShare(c, sid) }} />
      )}
    </>
  )
}

/** The sidebar's Mailbox button, with its badge (invites to answer, mail not read) */
// (its row as every app's sidebar has it: its label truncated, the rail's words)
export function MailButton({ className }: { className?: string }) {
  const on = useSharing()
  if (!on) return null
  return <CorecatMailButton onOpen={openMailbox} className={className} labelClassName={SIDE_LABEL} />
}

/**
 * A shared collection's way out (as tabcat's endShare): its owner deletes it for everyone (asked; the references stay, the account's own),
 * anyone else leaves it (asked)
 */
export async function endShare(c: Collection, sid = c.share) {
  if (!sid) return
  const role = roleOf(sid)
  if (role === 'owner' || !role) {
    if (!(await confirmDialog({ title: t('shareDeleteTitle', { name: c.name }), text: t('shareDeleteText'), ok: t('shareDelete'), danger: true }))) return
    try { await deleteShared(sid); toast(t('shareDeleted', { name: c.name })) } catch { toast(t('shareFailed')) }
    return
  }
  if (!(await confirmDialog({ title: t('shareLeaveTitle', { name: c.name }), text: t('shareLeaveText'), ok: t('shareLeave'), danger: true }))) return
  try { await leave(sid); toast(t('shareLeft', { name: c.name })) } catch { toast(t('shareFailed')) }
}

export function startSharing() { live.start() }

/** A collection's heading, shared: the people button (its count; the Share dialog) and the role chip. In one, its root's */
export function ShareHead({ collection }: { collection: Collection }) {
  const on = useSharing()
  if (!on || !collection.share) return null
  const root = isRoot(collection) ? collection : [...libraryStore.get().collections.values()].find((c) => c.share === collection.share && isRoot(c))
  if (!root) return null
  return <span className="inline-flex shrink-0 items-center gap-1.5 text-base font-normal"><ShareButton root={{ id: root.id, share: root.share }} onOpen={() => openShare(root)} /><RoleChip role={roleOf(root.share)} /></span>
}
