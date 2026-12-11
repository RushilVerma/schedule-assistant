import { CategoryTag, LogBadge } from '../../components/ui'
import { formatDuration } from '../../lib/format'
import type { LoggedItem } from '../../types/api'

/** Things that happened outside the schedule, such as an unplanned break. */
export function AlsoLogged({
  items,
  onUndo,
}: {
  items: LoggedItem[]
  onUndo?: (eventId: number) => void
}) {
  if (!items.length) return null
  return (
    <div className="mt-4 border-t border-line pt-3">
      <h3 className="mb-2 text-xs font-medium text-muted">Also recorded</h3>
      <ul className="space-y-2">
        {items.map((item, index) => (
          <li key={item.event_id ?? index} className="flex flex-wrap items-center gap-x-3 text-sm">
            <span>{item.name}</span>
            <CategoryTag category={item.category} />
            {item.time_label && <span className="text-xs text-muted">{item.time_label}</span>}
            {item.duration_minutes !== null && (
              <span className="text-xs text-muted">{formatDuration(item.duration_minutes)}</span>
            )}
            <LogBadge status={item.status} />
            {onUndo && item.event_id !== null && (
              <button
                type="button"
                className="ml-auto text-xs text-accent hover:underline"
                aria-label={`Undo ${item.name}`}
                onClick={() => onUndo(item.event_id!)}
              >
                Undo
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
