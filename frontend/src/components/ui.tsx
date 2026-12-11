import type { ReactNode } from 'react'
import { capitalize } from '../lib/format'
import { CATEGORIES, type Category, type LogStatus } from '../types/api'

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-line bg-surface p-5 ${className}`}>
      {children}
    </section>
  )
}

export function CardTitle({ children }: { children: ReactNode }) {
  return <h2 className="mb-3 text-sm font-medium text-muted">{children}</h2>
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children}
    </header>
  )
}

// Written out so Tailwind can find every class name.
const CATEGORY_COLORS: Record<Category, string> = {
  sleep: 'bg-cat-sleep',
  rest: 'bg-cat-rest',
  social: 'bg-cat-social',
  routine: 'bg-cat-routine',
  health: 'bg-cat-health',
  meals: 'bg-cat-meals',
  learning: 'bg-cat-learning',
  project: 'bg-cat-project',
  career: 'bg-cat-career',
  work: 'bg-cat-work',
  leisure: 'bg-cat-leisure',
  other: 'bg-cat-other',
}

export function categoryColor(category: string): string {
  return CATEGORY_COLORS[(CATEGORIES as readonly string[]).includes(category) ? (category as Category) : 'other']
}

/** Colour is never the only cue: the category name is always printed beside it. */
export function CategoryTag({ category }: { category: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted">
      <span aria-hidden className={`size-2 rounded-full ${categoryColor(category)}`} />
      {capitalize(category)}
    </span>
  )
}

const LOG_STATUS: Record<LogStatus, { icon: string; label: string; tone: string }> = {
  completed: { icon: '✓', label: 'Done', tone: 'text-good' },
  partial: { icon: '◐', label: 'Partly done', tone: 'text-good' },
  in_progress: { icon: '▶', label: 'Started', tone: 'text-accent' },
  skipped: { icon: '✕', label: 'Skipped', tone: 'text-warning' },
  postponed: { icon: '↷', label: 'Postponed', tone: 'text-warning' },
}

export function LogBadge({ status }: { status: LogStatus }) {
  const { icon, label, tone } = LOG_STATUS[status]
  return (
    <span className="inline-flex items-center gap-1 text-xs font-medium whitespace-nowrap">
      <span aria-hidden className={tone}>
        {icon}
      </span>
      {label}
    </span>
  )
}

export function ErrorNotice({ error }: { error: Error }) {
  return (
    <p role="alert" className="rounded-md border border-critical/60 bg-critical/10 p-3 text-sm">
      {error.message}
    </p>
  )
}

export function Warnings({ messages }: { messages: string[] }) {
  if (!messages.length) return null
  return (
    <ul className="space-y-2">
      {messages.map((message) => (
        <li
          key={message}
          className="flex gap-2 rounded-md border border-warning/40 bg-warning/10 p-3 text-sm"
        >
          <span aria-hidden className="text-warning">
            ⚠
          </span>
          <span>{message}</span>
        </li>
      ))}
    </ul>
  )
}

export function Loading() {
  return <p className="text-sm text-muted">Loading…</p>
}
