// strands.ts's work, away from the page: a second of it would hold everything else up
import { fieldOf } from './strands'

self.onmessage = (e: MessageEvent<{ id: number; works: Parameters<typeof fieldOf>[0]; centre: string; n: number }>) => {
  const { id, works, centre, n } = e.data
  try { self.postMessage({ id, field: fieldOf(works, centre, n) }) } catch (err) { self.postMessage({ id, error: String(err) }) }
}
