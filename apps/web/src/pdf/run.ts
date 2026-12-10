// A run of letters set somewhere (pdfcat's: see its letters.ts), as the text writer takes it
export type Rect = { x: number; y: number; w: number; h: number }
/** Letters after one another, in one font and colour */
export type Run = {
  face: number
  /** each with how far along it is (in parts of the font's size) */
  glyphs: { glyph: number; text: string; at: number }[]
  /** where the last one ends */
  end: number
  /** from parts of the size, upwards and along, to px, downwards: a, b, c, d, and where it starts */
  matrix: [number, number, number, number, number, number]
  color: [number, number, number]
  alpha: number
  clip?: Rect
  /** a space comes after it; 'open': unless what's next is right there */
  space: boolean | 'open'
}
