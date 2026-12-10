// The extension's settings: the addresses of one's own linked with the family's apps (see linked.ts, setup/linked-list.ts). Where bibcat is
// stays in the button's window.
import { look, render } from './linked-list'

const say = (name: string) => browser.i18n.getMessage(name as never)
document.documentElement.lang = browser.i18n.getUILanguage()
for (const e of document.querySelectorAll<HTMLElement>('[data-say]')) e.textContent = say(e.dataset.say!)
document.title = say('settings')

window.addEventListener('focus', () => void render())
browser.storage.onChanged.addListener(() => void render())
void render()
// (come for the linked addresses, from the button's menu: there; to find more, too. Open already, it's only the hash that changes)
const come = () => {
  if (location.hash === '#find') void look()
  if (location.hash === '#linked' || location.hash === '#find') document.querySelector('#linked')!.scrollIntoView({ block: 'center' })
}
window.addEventListener('hashchange', come)
come()
