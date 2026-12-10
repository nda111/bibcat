import { createHash } from 'node:crypto'
import { existsSync, readdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

// The published page may connect nowhere but its own site (a bibcat server's, when it's served by one), and to where references are
// looked up (see src/lookup.ts; only when that's asked for): the library can't leave the browser otherwise.
// (Only in the build: the dev server's live reload needs scripts and connections this forbids.) (pdfcat's extension's hello.json, asked
// for to know it's there (src/pdfcat.ts), needs nothing here: the browser lets a page have an extension's files whatever this says.)
const CSP = [
  "default-src 'self'", "script-src 'self' 'wasm-unsafe-eval'", // (the PDF report's font cutter)
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:", "font-src 'self' data:", "connect-src 'self' https://api.crossref.org https://api.datacite.org https://api.semanticscholar.org", "worker-src 'self'",
  "frame-src 'self' blob:", "object-src 'none'", "base-uri 'self'", "form-action 'none'",
].join('; ')

const csp: Plugin = {
  name: 'bibcat-csp',
  apply: 'build',
  transformIndexHtml: () => [
    { tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content: CSP }, injectTo: 'head-prepend' },
  ],
}

// What has it work without a network (see src/offline.js): told all the scripts and styles there are, and called anew with each build
const offline: Plugin = {
  name: 'bibcat-offline',
  apply: 'build',
  generateBundle(_, bundle) {
    const core = ['./', 'privacy.html', 'app.webmanifest', 'icons/logo.svg', ...Object.keys(bundle).filter((f) => /\.(m?js|css)$/.test(f))]
    this.emitFile({ type: 'asset', fileName: 'offline.js', source: readFileSync(here('src/offline.js'), 'utf8').replace('__VERSION__', createHash('sha256').update(core.join()).update(String(Date.now())).digest('hex').slice(0, 12)).replace('__CORE__', JSON.stringify(core)) })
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
  notices.set(key, name.startsWith('@bibcat/') ? '' : `${key}${about.license ? ` (${about.license})` : ''}\n\n${texts.join('\n\n')}`)
  for (const next of Object.keys(about.dependencies ?? {})) note(there, next)
}
for (const name of Object.keys((JSON.parse(readFileSync(here('package.json'), 'utf8')) as Package).dependencies ?? {})) note(here('.'), name)
notices.set('csl-styles', 'Citation Style Language: the IEEE and MLA styles (CC-BY-SA-3.0)\n\nhttps://github.com/citation-style-language/styles, as published (src/styles/). Licensed under the Creative Commons Attribution-ShareAlike 3.0 License: https://creativecommons.org/licenses/by-sa/3.0/.')
// (the fonts a PDF report is set in, in public/fonts with their licences: pdfcat's)
notices.set('fonts', ['Arimo', 'NotoSansKR'].map((f) => `${f === 'Arimo' ? 'Arimo' : 'Noto Sans KR'}: the fonts a PDF report is set in (OFL-1.1)\n\n${readFileSync(here(`public/fonts/${f}-LICENSE.txt`), 'utf8').trim()}`).join('\n\n'))
const told = `THIRD-PARTY NOTICES\n\nbibcat is made with the software and data below, each under its own licence.\nbibcat's own licence is another: the GNU Affero General Public License, version 3 (the file LICENSE).\nThis file is written by the build (apps/web/vite.config.ts).\n\n${[...notices].sort(([a], [b]) => a.localeCompare(b)).flatMap(([, text]) => text || []).join(`\n\n${'-'.repeat(80)}\n\n`)}\n`
for (const to of [here('../../THIRD_PARTY_NOTICES.txt'), here('public/licenses.txt')]) if (!existsSync(to) || readFileSync(to, 'utf8') !== told) writeFileSync(to, told)

export default defineConfig({
  define: { __VERSION__: JSON.stringify(JSON.parse(readFileSync(new URL('package.json', import.meta.url), 'utf8')).version), __BUILT__: JSON.stringify(new Date().toISOString()) },
  build: { rollupOptions: { input: [here('index.html'), here('privacy.html')] } },
  base: './', // works at a domain's root and under /bibcat/ alike
  plugins: [react(), tailwindcss(), csp, offline],
  // (a bibcat server's API, when one runs beside it: npm run dev, with the server on 8090, has the library synced)
  server: { port: 5174, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8090', '/login': 'http://127.0.0.1:8090', '/account': 'http://127.0.0.1:8090', '/_server': 'http://127.0.0.1:8090' } },
})
