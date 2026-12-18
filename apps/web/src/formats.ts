// References read from and written to the formats other programs use (BibTeX, RIS, CSL-JSON), and cited in a style, by citation-js
import { Cite, plugins } from '@citation-js/core'
import '@citation-js/plugin-bibtex'
import '@citation-js/plugin-csl'
import '@citation-js/plugin-ris'
import ieee from './styles/ieee.csl?raw'
import mla from './styles/modern-language-association.csl?raw'
import { nameParts } from './verify/names'
import { clean, webLink, type Collection, type Csl, type Item, type Name } from './library'

const csl = plugins.config.get('@csl')
csl.templates.add('ieee', ieee)
csl.templates.add('mla', mla)

/** The styles there are to cite in (apa, vancouver and harvard1 come with citation-js) */
export const STYLES = [
  { value: 'apa', label: 'APA' }, { value: 'ieee', label: 'IEEE' }, { value: 'mla', label: 'MLA' },
  { value: 'harvard1', label: 'Harvard' }, { value: 'vancouver', label: 'Vancouver' },
] as const
export type Style = (typeof STYLES)[number]['value']

export type Format = 'bibtex' | 'ris' | 'enw' | 'csl' | 'bibcat'
export const FORMATS: { value: Format; label: string; ext: string; type: string }[] = [
  { value: 'bibcat', label: 'bibcat', ext: 'bibcat.json', type: 'application/json' },
  { value: 'bibtex', label: 'BibTeX', ext: 'bib', type: 'application/x-bibtex' },
  { value: 'ris', label: 'RIS', ext: 'ris', type: 'application/x-research-info-systems' },
  { value: 'enw', label: 'EndNote', ext: 'enw', type: 'application/x-endnote-refer' },
  { value: 'csl', label: 'CSL-JSON', ext: 'json', type: 'application/vnd.citationstyles.csl+json' },
]

/** References in a file's text, of whichever of those formats it is (none found: []) */
export function parse(text: string): Csl[] {
  const trimmed = text.trim()
  if (!trimmed) return []
  if (isEnw(trimmed)) return readEnw(trimmed).map((i) => i.csl)
  try {
    // (CSL-JSON: read as JSON first; citation-js takes it as objects)
    const json = trimmed.startsWith('[') || trimmed.startsWith('{')
    const found = json ? new Cite(JSON.parse(trimmed)).data : new Cite(trimmed, { forceType: guess(trimmed) }).data
    return found.map((c) => clean(c as Csl))
  } catch (e) {
    console.warn(e)
    return []
  }
}
const guess = (text: string) => text.startsWith('@') ? '@bibtex/text' : /^TY {2}- /m.test(text) ? '@ris/file' : undefined

