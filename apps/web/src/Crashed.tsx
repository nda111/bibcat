// When the page breaks while it draws (as a reference with a field it couldn't show once broke the list): said so, instead of an empty
// page, with the last change undone if there's one (what was just done may be what broke it), or the page loaded again
import { Button } from '@corecat/ui/components/button'
import { RotateCcw, RotateCw, TriangleAlert } from 'lucide-react'
import { Component, type ReactNode } from 'react'
import { t } from './i18n'
import { lastStepAt, undo } from './library'

// (when the app last drew without breaking: a change made after it is what may have broken it, and only such a one is offered to undo)
let drawnAt = Date.now()
export const drawn = () => { drawnAt = Date.now() }

export class Crashed extends Component<{ children: ReactNode }, { error: Error | null; round: number; undoable: boolean }> {
  state = { error: null as Error | null, round: 0, undoable: false }
  static getDerivedStateFromError(error: Error) { return { error, undoable: lastStepAt() >= drawnAt } }
  componentDidCatch(error: Error) { console.error(error) }
  render() {
    const { error, round, undoable } = this.state
    if (!error) return <div key={round} className="contents">{this.props.children}</div>
    const again = () => this.setState({ error: null, round: round + 1 })
    return (
      <div data-crashed role="alert" className="bg-background flex h-dvh items-center justify-center p-6">
        <div className="flex max-w-md flex-col items-center gap-3 text-center">
          <TriangleAlert className="text-destructive size-8" />
          <h1 className="text-lg font-semibold">{t('crashed')}</h1>
          <p className="text-muted-foreground text-sm break-keep">{t('crashedText')}</p>
          <code className="bg-muted text-muted-foreground max-w-full truncate rounded px-2 py-1 text-xs" title={String(error.message)}>{String(error.message).slice(0, 160)}</code>
          <div className="mt-2 flex flex-wrap justify-center gap-2">
            {undoable && <Button data-crash-undo onClick={() => { undo(); again() }}><RotateCcw /> {t('crashedUndo')}</Button>}
            <Button variant="outline" onClick={() => location.reload()}><RotateCw /> {t('crashedReload')}</Button>
          </div>
        </div>
      </div>
    )
  }
}
