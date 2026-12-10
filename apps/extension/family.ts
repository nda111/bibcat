// What the CSW Studio family's apps (pdfcat, tabcat, …) can ask this extension, without it being updated for each of them (see
// .claude/tasks/10_family.md): pages at *.ghyeok.com send messages straight to it (externally_connectable), and are told where bibcat
// is; a page anywhere else can only read hello.json, to know it's there. References go between the apps' pages (#add=, asked about there).
export const PROTOCOL = 1
/** What it does, besides saying hello (no 'add': that would skip bibcat's asking, which #add= has) */
export const CAPS = ['hello'] as const
/** Who may send messages to it */
export const FAMILY = ['https://*.ghyeok.com/*']
export const isFamily = (origin = '') => /^https:\/\/([a-z0-9-]+\.)*ghyeok\.com$/.test(origin)
/** What a page anywhere may read (nothing of the user's: no settings, no address) */
export const hello = (version: string) => ({ app: 'bibcat', version, protocol: PROTOCOL, caps: [...CAPS] })
