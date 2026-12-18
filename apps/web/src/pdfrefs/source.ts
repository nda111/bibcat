// A PDF's text, piece by piece with where it is (pdf.js), as pdfcat reads it for its list of references (pdfcat/apps/web/src/pdf/source.ts)
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs'
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'

export type TextPiece = { text: string; x: number; y: number; width: number; size: number; /** clockwise, in degrees */ angle: number; font: string; bold: boolean; italic: boolean; endsLine: boolean }

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

/** The pages of a PDF, each as its text's pieces and its height: from `from` (counted from the end, if negative) to its end */
export async function pagesOf(bytes: ArrayBuffer, from = -12): Promise<{ pieces: TextPiece[]; height: number }[]> {
  const task = pdfjs.getDocument({ data: new Uint8Array(bytes) }), doc = await task.promise
  try {
    const first = from < 0 ? Math.max(1, doc.numPages + from + 1) : from + 1, out: { pieces: TextPiece[]; height: number }[] = []
    for (let n = first; n <= doc.numPages; n++) {
      const page = await doc.getPage(n), viewport = page.getViewport({ scale: 1 }), content = await page.getTextContent()
      out.push({
        height: viewport.height,
        pieces: content.items.flatMap((item) => {
          if (!('str' in item) || (!item.str && !item.hasEOL)) return []
          const [a, b, , , e, f] = pdfjs.Util.transform(viewport.transform, item.transform) as number[]
          return [{ text: item.str, x: e!, y: f!, width: item.width, size: item.height || Math.hypot(a!, b!), angle: (Math.atan2(b!, a!) * 180) / Math.PI, font: '', bold: false, italic: false, endsLine: item.hasEOL }]
        }),
      })
      page.cleanup()
    }
    return out
  } finally {
    void task.destroy()
  }
}
