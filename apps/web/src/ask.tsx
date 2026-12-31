// askcat in bibcat (corecat 1.13's CommandWindow, one design in every app): askcat's cat sits at the bottom right, wearing bibcat's
// mortarboard; a click on it, or ⌘K / Ctrl+K, opens the window about what's picked, else the part of the library open (a collection, a
// tag, the trash, unfiled), else the library, with a few things to ask. A card's references are marked in the list while it waits.
// "Ask askcat" in a reference's details and in the menu of those picked opens the same window about them. It asks before any change
// (bibcat's tools: a card, all, part or none), and each change is one step to undo. Nothing is drawn where askcat can't answer here (no
// askcat on the server, turned off, or not for this account); without a model yet, the window says so (askcat's Settings).
import type { AskPart } from '@corecat/client'
import { createAsk, PageToolError, servePageTools } from '@corecat/client'
import { AskcatMark, CommandWindow, openCommand, type CommandSuggestion, type PreviewCard, type ScopeItem } from '@corecat/ui/ask'
import { ChevronRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useConn } from './hub'
import { currentLang, t, useLang } from './i18n'
import { authorsOf, yearOf, type Item, type Library } from './library'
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
