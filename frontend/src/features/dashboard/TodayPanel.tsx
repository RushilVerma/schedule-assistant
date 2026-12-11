import { Link } from 'react-router-dom'
import { Card, LogBadge } from '../../components/ui'
import type { Dashboard, LogStatus, ScheduleItem } from '../../types/api'
import { AlsoLogged } from '../schedule/AlsoLogged'

interface Props {
  data: Dashboard
  busy: boolean
  onLog: (item: ScheduleItem, status: LogStatus) => void
  onUndo: (eventId: number) => void
}

/** Today's blocks with one-click logging. Works without the AI. */
export function TodayPanel({ data, busy, onLog, onUndo }: Props) {
  return (
    <Card className="!p-4">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="min-w-0 truncate text-sm font-medium text-muted">
          Today · {data.schedule_name}
        </h2>
        <Link to="/schedule" className="shrink-0 text-sm text-accent hover:underline">
          Open schedule
        </Link>
      </div>
      {data.today.length === 0 ? (
        <p className="text-sm text-muted">Nothing scheduled today.</p>
      ) : (
        <ul className="divide-y divide-line">
          {data.today.map((item) => {
            const open =
              item.log_status === 'in_progress' || (!item.log_status && item.status !== 'upcoming')
            return (
              <li key={`${item.schedule_date}-${item.activity_id}`} className="py-2">
                <div className="flex items-baseline gap-2">
                  <span className="w-10 shrink-0 text-xs text-muted tabular-nums">
                    {item.start_label}
                  </span>
                  <span
                    className={`min-w-0 flex-1 truncate text-sm ${item.status === 'current' ? 'font-semibold' : ''}`}
                  >
                    {item.name}
                    {item.from_previous_day && (
                      <span className="text-xs text-muted"> · last night</span>
                    )}
                    {item.moved_from && (
                      <span className="text-xs text-accent"> · was {item.moved_from}</span>
                    )}
                  </span>
                  {item.log_status && <LogBadge status={item.log_status} />}
                  {!item.log_status && item.status === 'current' && (
                    <span className="text-xs font-semibold">Now</span>
                  )}
                </div>
                {(open || item.log_event_id !== null) && (
                  <div className="mt-1 flex justify-end gap-2">
                    {open && (
                      <>
                        <button
                          type="button"
                          className="btn btn-small"
                          disabled={busy}
                          aria-label={`Mark ${item.name} done`}
                          onClick={() => onLog(item, 'completed')}
                        >
                          Done
                        </button>
                        {!item.log_status && (
                          <button
                            type="button"
                            className="btn btn-small"
                            disabled={busy}
                            aria-label={`Mark ${item.name} skipped`}
                            onClick={() => onLog(item, 'skipped')}
                          >
                            Skip
                          </button>
                        )}
                      </>
                    )}
                    {item.log_event_id !== null && (
                      <button
                        type="button"
                        className="text-xs text-accent hover:underline"
                        disabled={busy}
                        aria-label={`Undo ${item.name}`}
                        onClick={() => onUndo(item.log_event_id!)}
                      >
                        Undo
                      </button>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {!!data.left_out?.length && (
        <p className="mt-3 border-t border-line pt-3 text-sm text-muted">
          Dropped today to make room: {data.left_out.join(', ')}
        </p>
      )}
      <AlsoLogged items={data.also_logged} onUndo={onUndo} />
    </Card>
  )
}
