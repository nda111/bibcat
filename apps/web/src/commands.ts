// What can be done, each with its key: the same in every menu, and pressed without one (as pdfcat's: N new, Ctrl+O to open, P to export,
// F2 to rename, Delete or D to throw away, Ctrl+Z to undo)
import type { MenuItem } from '@corecat/ui/components/action-menu'
import { isKey, type Key } from '@corecat/ui/lib/keys'
import { CheckCheck, ShieldCheck, Copy, Download, FileUp, FolderInput, FolderMinus, FolderPlus, HardDriveUpload, LogOut, Pencil, Plus, Quote, Redo2, RotateCcw, Send, SquareArrowOutUpRight, Trash2, Undo2, UserPlus } from 'lucide-react'
import { PdfcatMark } from './icons'
import type { ComponentType } from 'react'
import { t, type TextKey } from './i18n'

type Command = { label: TextKey; icon: ComponentType<{ className?: string }>; shortcut?: string; key?: Key; also?: Key[]; destructive?: boolean }
export const COMMANDS = {
  add: { label: 'add', icon: Plus, shortcut: 'N', key: { key: 'n' } },
  import: { label: 'importInto', icon: FileUp, shortcut: 'Ctrl+O', key: { key: 'o', ctrl: true } },
  export: { label: 'exportThese', icon: Download, shortcut: 'P', key: { key: 'p' } },
  exportToDrive: { label: 'exportToDrive', icon: HardDriveUpload },
  cite: { label: 'cite', icon: Quote, shortcut: 'C', key: { key: 'c' } },
  copyCitation: { label: 'copyCitation', icon: Copy, shortcut: 'Ctrl+C', key: { key: 'c', ctrl: true } },
  open: { label: 'openFile', icon: SquareArrowOutUpRight, shortcut: 'Enter', key: { key: 'enter' } },
  selectAll: { label: 'selectAll', icon: CheckCheck, shortcut: 'Ctrl+A', key: { key: 'a', ctrl: true } },
  intoCollection: { label: 'intoCollection', icon: FolderInput },
  outOfCollection: { label: 'outOfCollection', icon: FolderMinus, shortcut: 'Shift+D', key: { key: 'd', shift: true } },
  trash: { label: 'toTrash', icon: Trash2, shortcut: 'D', key: { key: 'd' }, also: [{ key: 'delete' }], destructive: true },
  restore: { label: 'restore', icon: RotateCcw, shortcut: 'R', key: { key: 'r' } },
  erase: { label: 'eraseNow', icon: Trash2, shortcut: 'D', key: { key: 'd' }, also: [{ key: 'delete' }], destructive: true },
  rename: { label: 'rename', icon: Pencil, shortcut: 'F2', key: { key: 'f2' } },
  subcollection: { label: 'collectionSub', icon: FolderPlus, shortcut: 'Shift+N', key: { key: 'n', shift: true } },
  newCollection: { label: 'collectionNew', icon: FolderPlus, shortcut: 'Shift+N', key: { key: 'n', shift: true } },
  deleteCollection: { label: 'collectionDelete', icon: Trash2, shortcut: 'D', key: { key: 'd' }, destructive: true },
  openPdfcat: { label: 'openInPdfcat', icon: PdfcatMark, shortcut: 'Shift+Enter', key: { key: 'enter', shift: true } },
  send: { label: 'sendTo', icon: Send, shortcut: 'S', key: { key: 's' } },
  share: { label: 'shareCollection', icon: UserPlus },
  leaveShare: { label: 'shareLeave', icon: LogOut, destructive: true },
  verify: { label: 'verify', icon: ShieldCheck, shortcut: 'V', key: { key: 'v' } },
  deleteTag: { label: 'tagDelete', icon: Trash2, shortcut: 'D', key: { key: 'd' }, destructive: true },
  restoreAll: { label: 'restoreAll', icon: RotateCcw, shortcut: 'Shift+R', key: { key: 'r', shift: true } },
  emptyTrash: { label: 'emptyTrash', icon: Trash2, destructive: true },
  undo: { label: 'undo', icon: Undo2, shortcut: 'Ctrl+Z', key: { key: 'z', ctrl: true } },
  redo: { label: 'redo', icon: Redo2, shortcut: 'Ctrl+Shift+Z', key: { key: 'z', ctrl: true, shift: true }, also: [{ key: 'y', ctrl: true }] },
} satisfies Record<string, Command>
export type CommandId = keyof typeof COMMANDS

/** A menu's item for it: its words, picture and key, and what it does (none: it's off) */
export const item = (id: CommandId, run?: () => void, label?: string): MenuItem => {
  const c: Command = COMMANDS[id]
  return { label: label ?? t(c.label), icon: c.icon, shortcut: c.shortcut, key: c.key, destructive: c.destructive, run }
}
/** Whether a key pressed is this one's */
export const pressed = (e: KeyboardEvent, id: CommandId) => { const c: Command = COMMANDS[id]; return [c.key, ...(c.also ?? [])].some((k) => k && isKey(e, k)) }
