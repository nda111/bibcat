// The account, as every CSW Studio app has it: corecat's (@corecat/ui/account: the sidebar's button, its dialog) given bibcat's words,
// logo and connection; the first-connect question (corecat's FirstConnectHost, asked by sync.ts's askFirst) in bibcat's nouns; and what a
// first connect kept aside in this browser (KeptAside), in the dialog.
import { toast } from 'sonner'
import { AccountButton as CorecatButton, AccountDialog as CorecatDialog } from '@corecat/ui/account'
import { FirstConnectHost, KeptAside, type Nouns } from '@corecat/ui/first-connect'
import { connect, hubName, manageUrl, photo, useConn } from './hub'
import { askAgain, firstDone, kept, sizeOf, useAside, type Copy } from './sync'
import { currentLang, t, useLang } from './i18n'
import { Logo } from './icons'

const nouns = (): Nouns => ({ root: t('firstRoot'), roots: t('firstRoots') })
const own = () => ({ mergeText: t('firstMergeText'), importText: t('firstImportText'), keepText: t('firstKeepText') })
const sizeText = (c: Copy) => { const s = sizeOf(c); return t('firstSize', { r: String(s.items), c: String(s.collections) }) }
firstDone.add((how) => toast.success(t(`firstDone_${how}`)))

export function AccountDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const conn = useConn(), lang = currentLang()
  useLang()
  return (
    <>
      <CorecatDialog open={open} onClose={onClose} conn={conn} lang={lang} app="bibcat" logo={<Logo className="text-primary size-[22px] shrink-0" />}
        intro={t('accountIntro')} photo={photo} onConnect={connect} hubName={hubName()} manageUrl={manageUrl()} onAskAgain={() => { onClose(); void askAgain() }} sync>
        <KeptAside store={kept} lang={lang} nouns={nouns()} words={own()} size={sizeText}
          use={(a) => useAside(a.id).then(() => { toast.success(t(a.kind === 'browser' ? 'firstDone_import' : 'asideBack')) })} />
      </CorecatDialog>
      <FirstConnectHost<Copy> lang={lang} nouns={nouns()} words={own()} size={sizeText} />
    </>
  )
}

/** The sidebar's account button (corecat's: as big as the sidebar's other icons, --side-icon) */
export function AccountButton({ onOpen }: { onOpen: () => void }) {
  const conn = useConn()
  return <CorecatButton conn={conn} lang={currentLang()} photo={photo} onOpen={onOpen} className="text-muted-foreground w-full justify-start gap-2.5 px-3!" labelClassName="min-w-0 flex-1 truncate text-left" />
}
