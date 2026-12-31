// askcat in bibcat (corecat 1.13's CommandWindow, one design in every app): askcat's cat sits at the bottom right, wearing bibcat's
// mortarboard; a click on it, or ⌘K / Ctrl+K, opens the window about what's picked, else the part of the library open (a collection, a
// tag, the trash, unfiled), else the library, with a few things to ask. A card's references are marked in the list while it waits.
// "Ask askcat" in a reference's details and in the menu of those picked opens the same window about them. It asks before any change
// (bibcat's tools: a card, all, part or none), and each change is one step to undo. Nothing is drawn where askcat can't answer here (no
// askcat on the server, turned off, or not for this account); without a model yet, the window says so (askcat's Settings).
import type { AskPart } from '@corecat/client'
import { addPageView, createAsk, PageToolError, servePageTools } from '@corecat/client'
import { AskcatMark, CommandWindow, openCommand, type CommandSuggestion, type PreviewCard, type ScopeItem } from '@corecat/ui/ask'
import { ChevronRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useConn } from './hub'
import { currentLang, t, useLang } from './i18n'
import { authorsOf, yearOf, type Attachment, type Item, type Library } from './library'
import type { Col } from './ItemList'
import type { Cond, Query } from './tools'
import type { Section } from './Sidebar'

export const ask = createAsk('bibcat')

// (asked once for each account signed in here; a box that can answer: askcat there, on, for this account)
const known = new Map<string, Promise<boolean>>()
export function useAskReady(): boolean {
  const conn = useConn(), who = conn.hub.server && conn.hub.user ? `${conn.hub.server} ${conn.hub.user.id}` : ''
  const [ready, setReady] = useState(false)
  useEffect(() => {
    if (!who) { setReady(false); return }
    let live = true
    // (not reached is asked again next time: only an answer is kept)
    if (!known.has(who)) known.set(who, ask.status().then((s) => s.ready || s.why === 'no-model', () => { known.delete(who); return false }))
    void known.get(who)!.then((r) => live && setReady(r))
    return () => { live = false }
  }, [who])
  return ready
}

const MOST_TEXT = 6000
/** A reference as askcat reads it: what it says of itself, its id in bibcat (for bibcat's tools), and its abstract */
function textOf(i: Item, abstract = true): string {
  const c = i.csl
  const lines = [
    String(c.title || t('untitled')),
    authorsOf(c) && `Authors: ${authorsOf(c)}`,
    [yearOf(c), c['container-title'] || c['event-title'], c.type].filter(Boolean).join(', '),
    c.DOI && `DOI: ${c.DOI}`,
    i.tags.length ? `Tags: ${i.tags.join(', ')}` : '',
    `bibcat id: ${i.id}`,
    abstract && c.abstract ? `Abstract: ${String(c.abstract)}` : '',
    abstract && i.note ? `Note: ${i.note}` : '',
  ]
  return lines.filter(Boolean).join('\n')
}

/** What the box is about: one reference (its text, its PDFs on the server), or several (their details, a list) */
export function partsOf(items: Item[]): AskPart[] {
  if (items.length === 1) {
    const i = items[0]!
    const pdfs = i.files.filter((f) => f.node).slice(0, 3).map((f): AskPart => ({ kind: 'file', node: f.node!, label: f.name }))
    return [{ kind: 'text', text: textOf(i).slice(0, MOST_TEXT), label: String(i.csl.title || t('untitled')).slice(0, 60) }, ...pdfs]
  }
  let text = ''
  for (const i of items) { const one = textOf(i, false); if (text.length + one.length > MOST_TEXT * 4) break; text += (text ? '\n\n' : '') + one }
  return [{ kind: 'text', text, label: t('askReferencesN', { n: String(items.length) }) }]
}

/** In a reference's details: a button opening the command window about it */
export function AskAbout({ item }: { item: Item }) {
  const ready = useAskReady(); useLang()
  if (!ready) return null
  return (
    <button type="button" data-ask-about onClick={() => askAboutItems([item])}
      className="corecat-ask bg-card hover:border-primary/45 group/ask flex items-center gap-2.5 rounded-md border px-3 py-2 text-left transition-colors duration-200 hover:bg-[var(--ask-selected)]">
      <AskcatMark className="text-primary size-4 shrink-0" />
      <span className="flex min-w-0 flex-1 flex-col"><span className="text-sm font-medium">{t('askAbout')}</span><span className="text-muted-foreground truncate text-xs">{t('askAboutSays')}</span></span>
      <ChevronRight className="text-muted-foreground size-4 shrink-0 transition-transform duration-200 group-hover/ask:translate-x-0.5" />
    </button>
  )
}