// ---- bibcat's own file: the references with what bibcat keeps of them (tags, notes) and the collections they're in, one in another
// (what's attached isn't in it: files are kept apart)
export type LibraryFile = { format: 'bibcat-library'; version: 1; collections: { id: string; name: string; parent: string | null }[]; items: { csl: Csl; tags?: string[]; note?: string; collections?: string[] }[] }
/** A reference in a file to be imported, with the collections it's in there (the file's own ids: see `collections`) */
export type Incoming = { csl: Csl; tags: string[]; note: string; collections: string[] }
export type Read = { items: Incoming[]; collections: LibraryFile['collections'] }
// ---- EndNote's tagged text (.enw): a reference a paragraph, each line a tag (%T the title, %A an author...)
const ENW_TYPES: Record<string, string> = {
  'Journal Article': 'article-journal', 'Conference Proceedings': 'paper-conference', 'Conference Paper': 'paper-conference', Book: 'book', 'Edited Book': 'book',
  'Book Section': 'chapter', Thesis: 'thesis', Report: 'report', 'Web Page': 'webpage', 'Electronic Article': 'article', Dataset: 'dataset', 'Computer Program': 'software', Patent: 'patent', Manuscript: 'manuscript',
}
const isEnw = (text: string) => /^%0 /m.test(text) && /^%T /m.test(text)
function readEnw(text: string): Incoming[] {
  return text.split(/\r?\n\s*\r?\n(?=%)/).map((block) => {
    const csl: Csl = { type: 'article-journal' }, tags: string[] = [], authors: Name[] = [], editors: Name[] = []
    const name = (v: string): Name => (v.includes(',') ? { family: v.split(',')[0]!.trim(), given: v.split(',').slice(1).join(',').trim() } : { literal: v })
    for (const line of block.split(/\r?\n/)) {
      const m = /^%(\S)\s+(.*)$/.exec(line.trim())
      if (!m) continue
      const [, tag, v] = m as unknown as [string, string, string]
      switch (tag) {
        case '0': csl.type = ENW_TYPES[v] ?? 'article'; break
        case 'T': csl.title = v; break
        case 'A': authors.push(name(v)); break
        case 'E': editors.push(name(v)); break
        case 'D': { const y = /\d{4}/.exec(v)?.[0]; if (y) csl.issued = { 'date-parts': [[Number(y)]] }; break }
        case 'J': case 'B': csl['container-title'] ??= v; break
        case 'V': csl.volume = v; break
        case 'N': csl.issue = v; break
        case 'P': csl.page = v.replace(/\s*[-–]+\s*/, '-'); break
        case 'I': csl.publisher = v; break
        case 'C': csl['publisher-place'] = v; break
        case 'R': csl.DOI = v.replace(/^https?:\/\/(dx\.)?doi\.org\//i, ''); break
        case 'U': csl.URL = v; break
        case 'X': csl.abstract = v; break
        case '@': if (v.replace(/[^\dX]/gi, '').length >= 10) csl.ISBN = v; else csl.ISSN = v; break // (an ISSN has 8 digits, an ISBN 10 or 13)
        case 'K': tags.push(...v.split(/[;\n]/).map((x) => x.trim()).filter(Boolean)); break
      }
    }
    if (authors.length) csl.author = authors
    if (editors.length) csl.editor = editors
    return { csl: clean(csl), tags, note: '', collections: [] }
  }).filter((i) => i.csl.title)
}
function writeEnw(items: Item[]) {
  const type = (t: string) => Object.entries(ENW_TYPES).find(([, v]) => v === t)?.[0] ?? 'Generic'
  const name = (n: Name) => n.literal ?? [n.family, n.given].filter(Boolean).join(', ')
  return items.map(({ csl, tags }) => [
    `%0 ${type(csl.type)}`, csl.title && `%T ${csl.title}`, ...(csl.author ?? []).map((a) => `%A ${name(a)}`), ...(csl.editor ?? []).map((a) => `%E ${name(a)}`),
    csl.issued?.['date-parts']?.[0]?.[0] && `%D ${csl.issued['date-parts'][0][0]}`, csl['container-title'] && `%${csl.type === 'article-journal' ? 'J' : 'B'} ${csl['container-title']}`,
    csl.volume && `%V ${csl.volume}`, csl.issue && `%N ${csl.issue}`, csl.page && `%P ${csl.page}`, csl.publisher && `%I ${csl.publisher}`, csl['publisher-place'] && `%C ${String(csl['publisher-place'])}`,
    csl.DOI && `%R ${csl.DOI}`, csl.URL && `%U ${csl.URL}`, csl.ISBN && `%@ ${csl.ISBN}`, csl.abstract && `%X ${csl.abstract}`, tags.length && `%K ${tags.join('; ')}`,
  ].filter(Boolean).join('\n')).join('\n\n') + '\n'
}

/** What a file has: bibcat's own, with its collections; or references in any of the formats */
export function read(text: string): Read {
  const trimmed = text.trim()
  if (isEnw(trimmed)) return { collections: [], items: readEnw(trimmed) }
  if (trimmed.startsWith('{')) {
    try {
      const file = JSON.parse(trimmed) as Partial<LibraryFile>
      if (file.format === 'bibcat-library' && Array.isArray(file.items)) {
        const collections = (file.collections ?? []).filter((c) => c && typeof c.id === 'string' && typeof c.name === 'string')
        return {
          collections,
          items: file.items.filter((i) => i?.csl).map((i) => ({ csl: clean(i.csl), tags: (i.tags ?? []).filter((x) => typeof x === 'string'), note: typeof i.note === 'string' ? i.note : '', collections: (i.collections ?? []).filter((id) => collections.some((c) => c.id === id)) })),
        }
      }
    } catch { /* not bibcat's: another JSON */ }
  }
  return { collections: [], items: parse(text).map(named).map((csl) => ({ csl, tags: [], note: '', collections: [] })) }
}
/** Surnames whole: "Grant Van Horn" comes as given "Grant Van", family "Horn" */
function named(csl: Csl): Csl {
  const whole = (n: Name): Name => {
    if (!n.given || !n.family || n['non-dropping-particle'] || n.family.includes(' ')) return n
    const { given, family } = nameParts(`${n.given} ${n.family}`)
    return family.endsWith(` ${n.family}`) && given ? { ...n, given, family } : n
  }
  return { ...csl, ...(csl.author && { author: csl.author.map(whole) }), ...(csl.editor && { editor: csl.editor.map(whole) }) }
}
/** bibcat's own file of them: with the collections they're in (and those those are in) */
function library(items: Item[], all: Map<string, Collection>): LibraryFile {
  const used = new Set<string>()
  const up = (id: string | null) => { for (let c = id ? all.get(id) : undefined; c && !used.has(c.id); c = c.parent ? all.get(c.parent) : undefined) used.add(c.id) }
  for (const i of items) for (const c of i.collections) up(c)
  return {
    format: 'bibcat-library', version: 1,
    collections: [...used].map((id) => all.get(id)!).map(({ id, name, parent }) => ({ id, name, parent: parent && used.has(parent) ? parent : null })),
    items: items.map((i) => ({ csl: i.csl, ...(i.tags.length && { tags: i.tags }), ...(i.note && { note: i.note }), ...(i.collections.length && { collections: i.collections.filter((c) => used.has(c)) }) })),
  }
}

/** Each as CSL with an id citation-js can make a key of */
const asData = (items: Item[]) => items.map((i) => ({ ...i.csl, id: i.id }))

export function write(items: Item[], as: Format, collections: Map<string, Collection> = new Map()): string {
  if (as === 'bibcat') return JSON.stringify(library(items, collections), null, 2)
  if (as === 'enw') return writeEnw(items)
  if (as === 'csl') return JSON.stringify(items.map((i) => ({ ...i.csl, id: keyOf(i) })), null, 2)
  const cite = new Cite(asData(items))
  return as === 'bibtex' ? cite.format('bibtex', { format: 'text' }) : cite.format('ris', { format: 'text' })
}
/** What it's cited by in BibTeX: the first author's family name, the year, the title's first word (as Zotero makes them) */
export function keyOf(i: Item) {
  const name = (i.csl.author?.[0]?.family ?? i.csl.author?.[0]?.literal ?? 'anon').toLowerCase().normalize('NFKD').replace(/[^a-z0-9\p{L}]/gu, '')
  const year = i.csl.issued?.['date-parts']?.[0]?.[0] ?? ''
  const word = (i.csl.title ?? '').toLowerCase().split(/\s+/).find((w) => w.length > 3 && !/^(the|and|with|from|for|that|this)$/.test(w))?.replace(/[^a-z0-9\p{L}]/gu, '') ?? ''
  return `${name}${year}${word}`
}

/** As a bibliography in a style: as text and as HTML (pasted where formatting is kept, italics and all) */
// (in English, whatever the page's language: the words styles put between names and parts are the references' own language's, which is
// English for most; CSL's Korean puts 와/과 between English names)
export function cite(items: Item[], style: Style) {
  // (ids of its own: citation-js puts them in the HTML as they are)
  const cite = new Cite(items.map((i, k) => ({ ...i.csl, id: `i${k}` }))), options = { template: style, lang: 'en-US' }
  return { text: cite.format('bibliography', { ...options, format: 'text' }).trim(), html: onlyStyled(cite.format('bibliography', { ...options, format: 'html' })) }
}
const TAGS = new Set(['DIV', 'SPAN', 'I', 'B', 'SUP', 'SUB', 'A']), STYLED = ['font-variant', 'font-style', 'font-weight', 'text-decoration', 'vertical-align']
/** A bibliography's HTML with only what the styles need, for the page and the clipboard: any other tag is taken out, its text kept (of a
 *  script or a style, nothing), and any other attribute; a link goes to a web address only */
export function onlyStyled(html: string): string {
  const { body } = new DOMParser().parseFromString(html, 'text/html')
  for (const el of body.querySelectorAll('script, style, template, iframe, noscript, svg, math, textarea, title')) el.remove()
  for (const el of [...body.querySelectorAll('*')]) {
    if (!TAGS.has(el.tagName)) { el.replaceWith(...el.childNodes); continue }
    const cls = [...el.classList].filter((c) => /^csl-[a-z-]+$/.test(c)).join(' '), to = el.tagName === 'A' ? webLink(el.getAttribute('href')) : undefined
    const css = STYLED.map((p) => [p, (el as HTMLElement).style.getPropertyValue(p)]).filter(([, v]) => v && /^[a-z -]+$/.test(v)).map(([p, v]) => `${p}:${v}`).join(';')
    for (const { name } of [...el.attributes]) el.removeAttribute(name)
    if (cls) el.setAttribute('class', cls)
    if (css) el.setAttribute('style', css)
    if (to) { el.setAttribute('href', to); el.setAttribute('target', '_blank'); el.setAttribute('rel', 'noopener noreferrer') }
  }
  return body.innerHTML
}
/** As cited in the text: (He et al., 2016), [1] */
export function citeInText(items: Item[], style: Style) {
  return new Cite(asData(items)).format('citation', { template: style, lang: 'en-US', format: 'text' })
}
