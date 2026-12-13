// Asking before something that can't be taken back at once: corecat's confirm (one dialog for the page: ConfirmHost, in App), in
// bibcat's language
import { ConfirmHost as Host, confirm } from '@corecat/ui/components/confirm'
import { currentLang, useLang } from './i18n'

export const confirmDialog = confirm
export function ConfirmHost() {
  useLang()
  return <Host lang={currentLang()} />
}
