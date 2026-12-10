import { cn } from 'cn'
import { useId } from 'react'
import logo from '../../assets/icons/logo.svg'
import pdfcatLogo from '../../assets/icons/pdfcat.svg' // (pdfcat's own, as it has it)

/** The cat of the family, in whatever colour it's given (bibcat's green, as a rule) */
export const Logo = ({ className }: { className?: string }) => <span aria-hidden className={cn('inline-block bg-current', className)} style={{ mask: `url("${logo}") center / contain no-repeat` }} />

/** pdfcat's cat (where pdfcat is meant: opening a PDF in it), grey as the other icons by it are */
export const PdfcatMark = ({ className }: { className?: string }) => <span aria-hidden className={cn('bg-muted-foreground inline-block shrink-0', className ?? 'size-4')} style={{ mask: `url("${pdfcatLogo}") center / contain no-repeat` }} />

/** A language: 가 and A */
export function LanguageIcon({ className }: { className?: string }) {
  const id = useId()
  const GA = 'M2 3.5h7.2c0 4.6-2.3 7.8-7 9.6M13 1.8v13.4M13 7.6h3'
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden>
      <mask id={id} maskUnits="userSpaceOnUse" x="0" y="0" width="24" height="24">
        <rect width="24" height="24" fill="#fff" stroke="none" />
        <path d={GA} stroke="#000" strokeWidth={5.4} />
      </mask>
      <path mask={`url(#${id})`} d="M10.4 22.6 16.6 8.6 22.8 22.6M12.6 18h8" />
      <path d={GA} />
    </svg>
  )
}

// (formats' marks, as pdfcat has them)
const MARKS = {
  markdown: 'M22.27 19.385H1.73A1.73 1.73 0 010 17.655V6.345a1.73 1.73 0 011.73-1.73h20.54A1.73 1.73 0 0124 6.345v11.308a1.73 1.73 0 01-1.73 1.731zM5.769 15.923v-4.5l2.308 2.885 2.307-2.885v4.5h2.308V8.078h-2.308l-2.307 2.885-2.308-2.885H3.46v7.847zM21.232 12h-2.309V8.077h-2.307V12h-2.308l3.461 4.039z',
  html: 'M1.5 0h21l-1.91 21.563L11.977 24l-8.564-2.438L1.5 0zm7.031 9.75l-.232-2.718 10.059.003.23-2.622L5.412 4.41l.698 8.01h9.126l-.326 3.426-2.91.804-2.955-.81-.188-2.11H6.248l.33 4.171L12 19.351l5.379-1.443.744-8.157H8.531z',
  docx: 'M23.004 1.5q.41 0 .703.293t.293.703v19.008q0 .41-.293.703t-.703.293H6.996q-.41 0-.703-.293T6 21.504V18H.996q-.41 0-.703-.293T0 17.004V6.996q0-.41.293-.703T.996 6H6V2.496q0-.41.293-.703t.703-.293zM6.035 11.203l1.442 4.735h1.64l1.57-7.876H9.036l-.937 4.653-1.325-4.5H5.38l-1.406 4.523-.938-4.675H1.312l1.57 7.874h1.641zM22.5 21v-3h-15v3zm0-4.5v-3.75H12v3.75zm0-5.25V7.5H12v3.75zm0-5.25V3h-15v3Z',
  xlsx: 'M23 1.5q.41 0 .7.3.3.29.3.7v19q0 .41-.3.7-.29.3-.7.3H7q-.41 0-.7-.3-.3-.29-.3-.7V18H1q-.41 0-.7-.3-.3-.29-.3-.7V7q0-.41.3-.7Q.58 6 1 6h5V2.5q0-.41.3-.7.29-.3.7-.3zM6 13.28l1.42 2.66h2.14l-2.38-3.87 2.34-3.8H7.46l-1.3 2.4-.05.08-.04.09-.64-1.28-.66-1.29H2.59l2.27 3.82-2.48 3.85h2.16zM14.25 21v-3H7.5v3zm0-4.5v-3.75H12v3.75zm0-5.25V7.5H12v3.75zm0-5.25V3H7.5v3zm8.25 15v-3h-6.75v3zm0-4.5v-3.75h-6.75v3.75zm0-5.25V7.5h-6.75v3.75zm0-5.25V3h-6.75v3Z',
}
const mark = (path: string) => function Mark({ className }: { className?: string }) {
  return <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden className={className}><path d={path} /></svg>
}
export const MarkdownIcon = mark(MARKS.markdown)
export const HtmlIcon = mark(MARKS.html)
export const DocxIcon = mark(MARKS.docx)
export const XlsxIcon = mark(MARKS.xlsx)