// ---------- the command window (corecat 1.13): askcat's cat at the bottom right, wearing bibcat's mortarboard; ⌘K / Ctrl+K ----------
/** bibcat's mortarboard, worn on the cat's head (in bibcat's green) */
const MORTARBOARD = (
  <g>
    <path d="M41 27 L41 35 Q60 43 79 35 L79 27 Z" fill="#0f5a2d" />
    <path d="M60 11 L96 23 L60 35 L24 23 Z" fill="#17703a" stroke="#0f5a2d" strokeWidth="1.5" strokeLinejoin="round" />
    <circle cx="60" cy="23" r="2.2" fill="#e8b830" />
    <path d="M60 23 L90 26 L90 40" stroke="#e8b830" strokeWidth="2" strokeLinecap="round" fill="none" />
    <path d="M87.5 40 L92.5 40 L91.5 47 L88.5 47 Z" fill="#e8b830" />
  </g>
)

function pathOf(library: Library, id: string): string {
  const names: string[] = [], seen = new Set<string>()
  for (let c = library.collections.get(id); c && !seen.has(c.id); c = c.parent ? library.collections.get(c.parent) : undefined) { seen.add(c.id); names.unshift(c.name) }
  return names.join('/')
}

/** What the window may be about, the first chosen: those picked, else the part of the library open, else the library */
export function scopesOf(library: Library, picked: Item[], section: Section): ScopeItem[] {
  const out: ScopeItem[] = []
  if (picked.length) {
    out.push({ id: 'picked', of: 'picked', needs: ['items'], label: picked.length === 1 ? t('askScopeOne') : t('askScopePicked', { n: String(picked.length) }),
      items: picked.slice(0, 8).map((i) => ({ id: i.id, label: String(i.csl.title || t('untitled')) })), more: Math.max(0, picked.length - 8), context: partsOf(picked) })
  }
  if (section.kind === 'collection' && library.collections.has(section.id)) {
    const path = pathOf(library, section.id)
    out.push({ id: `collection:${section.id}`, of: 'place', label: path, context: [{ kind: 'text', label: path, text: `The collection open in bibcat: "${path}" (bibcat collection id: ${section.id}), with those inside it.` }] })
  } else if (section.kind === 'tag') {
    out.push({ id: `tag:${section.tag}`, of: 'place', label: t('askScopeTag', { tag: section.tag }), context: [{ kind: 'text', label: section.tag, text: `The references in bibcat with the tag "${section.tag}".` }] })
  } else if (section.kind === 'trash') {
    out.push({ id: 'trash', of: 'place', label: t('askScopeTrash'), context: [{ kind: 'text', label: t('askScopeTrash'), text: "bibcat's trash." }] })
  } else if (section.kind === 'unfiled') {
    out.push({ id: 'unfiled', of: 'place', label: t('askScopeUnfiled'), context: [{ kind: 'text', label: t('askScopeUnfiled'), text: 'The references in bibcat that are in no collection.' }] })
  }
  out.push({ id: 'library', of: 'app', label: t('askScopeLibrary'), context: [{ kind: 'text', label: t('askScopeLibrary'), text: 'The whole bibcat library.' }] })
  return out
}

/** A few things to ask, for what it's about */
export function suggestionsOf(scope: ScopeItem | null): CommandSuggestion[] {
  const say = (k: Parameters<typeof t>[0]) => ({ label: t(k), prompt: t(k) })
  if (scope?.of === 'picked') return [say('askDoCheck'), say('askDoFill'), say('askDoSummary'), say('askDoBibtex')]
  // (splitting into collections inside it: a collection's only, not a tag's, the trash's or the unfiled)
  if (scope?.of === 'place') return [...(scope.id.startsWith('collection:') ? [say('askDoOrganize')] : []), say('askDoTwice'), say('askDoNoPdf')]
  return [say('askDoOrganizeAll'), say('askDoTwiceAll'), say('askDoRecent')]
}

/** What a card would change, marked in the list till the card is gone: by a rule for their rows, so rows drawn later (scrolled to, the
 *  list redrawn) are marked too (app.css's look for [data-ask-marked]) */
