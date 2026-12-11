import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  Card,
  CardTitle,
  CategoryTag,
  ErrorNotice,
  LogBadge,
  Loading,
  Warnings,
} from '../../components/ui'
import { useServerClock } from '../../hooks/useServerClock'
import { addDays, formatClock, formatDate, formatDuration } from '../../lib/format'
import { api } from '../../services/api'
import type { Dashboard, LogStatus, ScheduleItem } from '../../types/api'
import { AlsoLogged } from '../schedule/AlsoLogged'
import { TodayPanel } from './TodayPanel'

interface Props {
  busy: boolean
  onLog: (item: ScheduleItem, status: LogStatus) => void
  onUndo: (eventId: number) => void
}

/** The day at a glance, shown beside the chat. Works without the AI. */
export function DashboardPanel({ busy, onLog, onUndo }: Props) {
  const clock = useServerClock()
  const { data, error, refetch } = useQuery({
    queryKey: ['dashboard'],
    queryFn: api.dashboard,
    refetchInterval: 30_000,
  })

  // Refresh the moment an activity starts or ends instead of waiting for the next poll.
  const boundary = Math.min(
    ...(data?.current.map((i) => Date.parse(i.ends_at)) ?? []),
    data?.next ? Date.parse(data.next.starts_at) : Infinity,
  )
  const passed = !!clock && clock.now.getTime() >= boundary
  useEffect(() => {
    if (passed) void refetch()
  }, [passed, boundary, refetch])

  const now = clock?.now ?? new Date(data?.now ?? Date.now())

  return (
    <aside aria-label="Dashboard" className="min-w-0 space-y-3 lg:min-h-0 lg:overflow-y-auto">
      {error && <ErrorNotice error={error} />}
      {!data && !error && <Loading />}
      {data && (
        <>
          <header className="flex flex-wrap items-end justify-between gap-x-3 px-1">
            <div>
              <h2 className="text-lg font-semibold">
                {data.greeting}
                {data.display_name && `, ${data.display_name}`}
              </h2>
              <p className="text-sm text-muted">{formatDate(data.date)}</p>
            </div>
            <p
              className="text-3xl font-semibold tabular-nums"
              aria-label="Current time"
              title={data.timezone}
            >
              {formatClock(now, clock?.timezone ?? data.timezone)}
            </p>
          </header>

          {data.schedule_name === null ? (
            <>
              <NoSchedule />
              {data.also_logged.length > 0 && (
                <Card className="!p-4">
                  <AlsoLogged items={data.also_logged} onUndo={onUndo} />
                </Card>
              )}
            </>
          ) : (
            <>
              <NowCard data={data} now={now} />
              <NextCard next={data.next} today={data.date} now={now} />
              <Totals data={data} />
              <TodayPanel data={data} busy={busy} onLog={onLog} onUndo={onUndo} />
            </>
          )}
        </>
      )}
      <AiSummary />
    </aside>
  )
}

function NoSchedule() {
  return (
    <Card className="text-center">
      <p className="text-lg font-medium">No schedule yet</p>
      <p className="mt-1 mb-4 text-sm text-muted">
        Import a PDF, Excel or CSV file, or type your day in by hand. You review everything before it
        is saved.
      </p>
      <div className="flex flex-wrap justify-center gap-3">
        <Link to="/schedule?tab=import" className="btn btn-primary">
          Import a file
        </Link>
        <Link to="/schedule?tab=edit" className="btn">
          Enter manually
        </Link>
      </div>
    </Card>
  )
}

function NowCard({ data, now }: { data: Dashboard; now: Date }) {
  const [main, ...others] = data.current

  if (!main) {
    return (
      <Card className="!p-4">
        <CardTitle>Now</CardTitle>
        <p className="text-xl font-semibold">Nothing scheduled</p>
        <p className="mt-1 text-sm text-muted">
          {data.next
            ? `Free until ${data.next.start_label}${dayWord(data.next, data.date)}`
            : 'No upcoming activities in the next week.'}
        </p>
      </Card>
    )
  }

  const start = Date.parse(main.starts_at)
  const end = Date.parse(main.ends_at)
  const progress = Math.min(1, Math.max(0, (now.getTime() - start) / (end - start)))
  const left = Math.ceil((end - now.getTime()) / 60_000)

  return (
    <Card className="!p-4">
      <CardTitle>Now</CardTitle>
      <p className="text-xl font-semibold">{main.name}</p>
      <div className="mt-1 flex flex-wrap items-center gap-x-4 text-sm text-muted">
        <CategoryTag category={main.category} />
        <span>
          {main.start_label}–{main.end_label}
        </span>
        {main.log_status && <LogBadge status={main.log_status} />}
      </div>
      <div
        role="progressbar"
        aria-label={`Progress through ${main.name}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress * 100)}
        className="mt-3 h-2 overflow-hidden rounded-full bg-accent-track"
      >
        <div className="h-full rounded-full bg-accent" style={{ width: `${progress * 100}%` }} />
      </div>
      <p className="mt-2 text-sm">{formatDuration(left)} left</p>
      {others.length > 0 && (
        <p className="mt-2 text-sm text-muted">
          Also scheduled now: {others.map((o) => o.name).join(', ')}
        </p>
      )}
    </Card>
  )
}

function dayWord(item: ScheduleItem, today: string): string {
  if (item.schedule_date === today) return ''
  if (item.schedule_date === addDays(today, 1)) return ' tomorrow'
  return ` on ${formatDate(item.schedule_date)}`
}

function NextCard({ next, today, now }: { next: ScheduleItem | null; today: string; now: Date }) {
  return (
    <Card className="!p-4">
      <CardTitle>Next up</CardTitle>
      {next ? (
        <>
          <p className="font-semibold">{next.name}</p>
          <div className="mt-1 flex flex-wrap items-center gap-x-4 text-sm text-muted">
            <CategoryTag category={next.category} />
            <span>
              At {next.start_label}
              {dayWord(next, today)}
            </span>
          </div>
          <p className="mt-2 text-sm">
            In {formatDuration(Math.ceil((Date.parse(next.starts_at) - now.getTime()) / 60_000))}
          </p>
        </>
      ) : (
        <p className="text-sm text-muted">Nothing coming up.</p>
      )}
    </Card>
  )
}

function Totals({ data }: { data: Dashboard }) {
  const totals = [
    ['Scheduled', data.planned_minutes],
    ['Passed', data.elapsed_minutes],
    ['Still ahead', data.remaining_minutes],
  ] as const
  return (
    <Card className="!p-4">
      <dl className="grid grid-cols-3 gap-2">
        {totals.map(([label, minutes]) => (
          <div key={label}>
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="mt-0.5 text-sm font-semibold">{formatDuration(minutes)}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

function AiSummary() {
  const status = useQuery({ queryKey: ['models'], queryFn: api.models, refetchInterval: 30_000 })
  if (!status.data) return null
  const { reachable, selected_installed, selected_model, warnings } = status.data
  const ready = reachable && selected_installed

  return (
    <Card className="!p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm">
          <span aria-hidden className={ready ? 'text-good' : 'text-warning'}>
            {ready ? '●' : '○'}
          </span>
          {ready ? `Local AI ready · ${selected_model}` : 'Local AI unavailable'}
        </p>
        <Link to="/settings" className="text-sm text-accent hover:underline">
          AI settings
        </Link>
      </div>
      {warnings.length > 0 && (
        <div className="mt-3">
          <Warnings messages={warnings} />
        </div>
      )}
    </Card>
  )
}
