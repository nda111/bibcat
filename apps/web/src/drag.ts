// Dragging in bibcat: corecat's (@corecat/ui/lib/drag, as tabcat and pdfcat drag): the things themselves are carried, see-through, with
// the pointer, an empty place left where they were; dropped where something takes them, they glide into where they went (or, gone from
// what's shown, into what took them: the trash, say); Escape, or let go where nothing takes them, and they glide back. One drag for the
// page: references from the list (to a collection, a folder, "not in a collection" or the trash, or, in the library's own order, between
// two rows) and collections in the sidebar (before or after another, or into it). What takes them is lit ([data-drop-into]).
import { createDrag } from '@corecat/ui/lib/drag'

/** What takes references dropped on it: an element's data-drop */
export type Drop = { kind: 'collection'; id: string } | { kind: 'unfiled' } | { kind: 'trash' }
export const dropOf = (value: string | undefined): Drop | null => {
  if (!value) return null
  const [kind, id] = value.split(' ')
  return kind === 'collection' && id ? { kind, id } : kind === 'unfiled' || kind === 'trash' ? { kind } : null
}

/** What's carried: references (by id), or collections */
export type Carried = { kind: 'items'; ids: string[] } | { kind: 'collections'; ids: string[] }
export const drag = createDrag<Carried>({ kind: (p) => p.kind })