function preview(card: PreviewCard) {
  if (!card.marks.length) return () => {}
  const style = document.createElement('style')
  style.dataset.askMarks = ''
  style.textContent = `:is(${card.marks.map((id) => `[data-item="${CSS.escape(id)}"]`).join(',')}) { box-shadow: inset 3px 0 0 #6495ed; background-color: color-mix(in oklab, #6495ed 12%, transparent); }`
  document.head.append(style)
  return () => style.remove()
}

/** askcat in bibcat: the cat, and the window it opens (only where askcat can answer) */
export function BibcatCommand({ library, picked, section }: { library: Library; picked: () => Item[]; section: Section }) {
  const ready = useAskReady(); useLang(); const lang = currentLang(), account = useConn().hub.user?.id
  if (!ready) return null
  return <CommandWindow app="bibcat" ask={ask} lang={lang} account={account} item={{ at: 'head', svg: MORTARBOARD }}
    scope={() => scopesOf(library, picked(), section)} suggestions={suggestionsOf} preview={preview} />
}

/** The window opened about these references (their menu's "Ask askcat") */
export const askAboutItems = (items: Item[]) => openCommand({ scope: scopesOf({ items: new Map(), collections: new Map(), stubs: new Map(), refused: new Map() }, items, { kind: 'all' })[0] })

// ---------- the tools only a page can answer (corecat 1.13's page tools): citing in a style, by citation-js ----------
const STYLE_IDS = ['apa', 'ieee', 'mla', 'harvard1', 'vancouver'] as const
const plain = (s: string) => s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/\s+/g, ' ').trim()
/** A reference as askcat names it (as the server's tools take it): its id, the start of one (6 letters or more, no other's), or its title */
function itemSaid(lib: Library, said: string): Item | undefined {
  said = said.trim().replace(/^["'`]+|["'`]+$/g, '')
  const exact = lib.items.get(said)
  if (exact) return exact
  const live = [...lib.items.values()]
  if (said.length >= 6) { const by = live.filter((i) => i.id.startsWith(said)); if (by.length === 1) return by[0] }
  const title = plain(said), by = title ? live.filter((i) => !i.trashed && plain(String(i.csl.title || '')) === title) : []
  return by.length === 1 ? by[0] : undefined
}
let serving = false
/** Answered by this page while it's open (the server asks an open page of the account's) */
export function servePageToolsOnce(library: () => Library) {
  if (serving) return
  serving = true
  servePageTools('bibcat', {
    tools: {
      cite: {
        run: async (args) => {
          const ids = Array.isArray(args.ids) ? args.ids.map(String) : [], style = String(args.style ?? 'apa')
          if (!ids.length || ids.length > 200) throw new PageToolError('bad-args', 'Give 1 to 200 ids.')
          if (!(STYLE_IDS as readonly string[]).includes(style)) throw new PageToolError('bad-args', `style is one of: ${STYLE_IDS.join(', ')}.`)
          const lib = library(), items = ids.map((id) => itemSaid(lib, id))
          const missing = ids.filter((_, k) => !items[k])
          if (missing.length) throw new PageToolError('not-found', `No reference has the id ${missing[0]}. Use bibcat_find or bibcat_list first.`)
          const { cite, citeInText } = await import('./formats')
          const these = items as Item[], s = style as (typeof STYLE_IDS)[number]
          return { data: { style, bibliography: cite(these, s).text, ...(args.in_text ? { in_text: citeInText(these, s) } : {}) } }
        },
      },
    },
  })
}

// ---------- askcat's view tools (corecat 1.13): what the person's own open page shows, changed at once, no card, no undo step ----------
/** Where the page is: the section, and the search, filter, those picked and the one open in it (Back and Forward go between them) */
export type Place = { section: Section; query: string; advanced: Query | null; picked: string[]; look: string | null }
/** The page as the view tools see it, drawn last */
export type PageNow = {
  library: Library; place: Place; shown: Item[]; title: string
  move: (to: Partial<Place>) => void; sortBy: (by: Col, down: boolean) => void; open: (file: Attachment) => Promise<void>
}
const SORTS: Partial<Record<string, Col>> = { title: 'title', authors: 'authors', year: 'year', venue: 'source', added: 'added', type: 'type', order: 'num' }
const titleOf = (i: Item) => String(i.csl.title || t('untitled'))
/** A collection as askcat names it: its id, its path ("A/B"), or a name only one has */
function collectionSaid(lib: Library, said: string): string | undefined {
  said = said.trim()
  if (lib.collections.has(said)) return said
  const all = [...lib.collections.values()], low = said.toLowerCase()
  const byPath = all.filter((c) => pathOf(lib, c.id).toLowerCase() === low)
  if (byPath.length === 1) return byPath[0]!.id
  const byName = all.filter((c) => c.name.toLowerCase() === low)
  return byName.length === 1 ? byName[0]!.id : undefined
}
const itemsSaid = (lib: Library, ids: unknown) => {
  const said = Array.isArray(ids) ? ids.map(String) : typeof ids === 'string' ? [ids] : []
  if (!said.length) throw new PageToolError('bad-args', 'Give the references\' ids.')
  const items = said.map((s) => itemSaid(lib, s)), missing = said.filter((_, k) => !items[k])
  if (missing.length) throw new PageToolError('not-found', `No reference has the id ${missing[0]}. Use bibcat_find or bibcat_list first.`)
  return items as Item[]
}
/** After a move: drawn, then what's shown now, in a few words and its first titles */
const drawn = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)))
async function shownNow(page: () => PageNow, lead?: string) {
  await drawn()
  const p = page(), first = p.shown.slice(0, 5).map((i) => `${titleOf(i)} (${yearOf(i.csl) || 'n.d.'})`)
  return `${lead ? lead + ' ' : ''}${p.shown.length} reference${p.shown.length === 1 ? '' : 's'} shown in ${p.title}${first.length ? ': ' + first.join('; ') + (p.shown.length > 5 ? '; …' : '') : '.'}`
}
/** Where these are all shown: here if they are, else all references (or the trash) with no search */
const whereShown = (p: PageNow, items: Item[]): Partial<Place> => items.every((i) => p.shown.some((s) => s.id === i.id)) ? {} :
  { section: { kind: items.every((i) => i.trashed) ? 'trash' : 'all' }, query: '', advanced: null }

