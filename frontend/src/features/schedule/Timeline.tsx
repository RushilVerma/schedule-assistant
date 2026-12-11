import { useState } from 'react'
import { CategoryTag, LogBadge, categoryColor } from '../../components/ui'
import { capitalize, formatDuration } from '../../lib/format'
import type { ScheduleItem } from '../../types/api'

export function Timeline({ items }: { items: ScheduleItem[] }) {
  const [openKey, setOpenKey] = useState<string | null>(null)
  if (!items.length) return <p className="text-sm text-muted">Nothing to show for this day.</p>

  return (
    <ol className="space-y-1">
      {items.map((item) => {
        const key = `${item.schedule_date}-${item.activity_id}`
        const open = openKey === key
        const current = item.status === 'current'
        return (
          <li key={key}>
            <button
              type="button"
              aria-expanded={open}
              aria-current={current ? 'time' : undefined}
              onClick={() => setOpenKey(open ? null : key)}
              className={`flex w-full items-stretch gap-3 rounded-lg border px-3 py-2 text-left transition-colors ${current ? 'border-accent bg-accent/10' : 'border-transparent hover:bg-raised'}`}
            >
              <span
                className={`w-24 shrink-0 self-center text-sm tabular-nums ${item.status === 'past' ? 'text-muted/70' : 'text-muted'}`}
              >
                {item.start_label}–{item.end_label}
              </span>
              <span
                aria-hidden
                className={`w-1 shrink-0 rounded-full ${categoryColor(item.category)} ${item.status === 'past' ? 'opacity-40' : ''}`}
              />
              <span className="min-w-0 flex-1">
                <span
                  className={`block truncate font-medium ${item.status === 'past' ? 'text-muted' : ''}`}
                >
                  {item.name}
                </span>
                <span className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
                  <CategoryTag category={item.category} />
                  <span>{formatDuration(item.duration_minutes)}</span>
                  {item.from_previous_day && <span>started the night before</span>}
                </span>
              </span>
              {current && <span className="self-center text-xs font-semibold">Now</span>}
              {item.log_status ? (
                <span className="self-center">
                  <LogBadge status={item.log_status} />
                </span>
              ) : (
                item.status === 'past' && (
                  <span className="self-center text-xs text-muted">Ended</span>
                )
              )}
            </button>
            {open && (
              <dl className="mt-1 mb-2 ml-28 grid grid-cols-[6rem_1fr] gap-y-1 text-sm">
                <dt className="text-muted">Priority</dt>
                <dd>{capitalize(item.priority)}</dd>
                <dt className="text-muted">Flexibility</dt>
                <dd>{capitalize(item.flexibility)}</dd>
                {item.description && (
                  <>
                    <dt className="text-muted">Description</dt>
                    <dd>{item.description}</dd>
                  </>
                )}
                {item.notes && (
                  <>
                    <dt className="text-muted">Notes</dt>
                    <dd>{item.notes}</dd>
                  </>
                )}
              </dl>
            )}
          </li>
        )
      })}
    </ol>
  )
}
