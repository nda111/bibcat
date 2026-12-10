// The family's apps at addresses of the user's own (a server of one's own, say), which can't be named in the manifest as *.ghyeok.com is
// (see family.ts): each is linked by the user once, in link.html (or, bibcat's own server, when its address is saved in the popup). It's
// allowed then, and bridge.ts is put in its pages, which hands on what they ask (the same as what *.ghyeok.com asks directly) and the answers.
// (As pdfcat's extension has it: its linked.ts.)

/** An address's origin, if it's one that may be linked: a web page's, and not *.ghyeok.com's (which needs no link) */
export function originOf(address: string) {
  try {
    const { protocol, origin } = new URL(address)
    return /^https?:$/.test(protocol) && !/^https:\/\/([a-z0-9-]+\.)*ghyeok\.com$/.test(origin) ? origin : ''
  } catch { return '' }
}
/** (match patterns have no port: the bridge is in all of that host's pages, and says what's asked only for an origin linked) */
export const patternOf = (origin: string) => { const { protocol, hostname } = new URL(origin); return `${protocol}//${hostname}/*` }

export const linkedIn = async () => ((await browser.storage.local.get('linked')) as { linked?: string[] }).linked ?? []

export async function putBridges(origins: string[]) {
  const id = 'bridge'
  if ((await browser.scripting.getRegisteredContentScripts({ ids: [id] })).length) await browser.scripting.unregisterContentScripts({ ids: [id] })
  if (origins.length) await browser.scripting.registerContentScripts([{ id, js: ['bridge.js'], matches: [...new Set(origins.map(patternOf))], runAt: 'document_start', persistAcrossSessions: true }])
}
/** Kept as linked, its site being allowed already */
export async function keep(origin: string) {
  const all = await linkedIn(), ignored = await ignoredIn()
  // (linked by hand: no longer ignored, were it so)
  if (ignored.includes(origin)) await browser.storage.local.set({ ignored: ignored.filter((o) => o !== origin) })
  if (all.includes(origin)) return
  await browser.storage.local.set({ linked: [...all, origin] })
  await putBridges([...all, origin])
}
/** (right after a click: the browser asks then) */
export async function link(origin: string) {
  if (!origin || !(await browser.permissions.request({ origins: [patternOf(origin)] }))) return false
  await keep(origin)
  return true
}
export async function unlink(origin: string) {
  const all = (await linkedIn()).filter((o) => o !== origin)
  await browser.storage.local.set({ linked: all })
  await putBridges(all)
  // (the site isn't given up while another of its ports is linked, nor while it's where bibcat is: a tab of it is looked for)
  const { address } = (await browser.storage.sync.get('address')) as { address?: string }
  const kept = [...all, ...(address ? [originOf(address)].filter(Boolean) : [])]
  if (!kept.some((o) => patternOf(o) === patternOf(origin))) await browser.permissions.remove({ origins: [patternOf(origin)] }).catch(() => {})
}

// ---- finding them: each server of the family's apps says which of them are on its computer, at /.well-known/csw-studio.json
// (each app writes itself into ~/.csw-studio/apps/ as it starts; any of them serves all that's there: see .claude/tasks/12_family_find.md,
// and apps/server/bibcat_server/family.py). Asked of the servers known already (the linked ones), so one that's linked shows the rest on its computer.
export type Found = { origin: string; app: string; version?: string }
type Said = { apps?: { app?: string; version?: string; address?: string; port?: number; scheme?: string }[] }

export const ignoredIn = async () => ((await browser.storage.local.get('ignored')) as { ignored?: string[] }).ignored ?? []
export async function ignore(origin: string) {
  await browser.storage.local.set({ ignored: [...new Set([...(await ignoredIn()), origin])] })
}
export async function find(): Promise<Found[]> {
  const [linked, ignored] = await Promise.all([linkedIn(), ignoredIn()]), found = new Map<string, Found>()
  await Promise.all([...new Set(linked)].map(async (asked) => {
    try {
      const said = (await (await fetch(new URL('/.well-known/csw-studio.json', asked), { signal: AbortSignal.timeout(4000), cache: 'no-store' })).json()) as Said
      for (const one of said.apps ?? []) {
        // (where it says it is, if it knows (behind a proxy it may not); else at a port of the same host)
        const there = one.address ?? (one.port ? `${one.scheme ?? new URL(asked).protocol.slice(0, -1)}://${new URL(asked).hostname}:${one.port}` : '')
        const origin = originOf(there)
        if (origin && one.app && !linked.includes(origin) && !ignored.includes(origin)) found.set(origin, { origin, app: String(one.app), version: one.version })
      }
    } catch { /* not there, or not one that says */ }
  }))
  return [...found.values()]
}