/** The page's view tools, while it's open (the function given back takes them away) */
export function addViews(page: () => PageNow): () => void {
  const offs = [
    addPageView({ name: 'search', about: "Search what bibcat's page shows (the collection open, or the whole library) by words, as its search box does, and show the matches.",
      params: { type: 'object', properties: { q: { type: 'string', description: 'The words; empty clears the search' }, everywhere: { type: 'boolean', description: 'Search the whole library, not only the collection open' } }, required: ['q'] },
      done: { en: 'Searched for "{q}"', ko: '"{q}" 검색했어요' },
      run: async (a) => {
        const p = page(), q = String(a.q ?? '').trim()
        p.move({ query: q, advanced: null, picked: [], look: null, ...(a.everywhere ? { section: { kind: 'all' } } : {}) })
        return shownNow(page)
      } }),
    addPageView({ name: 'open_reference', about: "Show a reference of the library on bibcat's page: picked, with its details open; pdf opens its PDF too.",
      params: { type: 'object', properties: { id: { type: 'string', description: "The reference's id, as bibcat_find gives it (or its title)" }, pdf: { type: 'boolean', description: 'Open its PDF as well' } }, required: ['id'] },
      done: { en: 'Opened a reference', ko: '참고문헌을 열었어요' },
      run: async (a) => {
        const p = page(), [item] = itemsSaid(p.library, a.id)
        p.move({ ...whereShown(p, [item!]), picked: [item!.id], look: item!.id })
        let pdf = ''
        if (a.pdf) {
          const file = item!.files.find((f) => /\.pdf$/i.test(f.name)) ?? item!.files[0]
          if (file) { await p.open(file); pdf = ' Its PDF is opened.' } else pdf = ' It has no PDF.'
        }
        await drawn()
        return `"${titleOf(item!)}" shown with its details.${pdf}`
      } }),
    addPageView({ name: 'open_collection', about: "Go to a collection on bibcat's page, or to all references, those in no collection, a tag's, or the trash.",
      params: { type: 'object', properties: { collection: { type: 'string', description: "The collection's name, path (\"A/B\") or id; or all, unfiled, trash, or #tag" } }, required: ['collection'] },
      done: { en: 'Opened {collection}', ko: '{collection} 열었어요' },
      run: async (a) => {
        const p = page(), said = String(a.collection ?? '').trim(), low = said.toLowerCase()
        let section: Section
        if (low === 'all' || low === 'library') section = { kind: 'all' }
        else if (low === 'unfiled' || low === 'trash') section = { kind: low }
        else if (said.startsWith('#')) section = { kind: 'tag', tag: said.slice(1) }
        else { const id = collectionSaid(p.library, said); if (!id) throw new PageToolError('not-found', `No one collection is called ${said}. Use bibcat_collections for their names.`); section = { kind: 'collection', id } }
        p.move({ section, query: '', advanced: null, picked: [], look: null })
        return shownNow(page)
      } }),
    addPageView({ name: 'filter_by', about: "Show only the references on bibcat's page with a tag, of some years, by an author, in a venue, of a type, or with or without a PDF (within the collection open), as its advanced search does; clear shows all again.",
      params: { type: 'object', properties: {
        tag: { type: 'string' }, year_from: { type: 'integer' }, year_to: { type: 'integer' },
        author: { type: 'string', description: "Words of an author's name" }, venue: { type: 'string', description: 'Words of the journal, conference or publisher' },
        type: { type: 'string', description: 'A CSL type, as article-journal or paper-conference' }, pdf: { type: 'string', enum: ['with', 'without'] },
        clear: { type: 'boolean', description: 'Take the filter away' } } },
      done: { en: 'Filtered the list', ko: '목록을 걸러 봤어요' },
      run: async (a) => {
        const p = page()
        if (a.clear) { p.move({ advanced: null }); return shownNow(page, 'Filter cleared.') }
        if (a.author && a.venue) throw new PageToolError('bad-args', 'Filter by author or by venue, one at a time.')
        const more: Cond[] = [], n = (k: string) => `${k}${more.length}`
        if (a.tag) more.push({ id: n('tag'), kind: 'tag', tag: String(a.tag).replace(/^#/, '') })
        if (a.year_from || a.year_to) more.push({ id: n('year'), kind: 'year', from: a.year_from ? String(a.year_from) : '', to: a.year_to ? String(a.year_to) : '' })
        if (a.type) more.push({ id: n('type'), kind: 'type', type: String(a.type) })
        if (a.pdf === 'with' || a.pdf === 'without') more.push({ id: n('files'), kind: 'files', files: a.pdf })
        if (p.place.section.kind === 'collection') more.push({ id: n('collection'), kind: 'collection', collection: p.place.section.id })
        const text = String(a.author ?? a.venue ?? '')
        if (!text && !more.some((c) => c.kind !== 'collection')) throw new PageToolError('bad-args', 'Give what to filter by.')
        p.move({ advanced: { text, field: a.author ? 'authors' : a.venue ? 'source' : 'any', regex: false, more }, query: '', picked: [], look: null })
        return shownNow(page)
      } }),
    addPageView({ name: 'sort_by', about: "Sort the list on bibcat's page by title, authors, year, venue, date added, type, or the library's own order.",
      params: { type: 'object', properties: { by: { type: 'string', enum: Object.keys(SORTS) }, order: { type: 'string', enum: ['asc', 'desc'], description: 'asc (if not said) or desc' } }, required: ['by'] },
      done: { en: 'Sorted by {by}', ko: '{by} 순으로 정렬했어요' },
      run: async (a) => {
        const by = SORTS[String(a.by)]
        if (!by) throw new PageToolError('bad-args', `by is one of: ${Object.keys(SORTS).join(', ')}.`)
        page().sortBy(by, a.order === 'desc')
        return shownNow(page, `Sorted by ${String(a.by)}${a.order === 'desc' ? ', descending' : ''}.`)
      } }),
    addPageView({ name: 'select', about: "Pick references on bibcat's page, as a click (and Shift or Ctrl) does: what's asked next is about them, and the skills for picked references apply.",
      params: { type: 'object', properties: { ids: { type: 'array', items: { type: 'string' }, description: "The references' ids, as bibcat_find gives them (none: pick none)" }, add: { type: 'boolean', description: 'Add them to those picked already' } }, required: ['ids'] },
      done: { en: 'Picked references', ko: '참고문헌을 골랐어요' },
      run: async (a) => {
        const p = page()
        if (Array.isArray(a.ids) && !a.ids.length) { p.move({ picked: [], look: null }); await drawn(); return 'None picked.' }
        const items = itemsSaid(p.library, a.ids), ids = [...new Set([...(a.add ? p.place.picked : []), ...items.map((i) => i.id)])]
        p.move({ ...whereShown(p, items), picked: ids, look: ids.length === 1 ? ids[0]! : null })
        await drawn()
        return `${ids.length} picked: ${items.slice(0, 5).map(titleOf).join('; ')}${items.length > 5 ? '; …' : ''}.`
      } }),
  ]
  return () => offs.forEach((off) => off())
}
