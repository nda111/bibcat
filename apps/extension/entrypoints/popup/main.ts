// The toolbar button: what bibcat would take from this page (a paper; a PDF, with its file; pdfcat's documents, those checked), into
// which collection, added with a click (the tab in front stays in front); and where bibcat is
import { address, collections, DEFAULT_ADDRESS, filesOfPage, givenOf, hand, normalized, readPage, type Found, type Given } from '../../bibcat'
import { link, linkedIn, originOf } from '../../linked'

const ko = navigator.language.startsWith('ko')
const TEXT: Record<string, [string, string]> = {
  looking: ['Looking at this page…', '이 페이지를 살피는 중…'], addPage: ['Add to bibcat', 'bibcat에 추가'], where: ['Where bibcat is', 'bibcat 주소'],
  address: [`bibcat.ghyeok.com, or your own server's address`, 'bibcat.ghyeok.com 또는 직접 운영하는 서버 주소'], into: ['Add to', '추가할 곳'], library: ['The library (no collection)', '라이브러리 (컬렉션 없음)'],
  nothing: ['This page can’t be read (a browser page, say).', '이 페이지는 읽을 수 없습니다(브라우저 자체 페이지 등).'],
  byDoi: ['Found by its DOI', 'DOI로 찾음'], byArxiv: ['Found by its arXiv number', 'arXiv 번호로 찾음'], byPage: ['From what the page says of itself', '페이지 정보로 만듦'],
  pdf: ['A PDF: added with its file', 'PDF: 파일과 함께 추가'], pdfcat: ['pdfcat: the documents to add', 'pdfcat: 추가할 문서'], all: ['All', '전체'],
  adding: ['Adding…', '추가하는 중…'], fetching: ['Getting the PDF…', 'PDF 받는 중…'], handing: ['Handing to bibcat…', 'bibcat에 넘기는 중…'], noFile: ['Added to bibcat without its file: %n', '파일 없이 bibcat에 추가했습니다: %n개'], added: ['Added to bibcat: %n', 'bibcat에 추가했습니다: %n개'], failed: ['Nothing was added.', '추가하지 못했습니다.'],
  linked: ['Linked addresses: %n', '연결된 주소: %n개'], manage: ['Manage…', '관리…'],
}
const say = (k: string) => TEXT[k]![ko ? 1 : 0]
for (const el of document.querySelectorAll<HTMLElement>('[data-t]')) el.textContent = say(el.dataset.t!)

const field = document.querySelector<HTMLInputElement>('#address')!, button = document.querySelector<HTMLButtonElement>('#add')!, card = document.querySelector<HTMLElement>('#found')!
const status = document.querySelector<HTMLElement>('#status')!
field.value = await address()
field.placeholder = DEFAULT_ADDRESS
field.addEventListener('change', async () => {
  // (kept first: the browser's question about the address may close this window)
  let to = ''
  try { to = field.value.trim() ? normalized(field.value) : '' } catch { field.value = await address(); return }
  await browser.storage.sync.set({ address: to })
  field.value = await address()
  // (to find a tab of it that's open, rather than open another each time: asked once, for that address only; a server of one's own, linked
  // too (see linked.ts), so that the family's apps there may ask this extension where bibcat is)
  if (to && originOf(to)) { if (await link(originOf(to)).catch(() => false)) await showLinked() }
  else if (to) await browser.permissions.request({ origins: [`${new URL(to).origin}/*`] }).catch(() => false)
})

// The addresses of one's own linked with the family's apps (linked.ts: in link.html, or bibcat's own here): how many, and the settings,
// where they're undone and more are found (setup.html)
async function showLinked() {
  document.querySelector('#linked-n')!.textContent = say('linked').replace('%n', String((await linkedIn()).length))
}
document.querySelector('#manage')!.addEventListener('click', () => void browser.runtime.sendMessage({ type: 'setup' }).finally(() => window.close()))
await showLinked()

// Into which collection: bibcat's, one under another (as the last chosen, kept), in bibcat's own pull-down
const kept = (await browser.storage.local.get('into')).into as string | undefined
const all = await collections().catch(() => [])
const choices: { value: string; label: string; depth: number }[] = [{ value: '', label: say('library'), depth: 0 }]
const tree = (parent: string | null, depth: number) => { for (const c of all.filter((x) => x.parent === parent).sort((a, b) => a.name.localeCompare(b.name))) { choices.push({ value: c.id, label: c.name, depth }); tree(c.id, depth + 1) } }
tree(null, 0)
const into = { value: all.some((c) => c.id === kept) ? kept! : '' }
const pick = document.querySelector<HTMLButtonElement>('#into')!, list = document.querySelector<HTMLUListElement>('#into-list')!
let active = 0
const render = () => {
  document.querySelector('#into-name')!.textContent = choices.find((c) => c.value === into.value)?.label ?? ''
  list.replaceChildren(...choices.map((c, k) => {
    const li = Object.assign(document.createElement('li'), { textContent: c.label, role: 'option' })
    li.style.paddingLeft = `${8 + c.depth * 14}px`
    li.setAttribute('aria-selected', String(c.value === into.value))
    if (k === active) li.dataset.active = ''
    li.addEventListener('pointerenter', () => { active = k; light() })
    li.addEventListener('click', () => choose(c.value))
    return li
  }))
}
// (the one the keys or the pointer are on: marked, the list as it is)
const light = () => [...list.children].forEach((li, k) => { if (k === active) (li as HTMLElement).dataset.active = ''; else delete (li as HTMLElement).dataset.active })
const opened = (on: boolean) => { list.classList.toggle('open', on); pick.setAttribute('aria-expanded', String(on)); if (on) { active = Math.max(0, choices.findIndex((c) => c.value === into.value)); render(); list.focus() } }
const choose = (value: string) => { into.value = value; void browser.storage.local.set({ into: value }); opened(false); render(); pick.focus() }
pick.addEventListener('click', () => opened(!list.classList.contains('open')))
list.addEventListener('keydown', (e) => {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); active = (active + (e.key === 'ArrowDown' ? 1 : -1) + choices.length) % choices.length; light(); list.children[active]?.scrollIntoView({ block: 'nearest' }) }
  else if (e.key === 'Enter') { e.preventDefault(); choose(choices[active]!.value) }
  else if (e.key === 'Escape') { e.preventDefault(); opened(false); pick.focus() }
})
document.addEventListener('pointerdown', (e) => { if (!(e.target as Element).closest('.pick')) opened(false) })
render()

