import { cn } from 'cn'
import { useLayoutEffect, useRef, type ReactNode } from 'react'

/** Text in one line that, too long for its room, fades out at its end (no dots), and only then */
export function FadeText({ children, className }: { children: ReactNode; className?: string }) {
  const el = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    const span = el.current!
    const look = () => { if (span.scrollWidth > span.clientWidth + 1) span.dataset.over = ''; else delete span.dataset.over }
    look()
    const seen = new ResizeObserver(look)
    seen.observe(span)
    return () => seen.disconnect()
  })
  return <span ref={el} className={cn('fades-out block min-w-0', className)}>{children}</span>
}
