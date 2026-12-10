// citation-js comes without types: as much of it as bibcat uses
declare module '@citation-js/core' {
  export class Cite {
    constructor(data?: unknown, options?: Record<string, unknown>)
    data: Record<string, unknown>[]
    format(as: string, options?: Record<string, unknown>): string
  }
  export const plugins: { config: { get(name: string): { templates: { add(name: string, xml: string): void; has(name: string): boolean }; locales: { add(name: string, xml: string): void } } } }
}
declare module '@citation-js/plugin-bibtex'
declare module '@citation-js/plugin-ris'
declare module '@citation-js/plugin-csl'
declare module '*.csl?raw' { const xml: string; export default xml }
