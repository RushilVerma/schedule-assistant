import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type ReactNode, useEffect, useMemo, useState } from 'react'
import { ErrorNotice } from '../../components/ui'
import { capitalize } from '../../lib/format'
import { api } from '../../services/api'
import { blankRow, type EditorRow, toActivity } from '../../stores/importDraft'
import { type ActivityDraft, CATEGORIES, type Issue } from '../../types/api'

/** Asks the server to check the draft shortly after the user stops typing. */
function useValidation(activities: ActivityDraft[]) {
  const [settled, setSettled] = useState(activities)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(activities), 300)
    return () => clearTimeout(timer)
  }, [activities])

  const query = useQuery({
    queryKey: ['validate', settled],
    queryFn: ({ signal }) => api.validate(settled, signal),
    placeholderData: keepPreviousData,
    gcTime: 0,
  })
  return {
    issues: query.data?.issues ?? [],
    checking: settled !== activities || query.isFetching,
    error: query.error,
  }
}

interface Props {
  name: string
  rows: EditorRow[]
  onNameChange: (name: string) => void
  onRowsChange: (rows: EditorRow[]) => void
  onSubmit: (activities: ActivityDraft[]) => void
  submitLabel: string
  submitting: boolean
  submitError: Error | null
  secondaryAction?: ReactNode
}

export function ScheduleEditor(props: Props) {
  const { name, rows, onNameChange, onRowsChange } = props
  const activities = useMemo(() => rows.map(toActivity), [rows])
  const { issues, checking, error } = useValidation(activities)
  const errorCount = issues.filter((i) => i.severity === 'error').length

  function change(key: string, field: keyof ActivityDraft, value: string) {
    onRowsChange(
      rows.map((row) =>
        row.key === key
          ? { ...row, [field]: value, hints: row.hints.filter((h) => h.field !== field) }
          : row,
      ),
    )
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        props.onSubmit(activities)
      }}
      className="space-y-4"
    >
      <label className="block max-w-sm text-xs text-muted">
        Schedule name
        <input
          className="field mt-1"
          value={name}
          maxLength={120}
          onChange={(e) => onNameChange(e.target.value)}
        />
      </label>

      <ol className="space-y-3">
        {rows.map((row, index) => (
          <Row
            key={row.key}
            row={row}
            number={index + 1}
            issues={issues.filter((i) => i.row === index)}
            onChange={(field, value) => change(row.key, field, value)}
            onRemove={() => onRowsChange(rows.filter((r) => r.key !== row.key))}
          />
        ))}
      </ol>

      <button type="button" className="btn" onClick={() => onRowsChange([...rows, blankRow()])}>
        + Add activity
      </button>

      {props.submitError && <ErrorNotice error={props.submitError} />}
      {error && <ErrorNotice error={error} />}

      <div className="sticky bottom-0 flex flex-wrap items-center gap-3 border-t border-line bg-page py-3">
        <button
          type="submit"
          className="btn btn-primary"
          disabled={props.submitting || checking || errorCount > 0 || !name.trim() || !rows.length}
        >
          {props.submitting ? 'Saving…' : props.submitLabel}
        </button>
        {props.secondaryAction}
        <p className="text-sm text-muted" role="status">
          {rows.length} {rows.length === 1 ? 'activity' : 'activities'}
          {errorCount > 0 && ` · ${errorCount} ${errorCount === 1 ? 'problem' : 'problems'} to fix`}
          {!rows.length && ' · add at least one'}
        </p>
      </div>
    </form>
  )
}

interface RowProps {
  row: EditorRow
  number: number
  issues: Issue[]
  onChange: (field: keyof ActivityDraft, value: string) => void
  onRemove: () => void
}

function Row({ row, number, issues, onChange, onRemove }: RowProps) {
  const errors = issues.filter((i) => i.severity === 'error')
  const invalid = (field: string) => errors.some((i) => i.field === field) || undefined
  const messages = [...row.hints, ...issues].filter(
    (issue, i, all) => all.findIndex((o) => o.message === issue.message) === i,
  )

  const text = (field: keyof ActivityDraft, label: string, extra: object = {}) => (
    <label className="block text-xs text-muted">
      {label}
      <input
        className="field mt-1"
        aria-label={`${label} for activity ${number}`}
        aria-invalid={invalid(field)}
        value={row[field]}
        onChange={(e) => onChange(field, e.target.value)}
        {...extra}
      />
    </label>
  )

  const select = (field: keyof ActivityDraft, label: string, options: readonly string[]) => (
    <label className="block text-xs text-muted">
      {label}
      <select
        className="field mt-1"
        aria-label={`${label} for activity ${number}`}
        aria-invalid={invalid(field)}
        value={row[field]}
        onChange={(e) => onChange(field, e.target.value)}
      >
        {options.map((option) => (
          <option key={option} value={option}>
            {capitalize(option)}
          </option>
        ))}
      </select>
    </label>
  )

  return (
    <li
      className={`rounded-xl border bg-surface p-3 ${errors.length ? 'border-critical/70' : 'border-line'}`}
    >
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-[minmax(0,1fr)_8.5rem_8.5rem_9rem_auto]">
        <div className="col-span-2 lg:col-span-1">
          {text('name', 'Name', { maxLength: 200 })}
        </div>
        {text('start_time', 'Start', { type: 'time' })}
        {text('end_time', 'End', { type: 'time' })}
        {select('category', 'Category', CATEGORIES)}
        <button
          type="button"
          className="btn self-end"
          onClick={onRemove}
          aria-label={`Remove activity ${number}`}
        >
          Remove
        </button>
      </div>
      <div className="mt-2 grid grid-cols-2 gap-2 lg:grid-cols-[7rem_7rem_10rem_minmax(0,1fr)_minmax(0,1fr)]">
        {select('priority', 'Priority', ['low', 'medium', 'high'])}
        {select('flexibility', 'Flexibility', ['flexible', 'fixed'])}
        {text('recurrence', 'Days', { list: 'recurrence-options' })}
        {text('description', 'Description', { maxLength: 2000 })}
        {text('notes', 'Notes', { maxLength: 2000 })}
      </div>
      <datalist id="recurrence-options">
        <option value="daily" />
        <option value="weekdays" />
        <option value="weekends" />
        <option value="mon,wed,fri" />
      </datalist>
      {messages.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm">
          {messages.map((issue) => (
            <li key={issue.message} className="flex gap-2">
              <span
                aria-hidden
                className={issue.severity === 'error' ? 'text-critical' : 'text-warning'}
              >
                {issue.severity === 'error' ? '✕' : '⚠'}
              </span>
              <span>
                <span className="sr-only">{issue.severity}: </span>
                {issue.message}
              </span>
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}
