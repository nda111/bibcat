import { readFileSync } from 'node:fs'
import { defineConfig } from 'wxt'
import { FAMILY, hello } from './family'

const version: string = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')).version
// (unpacked, built for development or the tests, or to install by hand from a GitHub release (--mode hand: tools/release.py): always the
// same ID, mlphbmgdfddbjhepeemiecogbpngaohj, which pages there may be told (<app>:ext-id:bibcat); the store's build has the store's own.
// Only the public half is kept: nothing is signed with it)
const devKey = readFileSync(new URL('./dev-key.pub', import.meta.url), 'utf8').trim()

export default defineConfig({
  zip: { artifactTemplate: 'bibcat-{{version}}-{{browser}}.zip' },
  manifest: ({ mode }) => ({
    name: 'bibcat',
    description: '__MSG_extDescription__',
    default_locale: 'en',
    minimum_chrome_version: '123',
    // (made by apps/assets/icons/make.py)
    icons: { 16: 'icon/16.png', 32: 'icon/32.png', 48: 'icon/48.png', 128: 'icon/128.png' },
    action: { default_title: '__MSG_addPage__', default_icon: { 16: 'icon/16.png', 32: 'icon/32.png' } },
    // (the page in front, when the button or a menu is used on it, and nothing else; where bibcat is, kept)
    permissions: ['activeTab', 'scripting', 'contextMenus', 'storage'],
    // (bibcat's own address, to find a tab of it open; another one (a server of one's own) is asked for when it's given)
    host_permissions: ['https://bibcat.ghyeok.com/*', ...(mode === 'test' ? ['http://localhost/*', /* (IEEE's: stood in for in tests/test_extension.py) */ 'https://ieeexplore.ieee.org/*', 'https://mine.example/*' /* (a server of one's own, linked: the browser can't be asked in the tests) */] : [])],
    optional_host_permissions: ['https://*/*', 'http://*/*'],
    // (the family's apps: see family.ts. Neither asks the user for anything.)
    externally_connectable: { matches: [...FAMILY, ...(mode === 'test' || mode === 'development' ? ['http://localhost/*'] : [])] },
    // (the settings: the linked addresses (setup.html))
    options_ui: { page: 'setup.html', open_in_tab: true },
    web_accessible_resources: [{ resources: ['hello.json', 'link.html'], matches: ['<all_urls>'] }],
    ...((mode === 'test' || mode === 'development' || mode === 'hand') && { key: devKey }),
  }),
  hooks: {
    'build:publicAssets': (_wxt, files) => void files.push({ relativeDest: 'hello.json', contents: JSON.stringify(hello(version)) }),
  },
})
