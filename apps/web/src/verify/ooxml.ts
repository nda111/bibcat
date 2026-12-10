// What Office's files have in common (pdfcat's, for its reports)
import { zip } from '../zip'

const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
export const xml = (text: string) => text.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!)
export const OFFICE = 'http://schemas.openxmlformats.org'

export async function pack(files: Record<string, string | Blob>, type: string): Promise<Blob> {
  const parts: Blob[] = [], archive = zip((part) => void parts.push(part))
  for (const [name, content] of Object.entries(files)) await archive.add(name, typeof content === 'string' ? new Blob([HEAD + content]) : content)
  await archive.end()
  return new Blob(parts, { type })
}
export const types = (list: [string, string][], more: Record<string, string> = {}) => `<Types xmlns="${OFFICE}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${Object.entries(more).map(([ending, type]) => `<Default Extension="${ending}" ContentType="${type}"/>`).join('')}${list.map(([name, type]) => `<Override PartName="${name}" ContentType="application/vnd.openxmlformats-officedocument.${type}+xml"/>`).join('')}</Types>`
export const relations = (list: [string, string, boolean?][]) => `<Relationships xmlns="${OFFICE}/package/2006/relationships">${list.map(([kind, target, outside], i) => `<Relationship Id="rId${i + 1}" Type="${OFFICE}/officeDocument/2006/relationships/${kind}" Target="${xml(target)}"${outside ? ' TargetMode="External"' : ''}/>`).join('')}</Relationships>`

