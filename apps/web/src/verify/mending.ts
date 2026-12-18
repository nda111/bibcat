// What was lost of a reference as it was read (from a PDF, mostly), seen beside the record found: hyphens at a line's end in its title, the
// particles of a surname. Both pass for the same when it's only asked whether it's that work.

const plain = (text: string) => text.replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()

// (its words as they're parted: hyphens of every kind one, a dash between words none, other marks as nothing or a space)
const parts = (title: string) => plain(title).replace(/[{}$\\'’‘`´"“”]/g, '').replace(/[‐‑‒−]/g, '-').replace(/(\p{L}|\p{N})[–—](?=\p{L}|\p{N})/gu, '$1-').replace(/[^\p{L}\p{N}-]+/gu, ' ').replace(/(?:^|\s)-+|-+(?=\s|$)/g, ' ').replace(/\s+/g, ' ').trim()
/** The title cited with its words parted as they are in the one found ("mobilefriendly": "mobile-friendly"), its capitals left; null: nothing to
 *  mend. Only where those are the same letters, and what's found doesn't run together what's parted here */
export function partedAs(cited: string, found: string): string | null {
  const a = parts(cited), b = parts(found)
  if (!a || a === b || a.replace(/[ -]/g, '') !== b.replace(/[ -]/g, '')) return null
  const gaps = (s: string) => { const out = new Set<number>(); let n = 0; for (const c of s) if (c === ' ' || c === '-') out.add(n); else n++; return out }
  const mine = gaps(a), theirs = gaps(b)
  if ([...mine].some((k) => !theirs.has(k))) return null
  const isLetter = (c: string) => /[\p{L}\p{N}]/u.test(c), own = [...cited].filter(isLetter), text = found.replace(/<[^>]+>/g, '').replace(/&amp;/g, '&')
  if (own.length !== [...text].filter(isLetter).length) return text
  let k = 0
  return [...text].map((c) => (isLetter(c) ? own[k++]! : c)).join('')
}

const PARTICLE = /^(?:van|von|vom|zu|zur|zum|af|de|del|della|dei|der|den|di|da|das|do|dos|du|la|las|le|los|el|al|bin|ibn|ter|ten|te)$/
/** Whether the family name cited is the one found cut short of its particles ("Horn": "Van Horn") */
export function isCutShort(cited: string, found: string): boolean {
  const a = plain(cited).split(/\s+/).filter(Boolean), b = plain(found).split(/\s+/).filter(Boolean), more = b.length - a.length
  return a.length > 0 && more > 0 && a.every((w, k) => w === b[more + k]) && b.slice(0, more).every((w) => PARTICLE.test(w))
}
