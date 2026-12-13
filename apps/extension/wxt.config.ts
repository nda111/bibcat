import { readFileSync } from 'node:fs'
import { defineConfig } from 'wxt'
import { familyHooks, familyManifest } from '@corecat/extension/wxt'

// The version is the repository's one, in its root package.json (the web's, the extension's and the plugin's)
// (the manifest takes only numbers: 2.0.0-dev is 2.0.0 there, and in hello.json as the extension answers it)
const version: string = JSON.parse(readFileSync(new URL('../../package.json', import.meta.url), 'utf8')).version.replace(/-.*/, '')
// (unpacked, built for development or the tests, or to install by hand from a GitHub release (--mode hand): always the same ID,
// mlphbmgdfddbjhepeemiecogbpngaohj; the store's build has the store's own. Only the public half is kept: nothing is signed with it)
const devKey = readFileSync(new URL('./dev-key.pub', import.meta.url), 'utf8').trim()

export default defineConfig({
  zip: { artifactTemplate: 'bibcat-{{version}}-{{browser}}.zip' }, // (for the Chrome Web Store, and the release: see .github/workflows/release.yml)
  manifest: ({ mode }) => ({
    name: 'bibcat',
    version,
    description: '__MSG_extDescription__',
    default_locale: 'en',
    minimum_chrome_version: '123',
    // (made by apps/assets/icons/make.py)
    icons: { 16: 'icon/16.png', 32: 'icon/32.png', 48: 'icon/48.png', 128: 'icon/128.png' },
    action: { default_title: '__MSG_addPage__', default_icon: { 16: 'icon/16.png', 32: 'icon/32.png' } },
    // (the page in front, when the button or a menu is used on it, and nothing else; where bibcat is, kept)
    permissions: ['activeTab', 'scripting', 'contextMenus', 'storage'],
    // (bibcat's own address, to find a tab of it open; another one (bibcat at a server's own site) is asked for when it's given)
    host_permissions: ['https://bibcat.ghyeok.com/*', ...(mode === 'test' ? ['http://localhost/*', /* (IEEE's: stood in for in tests/test_extension.py) */ 'https://ieeexplore.ieee.org/*'] : [])],
    optional_host_permissions: ['https://*/*', 'http://*/*'],
    // (the CSW Studio apps' pages, family protocol 1: corecat's. Neither asks the user for anything)
    ...familyManifest(mode),
    ...((mode === 'test' || mode === 'development' || mode === 'hand') && { key: devKey }),
  }),
  hooks: familyHooks('bibcat', version),
})
