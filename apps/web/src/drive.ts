// What's done with the person's files on the server (corecat's one drive; dbcat shows them): one attached to a reference, from this computer
// or picked there; taken off; brought back from the trash; references written to a file there. Asked in corecat's dialogs, every app's.
import { pickFile, pickFolder } from '@corecat/ui/drive'
import { toast } from 'sonner'
import { t } from './i18n'
import { changeItems, keepFile, libraryStore, type Attachment, type Item } from './library'
import { connected, DEFAULT_FOLDER, files, hasStorage, placed, placing, sendFiles } from './sync'

const add = (id: string, added: Attachment[]) => changeItems([id], (i) => ({ files: [...i.files, ...added.filter((a) => !i.files.some((f) => f.hash === a.hash || (a.node && f.node === a.node)))] }))
const failed = (e: unknown) => { console.warn('drive:', e); toast.error(t('driveFailed')) }

/** Files of this computer attached to a reference: connected, put in the person's files where they say (called off: not attached); else
 *  kept here, and sent once there's a server (or to one that hasn't such files yet, the 2.0 way: sync.ts). Not known which it is, as it
 *  isn't reached just now: kept here too, not asked */
export async function attach(id: string, chosen: File[]) {
  if (!chosen.length) return
  const one = chosen.length === 1 ? chosen[0]! : null
  const ask = connected() && !!(await Promise.race([hasStorage(), new Promise<null>((r) => setTimeout(r, 4000, null))]))
  const to = ask ? await pickFolder({ name: one?.name, start: DEFAULT_FOLDER, title: t('attachWhere'), ok: t('attachHere') }) : null
  if (ask && !to) return
  const kept = await Promise.all(chosen.map(keepFile))
  if (to) for (const a of kept) placing.add(a.hash)
  add(id, kept)
  if (to) {
    void sendFiles() // (those on their way said to be)
    for (const [k, a] of kept.entries()) {
      // (not able to just now: it's sent later on, with the others that wait)
      try { placed(a.hash, await files.upload(chosen[k]!, { ...to.upload, ...(one ? {} : { name: chosen[k]!.name }), type: chosen[k]!.type || undefined })) } catch (e) { failed(e) }
      placing.delete(a.hash)
    }
  }
  void sendFiles()
}

/** PDFs in the person's files, picked there, attached to a reference */
export async function attachFromDrive(id: string) {
  const got = await pickFile({ type: 'application/pdf', several: true, title: t('attachFromDrive'), ok: t('attachPicked') })
  if (!got?.length) return
  // (a locked one: what's in it is known only with the vault's key, which bibcat doesn't ask for)
  const open = got.filter((n) => !n.locked && n.sha256)
  if (open.length < got.length) toast.error(t('attachLocked'))
  if (!open.length) return
  add(id, open.map((n) => ({ hash: n.sha256!, name: n.name, size: n.size ?? 0, node: n.id })))
  const title = String(libraryStore.get().items.get(id)?.csl.title ?? '')
  await Promise.all(open.map((n) => files.use(n.id, id, title))).catch(failed)
  void sendFiles()
}

/** Taken off a reference. Its file stays in the person's files; used nowhere else, it may go to the trash there too, if they say so (not
 *  offered for one that was there before it was attached: `linked`) */
export async function detach(item: Item, a: Attachment, mine: boolean) {
  const same = (f: Attachment) => (a.node ? f.node === a.node : f.hash === a.hash)
  changeItems([item.id], (i) => ({ files: i.files.filter((f) => !same(f)) }))
  if (!a.node || !mine || !connected()) return
  const node = a.node, left = await files.unuse(node, item.id).catch(() => null)
  if (!left || left.left || a.linked) return
  toast(t('detached', { name: a.name }), {
    duration: 8_000,
    action: {
      label: t('detachTrash'),
      onClick: () => void (async () => {
        // (attached again meanwhile, by an undo, say: left alone)
        if ([...libraryStore.get().items.values()].some((i) => i.files.some((f) => f.node === node))) return
        // (the server, putting in order where the files are used as another page asks it to, may take that use away between these two: none
        // left, and not in the trash. Once more, then)
        let trashed = false
        for (let n = 0; n < 5 && !trashed; n++) {
          await files.use(node, item.id, String(item.csl.title ?? ''))
          const now = await files.unuse(node, item.id, true)
          trashed = now.trashed
          if (now.left) break
        }
        toast(t(trashed ? 'detachTrashed' : 'detachUsed', { name: a.name }))
      })().catch(failed),
    },
  })
}

export const bringBack = (a: Attachment) => files.restore(a.node!).then(() => sendFiles()).catch(failed)

/** A file written into the person's files, where they say */
export async function saveToDrive(text: string, name: string, type: string) {
  const to = await pickFolder({ name, title: t('exportToDrive'), ok: t('exportHere') })
  if (!to) return
  try {
    const n = await files.upload(new Blob([text], { type }), { ...to.upload, type })
    toast.success(t('exportedTo', { name: n.name }))
  } catch (e) { failed(e) }
}
