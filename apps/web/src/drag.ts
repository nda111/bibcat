// References dragged by the pointer (not the browser's drag and drop, which has its own picture and its own ways): the rows themselves
// lifted from the list follow it (several: a stack, and how many), and whatever it's over that takes them is marked (`[data-drop]`:
// a collection, a folder, the trash...). Where it's let go, that one's told. Nothing on the page is selected meanwhile.

/** What takes references dropped on it: an element's data-drop */
export type Drop = { kind: 'collection'; id: string } | { kind: 'unfiled' } | { kind: 'trash' }
export const dropOf = (value: string | undefined): Drop | null => {
  if (!value) return null
  const [kind, id] = value.split(' ')
  return kind === 'collection' && id ? { kind, id } : kind === 'unfiled' || kind === 'trash' ? { kind } : null
}

let ghost: HTMLElement | null = null, grip = { x: 0, y: 0 }, lit: HTMLElement | null = null
/** Lifted: `rows` (the first where the pointer took it, at `x`, `y`), or, without them, a chip saying `label` */
function lift(x: number, y: number, count: number, label: string, rows: HTMLElement[]) {
  document.documentElement.classList.add('dragging')
  getSelection()?.removeAllRanges()
  ghost = document.createElement('div')
  ghost.dataset.dragGhost = ''
  ghost.className = 'pointer-events-none fixed top-0 left-0 z-[60]'
  // (lifted a little, inside what follows the pointer)
  const lifted = document.createElement('div')
  lifted.className = 'relative origin-top-left'
  ghost.append(lifted)
  const first = rows[0]
  if (first) {
    const box = first.getBoundingClientRect()
    grip = { x: x - box.left, y: y - box.top }
    rows.slice(0, 3).forEach((row, k) => {
      const copy = row.cloneNode(true) as HTMLElement
      // (a picture of it: nothing in it is taken for what it shows, a row, a place to drop, a section)
      for (const el of [copy, ...copy.querySelectorAll<HTMLElement>('*')]) for (const name of [...el.getAttributeNames()]) if (/^data-(item|collection-row|section|drop|folder|cell|number)$|^id$|^aria-current$/.test(name)) el.removeAttribute(name)
      copy.setAttribute('aria-hidden', 'true')
      Object.assign(copy.style, { position: 'absolute', left: `${k * 5}px`, top: `${k * 5}px`, width: `${box.width}px`, margin: '0', zIndex: String(3 - k), opacity: k ? String(0.75 - k * 0.2) : '1' })
      copy.className += ' bg-card shadow-lg ring-1 ring-black/5'
      lifted.append(copy)
    })
    if (count > 1) {
      const badge = Object.assign(document.createElement('span'), { className: 'absolute -top-2 -left-2 z-10 grid h-5 min-w-5 place-items-center rounded-full bg-primary px-1.5 text-[11px] font-semibold text-primary-foreground shadow', textContent: String(count) })
      lifted.append(badge)
    }
  } else {
    grip = { x: -14, y: -10 }
    lifted.className += ' rounded-full bg-primary px-3 py-1 text-xs font-medium whitespace-nowrap text-primary-foreground shadow-lg'
    lifted.textContent = label.replace('{n}', String(count))
  }
  document.body.append(ghost)
  lifted.animate([{ transform: 'none', opacity: 0.6 }, { transform: 'scale(1.02) rotate(-1deg)', opacity: 1 }], { duration: 160, easing: 'ease-out', fill: 'forwards' })
}
export function follow(x: number, y: number, count: number, label: string, rows: HTMLElement[] = []) {
  if (!ghost) lift(x, y, count, label, rows)
  ghost!.style.transform = `translate(${x - grip.x}px, ${y - grip.y}px)`
}
/** What's under the pointer that takes them (marked so), if anything */
export function over(x: number, y: number): { el: HTMLElement; drop: Drop } | null {
  const el = document.elementFromPoint(x, y)?.closest<HTMLElement>('[data-drop]') ?? null, drop = dropOf(el?.dataset.drop)
  if (el !== lit) {
    if (lit) delete lit.dataset.over
    lit = drop ? el : null
    if (lit) lit.dataset.over = ''
  }
  return el && drop ? { el, drop } : null
}
export function done() {
  document.documentElement.classList.remove('dragging')
  if (lit) delete lit.dataset.over
  lit = null
  const old = ghost
  ghost = null
  old?.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 140, easing: 'ease-in', fill: 'forwards' }).finished.then(() => old.remove(), () => old.remove())
}
