// The account, as every CSW Studio app has it: corecat's (@corecat/ui/account: the sidebar's button, its dialog) given bibcat's words,
// logo and connection; the first-connect question (corecat's FirstConnectHost, asked by sync.ts's askFirst) in bibcat's nouns; and what a
// first connect kept aside in this browser (KeptAside), in the dialog.
import { toast } from 'sonner'
import { AccountButton as CorecatButton, AccountDialog as CorecatDialog } from '@corecat/ui/account'
import { FirstConnectHost, KeptAside, type Nouns } from '@corecat/ui/first-connect'
import { connect, hubName, manageUrl, photo, useConn } from './hub'
import { askAgain, firstDone, kept, sendFiles, sizeOf, useAside, useUnsent, type Copy } from './sync'
import { Button } from '@corecat/ui/components/button'
import { FileUp } from 'lucide-react'
import { cn } from 'cn'
import { SIDE_LABEL, SIDE_ROW } from '@corecat/ui/components/app-sidebar'
import { currentLang, t, useLang } from './i18n'
import { Logo } from './icons'

const nouns = (): Nouns => ({ root: t('firstRoot'), roots: t('firstRoots') })
const own = () => ({ mergeText: t('firstMergeText'), importText: t('firstImportText'), keepText: t('firstKeepText') })
const sizeText = (c: Copy) => { const s = sizeOf(c); return t('firstSize', { r: String(s.items), c: String(s.collections) }) }
firstDone.add((how) => toast.success(t(`firstDone_${how}`)))

/** The connection, with PDFs still to go counted in: "synced" only once the server has them too */
function useConnAll() {
  const conn = useConn(), u = useUnsent()
  return conn.sync === 'synced' && (u.n || !u.sure) ? { ...conn, sync: 'sending' as const } : conn
}

export function AccountDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const conn = useConnAll(), lang = currentLang()
  useLang()
  return (
    <>
      <CorecatDialog open={open} onClose={onClose} conn={conn} lang={lang} app="bibcat" logo={<Logo className="text-primary size-[22px] shrink-0" />}
        intro={t('accountIntro')} photo={photo} onConnect={connect} hubName={hubName()} manageUrl={manageUrl()} onAskAgain={() => { onClose(); void askAgain() }} sync>
        <Unsent />
        <KeptAside store={kept} lang={lang} nouns={nouns()} words={own()} size={sizeText}
          use={(a) => useAside(a.id).then(() => { toast.success(t(a.kind === 'browser' ? 'firstDone_import' : 'asideBack')) })} />
      </CorecatDialog>
      <FirstConnectHost<Copy> lang={lang} nouns={nouns()} words={own()} size={sizeText} />
    </>
  )
}

/** The sidebar's account button (corecat's: as big as the sidebar's other icons, --side-icon) */
export function AccountButton({ onOpen }: { onOpen: () => void }) {
  const conn = useConnAll()
  return <CorecatButton conn={conn} lang={currentLang()} photo={photo} onOpen={onOpen} className={SIDE_ROW} labelClassName={SIDE_LABEL} />
}

/** The PDFs kept here that the server hasn't yet (it's tried again by itself): how many, said, and sent again at once if asked */
function Unsent() {
  const u = useUnsent(), conn = useConn()
  if (!conn.hub.server || !u.n) return null
  return (
    <div id="account-unsent" data-failing={u.failing || undefined} className={cn('flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-sm', u.failing && 'text-destructive')}>
      <FileUp className="size-4 shrink-0" />
      <span className="min-w-0 flex-1 break-keep">{t(u.failing ? 'unsentFailing' : 'unsent', { n: String(u.n) })}</span>
      <Button size="sm" variant="outline" onClick={() => void sendFiles()}>{t('unsentAgain')}</Button>
    </div>
  )
}
