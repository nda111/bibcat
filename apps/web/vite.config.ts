import { createHash } from 'node:crypto'
import { existsSync, readdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import corecatUi from '@corecat/ui/vite'
import { defineConfig, type Plugin } from 'vite'

// The published page may connect nowhere but its own site, and to where references are looked up (see src/lookup.ts; only when that's
// asked for). The one frame of another site it puts in is the hub (src/hub.ts: the user's CSW Studio server is reached through it, by
// messages, never by this page itself; the library goes there only once connected): hubcat.ghyeok.com, or at a server's own site the hub
// that site names, an address not known as this is built (https:). (And a hub on this computer, for the tests: *.localhost)
// (Only in the build: the dev server's live reload needs scripts and connections this forbids.)
const CSP = [
  "default-src 'self'", "script-src 'self' 'wasm-unsafe-eval'", // (the PDF report's font cutter)
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:", "font-src 'self' data:", "connect-src 'self' https://api.crossref.org https://api.datacite.org https://api.semanticscholar.org https://api.openalex.org https://arxiv.org https://proceedings.mlr.press https://raw.githubusercontent.com/mlresearch/", "worker-src 'self'",
  "frame-src 'self' blob: https: http://*.localhost:*", "object-src 'none'", "base-uri 'self'", "form-action 'none'",
].join('; ')

const csp: Plugin = {
  name: 'bibcat-csp',
  apply: 'build',
  transformIndexHtml: () => [
    { tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content: CSP }, injectTo: 'head-prepend' },
  ],
}

// What has it work without a network (see src/offline.js): told all the scripts and styles there are, and named anew whenever what the
// build holds changes (a hash of every file it writes and of the public files, not of the time: two builds of the same code are the same)
const offline: Plugin = {
  name: 'bibcat-offline',
  apply: 'build',
  generateBundle(_, bundle) {
    const core = ['./', 'privacy.html', 'app.webmanifest', 'icons/logo.svg', 'app-logo.js', ...Object.keys(bundle).filter((f) => /\.(m?js|css)$/.test(f))]
    const held = createHash('sha256').update(core.join())
    for (const [f, o] of Object.entries(bundle).sort(([a], [b]) => a.localeCompare(b))) held.update(f).update('code' in o ? o.code : o.source)
    for (const f of ['app.webmanifest', 'icons/logo.svg', 'app-logo.js']) held.update(f).update(readFileSync(here(`public/${f}`)))
    this.emitFile({ type: 'asset', fileName: 'offline.js', source: readFileSync(here('src/offline.js'), 'utf8').replace('__VERSION__', held.digest('hex').slice(0, 12)).replace('__CORE__', JSON.stringify(core)) })
  },
}
const here = (path: string) => fileURLToPath(new URL(path, import.meta.url))

// What others wrote that's in the page: each package it's made of, with its licence (who wrote it has to be told, by most of them)
type Package = { name: string; version: string; license?: string; dependencies?: Record<string, string> }
const notices = new Map<string, string>()
function note(dir: string, name: string) {
  let at = dir
  while (!existsSync(`${at}/node_modules/${name}/package.json`)) {
    if (dirname(at) === at) return
    at = dirname(at)
  }
  const there = realpathSync(`${at}/node_modules/${name}`), about = JSON.parse(readFileSync(`${there}/package.json`, 'utf8')) as Package, key = `${about.name} ${about.version}`
  if (notices.has(key)) return
  const texts = readdirSync(there, { withFileTypes: true }).filter((f) => f.isFile()).map((f) => f.name).filter((f) => /^(licen[cs]e|copying|notice)/i.test(f) && !/\.(js|ts|json)$/i.test(f)).map((f) => readFileSync(`${there}/${f}`, 'utf8').trim())
  notices.set(key, name.startsWith('@corecat/') ? '' : `${key}${about.license ? ` (${about.license})` : ''}\n\n${texts.join('\n\n')}`)
  for (const next of Object.keys(about.dependencies ?? {})) note(there, next)
}
for (const name of Object.keys((JSON.parse(readFileSync(here('package.json'), 'utf8')) as Package).dependencies ?? {})) note(here('.'), name)
// (the fonts corecat keeps: every page's letters)
const fonts = realpathSync(['.', '..', '../..'].map((up) => here(`${up}/node_modules/@corecat/ui`)).find((at) => existsSync(at))!) + '/src/fonts'
notices.set('ui-fonts', [['archivo', 'Archivo: Latin letters'], ['pretendard', 'Pretendard: Korean']].map(([dir, what]) => `${what} (OFL-1.1)\n\n${readFileSync(`${fonts}/${dir}/OFL.txt`, 'utf8').trim()}`).join('\n\n'))
notices.set('csl-styles', 'Citation Style Language: the IEEE and MLA styles (CC-BY-SA-3.0)\n\nhttps://github.com/citation-style-language/styles, as published (src/styles/). Licensed under the Creative Commons Attribution-ShareAlike 3.0 License: https://creativecommons.org/licenses/by-sa/3.0/.')
// (the fonts a PDF report is set in, in public/fonts with their licences: pdfcat's)
notices.set('fonts', ['Arimo', 'NotoSansKR'].map((f) => `${f === 'Arimo' ? 'Arimo' : 'Noto Sans KR'}: the fonts a PDF report is set in (OFL-1.1)\n\n${readFileSync(here(`public/fonts/${f}-LICENSE.txt`), 'utf8').trim()}`).join('\n\n'))
const told = `THIRD-PARTY NOTICES\n\nbibcat is made with the software and data below, each under its own licence.\nbibcat's own licence is another: the GNU Affero General Public License, version 3 (the file LICENSE).\nThis file is written by the build (apps/web/vite.config.ts).\n\n${[...notices].sort(([a], [b]) => a.localeCompare(b)).flatMap(([, text]) => text || []).join(`\n\n${'-'.repeat(80)}\n\n`)}\n`
for (const to of [here('../../THIRD_PARTY_NOTICES.txt'), here('public/licenses.txt')]) if (!existsSync(to) || readFileSync(to, 'utf8') !== told) writeFileSync(to, told)

// The version, and the day it's dated in CHANGELOG.md (About's "updated"): not the time of the build, so that two builds of the same
// code are the same bytes (a release's build is compared with the wheel staged before it). Noon UTC is that day in nearly every time zone.
const version: string = JSON.parse(readFileSync(new URL('../../package.json', import.meta.url), 'utf8')).version
const dated = readFileSync(here('../../CHANGELOG.md'), 'utf8').match(new RegExp(`^## ${version.replace(/\./g, '\\.')} \\((\\d{4}-\\d{2}-\\d{2})\\)`, 'm'))?.[1]
const built = dated ? `${dated}T12:00:00.000Z` : new Date().toISOString()

export default defineConfig({
  define: { __VERSION__: JSON.stringify(version), __BUILT__: JSON.stringify(built) },
  build: { rollupOptions: { input: [here('index.html'), here('privacy.html')] } },
  base: './', // works at a domain's root and under /bibcat/ alike
  // (corecatUi first: React loaded once, the app's; and corecat's loading between pages in each)
  // (one copy of each of these, whether corecat comes from its release files or, while developing, its sibling folder)
  resolve: { dedupe: ['react', 'react-dom', 'radix-ui', 'motion', 'motion-dom', 'sonner', 'lucide-react', '@corecat/client'] },
  plugins: [corecatUi(), react(), tailwindcss(), csp, offline],
  server: { port: 5174, strictPort: true },
})
