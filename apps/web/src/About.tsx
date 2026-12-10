import { Button } from '@bibcat/ui/components/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@bibcat/ui/components/dialog'
import type { ReactNode } from 'react'
import { currentLang, t } from './i18n'
import { Logo } from './icons'
import { install, useInstallable } from './install'
import { useSync } from './sync'

const CODE = 'github.com/nda111/bibcat', PRIVACY = 'bibcat.ghyeok.com/privacy'

/** What this is, how new it is, where the library is kept, and where more about it is */
export function AboutDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const installable = useInstallable(), sync = useSync()
  const link = (to: string, text: string) => <a href={to} target="_blank" rel="noopener noreferrer" className="text-primary fades-underline focus-visible:ring-ring/50 rounded-xs outline-none focus-visible:ring-3">{text}</a>
  const rows = [
    [t('aboutVersion'), `${__VERSION__} · ${t('aboutUpdated', { date: new Date(__BUILT__).toLocaleDateString(currentLang(), { dateStyle: 'long' }) })}`],
    [t('aboutKept'), sync.on ? <>{t('aboutServer', { name: sync.me.name || sync.me.username, host: location.host })} · <a className="text-primary" href="/account">{t('account')}</a></> : t('aboutBrowser')],
    ...(installable ? [[t('aboutApp'), <Button key="app" size="xs" variant="outline" className="mt-0.5" onClick={() => void install()}>{t('install')}</Button>] as const] : []),
    [t('aboutCode'), link(`https://${CODE}`, CODE)],
    // (only where it is, as the others are: the site's, whichever server this is (one's own shows the same at /privacy))
    [t('aboutPrivacy'), link(`https://${PRIVACY}`, PRIVACY)],
    [t('aboutIssues'), link(`https://${CODE}/issues`, `${CODE}/issues`)],
    [t('aboutOthers'), link('licenses.txt', t('aboutOthersText'))],
  ] as (readonly [string, ReactNode])[]
  return (
    <Dialog open={open} onOpenChange={(now) => { if (!now) onClose() }}>
      <DialogContent showCloseButton={false} aria-describedby={undefined} className="sm:max-w-md">
        <DialogHeader><DialogTitle className="flex items-center gap-2.5"><Logo className="text-primary size-8" /> {t('about')}</DialogTitle></DialogHeader>
        <dl className="flex flex-col gap-3 text-sm">
          {rows.map(([name, value]) => <div key={name}><dt className="text-muted-foreground text-xs">{name}</dt><dd className="mt-0.5 break-words select-text">{value}</dd></div>)}
        </dl>
        <DialogFooter className="items-center sm:justify-between"><span className="text-muted-foreground text-xs">© 2026 Yu Geunhyeok · {link(`https://${CODE}/blob/main/LICENSE`, 'AGPL-3.0')}</span><Button autoFocus onClick={onClose}>{t('close')}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
