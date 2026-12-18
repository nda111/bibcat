// What a reference says, to be looked up (the kinds as pdfcat has them: its check is this one)
export const KINDS = ['arxiv', 'preprint', 'conference', 'journal', 'book', 'thesis', 'report', 'data', 'software', 'web', 'other'] as const
export type Kind = (typeof KINDS)[number]

/** What an entry says */
export type Cited = { title: string; authors: string; year: string; venue: string; doi: string; arxiv: string }
export type Reference = Cited & {
  id: string
  /** as it'd be written in a list: its key for what's been looked up */
  text: string
  kind: Kind
  /** each author's family name, as it's kept */
  families?: string[]
  /** (words broken at a line's end: none here, it isn't read from a page) */
  broken: [string, string][]
}