// (the tab in front; or, opened as a page with ?tab=, that one: how the tests use it)
const asked = Number(new URLSearchParams(location.search).get('tab'))
const [tab] = asked ? [await browser.tabs.get(asked)] : await browser.tabs.query({ active: true, currentWindow: true })
const [done] = tab?.id ? await browser.scripting.executeScript({ target: { tabId: tab.id }, func: readPage }).catch(() => []) : []
const found = done?.result as Found | undefined
const checked = new Set<string>()
if (!found) card.innerHTML = `<small>${say('nothing')}</small>`
else if (found.kind === 'pdfcat') {
  // pdfcat's documents, each to be checked (all at once; Shift: those between too)
  const head = document.createElement('label'), every = Object.assign(document.createElement('input'), { type: 'checkbox', checked: true })
  head.className = 'row head'; head.append(every, say('pdfcat'))
  const list = document.createElement('div'); list.className = 'docs'
  const boxes = found.docs.map((d) => {
    checked.add(d.id)
    const row = document.createElement('label'), box = Object.assign(document.createElement('input'), { type: 'checkbox', checked: true }), name = document.createElement('span'), pages = document.createElement('small')
    row.className = 'row'; name.textContent = d.name; pages.textContent = `${d.pages}p`
    row.append(box, name, pages); list.append(row)
    return box
  })
  let last = -1
  boxes.forEach((box, k) => box.addEventListener('click', (e) => {
    if (e.shiftKey && last >= 0) for (let j = Math.min(last, k); j <= Math.max(last, k); j++) boxes[j]!.checked = box.checked
    last = k
    sync()
  }))
  every.addEventListener('change', () => { for (const b of boxes) b.checked = every.checked; sync() })
  const sync = () => {
    checked.clear()
    found.docs.forEach((d, k) => { if (boxes[k]!.checked) checked.add(d.id) })
    every.checked = checked.size === found.docs.length
    every.indeterminate = checked.size > 0 && checked.size < found.docs.length
    button.disabled = !checked.size
  }
  card.replaceChildren(head, list)
  button.disabled = false
} else {
  const b = document.createElement('b'), small = document.createElement('small')
  b.textContent = found.kind === 'pdf' ? found.name : found.title || found.doi || found.arxiv || ''
  small.textContent = found.kind === 'pdf' ? (found.doi ? `${say('pdf')} · ${found.doi}` : say('pdf')) : found.doi ? `${say('byDoi')} · ${found.doi}` : found.arxiv ? `${say('byArxiv')} · ${found.arxiv}` : say('byPage')
  card.replaceChildren(b, small)
  button.disabled = false
}
button.addEventListener('click', async () => {
  if (!found || !tab?.id) return
  button.disabled = true
  status.textContent = say('adding')
  let given: Given[] = [], fileless = false
  if (found.kind === 'paper') given = [givenOf(found)]
  else {
    status.textContent = say('fetching')
    const [files] = await browser.scripting.executeScript({ target: { tabId: tab.id }, func: filesOfPage, args: [found.kind === 'pdfcat' ? [...checked] : null, found.kind === 'pdf' ? { url: found.url, name: found.name } : {}] }).catch(() => [])
    const what = found.kind === 'pdf' ? (found.doi ?? (found.arxiv && `arXiv:${found.arxiv}`)) : undefined
    given = (files?.result ?? []).map((f) => ({ files: [f], ...(what && { what }) }))
    // (its file couldn't be had (the site wouldn't give it again): the reference, by what identifies it, without)
    if (!given.length && what) { given = [{ what }]; fileless = true }
  }
  status.textContent = say('handing')
  // (bibcat's answer, or a minute and a half on: none)
  const handed = (items: Given[]) => Promise.race([hand(items, into.value || undefined, tab.id).catch(() => 0), new Promise<number>((r) => setTimeout(() => r(0), 90_000))])
  let n = given.length ? await handed(given) : 0, bare = fileless
  // (with its file it didn't go: without, by what identifies it)
  if (!n && given.some((g) => g.files?.length && g.what)) { bare = true; n = await handed(given.filter((g) => g.what).map((g) => ({ what: g.what }))) }
  status.textContent = n ? say(bare ? 'noFile' : 'added').replace('%n', String(n)) : say('failed')
  status.dataset.done = n ? 'ok' : 'failed'
  button.disabled = false
  // (added: said a moment, then the window's gone)
  if (n) setTimeout(async () => {
    // (as the button's window it's closed so; opened as a page of its own, its tab is)
    const self = await browser.tabs.getCurrent().catch(() => undefined)
    if (self?.id) await browser.tabs.remove(self.id)
    else window.close()
  }, 700)
})
