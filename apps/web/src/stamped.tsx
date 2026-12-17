// References whose title is only arXiv's stamp ("arXiv:2508.10104v1 [cs.CV] 13 Aug 2025": another program took it for the title): said so
// where they're seen, and put right by their number, all one step to undo.
import { Button } from '@corecat/ui/components/button'
import { Spinner } from '@corecat/ui/components/spinner'
import { Wand2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { t } from './i18n'
import { changeItems, type Csl, type Item } from './library'
import { asRegistered, stampOf } from './lookup'

export const isStamped = (i: Item) => !i.trashed && !!stampOf(i.csl.title)
/** Each looked up by its arXiv number, and what's registered put over it; those not found are left as they are, and that's said */
export async function putRight(items: Item[]) {
  const found = new Map<string, Csl>(), queue = [...items]
  await Promise.all(Array.from({ length: 4 }, async () => { for (let i = queue.shift(); i; i = queue.shift()) { const csl = await asRegistered(i.csl); if (csl) found.set(i.id, csl) } }))
  if (found.size) { changeItems([...found.keys()], (i) => ({ csl: { ...i.csl, ...found.get(i.id)! } })); toast.success(t('stampRight', { n: String(found.size) })) }
  if (found.size < items.length) toast.error(t('stampNot', { n: String(items.length - found.size) }))
}
/** The button for it */
export function PutRight({ items, label }: { items: Item[]; label?: string }) {
  const [busy, setBusy] = useState(false)
  return <Button size="sm" variant="outline" data-put-right disabled={busy} onClick={() => { setBusy(true); void putRight(items).finally(() => setBusy(false)) }}>{busy ? <Spinner /> : <Wand2 />} {label ?? t('stampDo')}</Button>
}
