import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Card, CardTitle, categoryColor, ErrorNotice, Loading } from '../../components/ui'
import { addDays, capitalize, formatDate } from '../../lib/format'
import { api } from '../../services/api'
import { CATEGORIES } from '../../types/api'
import { AlsoLogged } from './AlsoLogged'
import { Timeline } from './Timeline'

export function TimelineTab() {
  const [date, setDate] = useState<string | null>(null) // null means today
  const [hidden, setHidden] = useState<Set<string>>(new Set())
  const day = useQuery({
    queryKey: ['day', date],
    queryFn: () => api.day(date),
    refetchInterval: 30_000,
  })

  if (day.error) return <ErrorNotice error={day.error} />
  if (!day.data) return <Loading />

  const shown = day.data.date
  const present = CATEGORIES.filter((c) => day.data.items.some((i) => i.category === c))
  const items = day.data.items.filter((i) => !hidden.has(i.category))

  function toggle(category: string) {
    const next = new Set(hidden)
    if (!next.delete(category)) next.add(category)
    setHidden(next)
  }

  return (
    <div className="space-y-4">
      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <button
            className="btn"
            onClick={() => setDate(addDays(shown, -1))}
            aria-label="Previous day"
          >
            ‹
          </button>
          <input
            type="date"
            aria-label="Date"
            className="field w-auto"
            value={shown}
            min="2000-01-01"
            max="2100-12-31"
            onChange={(e) => setDate(e.target.value || null)}
          />
          <button className="btn" onClick={() => setDate(addDays(shown, 1))} aria-label="Next day">
            ›
          </button>
          <button className="btn" onClick={() => setDate(null)} disabled={date === null}>
            Today
          </button>
          <p className="ml-auto text-sm text-muted">
            {formatDate(shown)}
            {day.data.schedule_name && ` · ${day.data.schedule_name}`}
          </p>
        </div>

        {present.length > 1 && (
          <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by category">
            {present.map((category) => (
              <button
                key={category}
                aria-pressed={!hidden.has(category)}
                onClick={() => toggle(category)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs ${hidden.has(category) ? 'border-line text-muted line-through' : 'border-line-strong'}`}
              >
                <span aria-hidden className={`size-2 rounded-full ${categoryColor(category)}`} />
                {capitalize(category)}
              </button>
            ))}
          </div>
        )}

        <Timeline items={items} />
        <AlsoLogged items={day.data.also_logged} />
      </Card>
      <Versions />
    </div>
  )
}

function Versions() {
  const queryClient = useQueryClient()
  const versions = useQuery({ queryKey: ['versions'], queryFn: api.versions })
  const activate = useMutation({
    mutationFn: api.activateVersion,
    onSuccess: () => queryClient.invalidateQueries(),
  })
  if (!versions.data?.length) return null

  return (
    <Card>
      <CardTitle>Saved versions</CardTitle>
      {activate.error && <ErrorNotice error={activate.error} />}
      <ul className="divide-y divide-line">
        {versions.data.map((version) => (
          <li key={version.id} className="flex items-center gap-3 py-2">
            <div className="min-w-0 flex-1">
              <p className="truncate">{version.name}</p>
              <p className="text-xs text-muted">
                {version.activity_count} activities · from {version.source.toUpperCase()} ·{' '}
                {new Date(version.created_at).toLocaleString('en-GB', {
                  dateStyle: 'medium',
                  timeStyle: 'short',
                })}
              </p>
            </div>
            {version.is_active ? (
              <span className="text-sm font-medium">✓ In use</span>
            ) : (
              <button
                className="btn"
                disabled={activate.isPending}
                onClick={() => activate.mutate(version.id)}
              >
                Use this version
              </button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}
