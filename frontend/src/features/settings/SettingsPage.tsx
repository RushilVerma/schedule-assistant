import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { Card, CardTitle, ErrorNotice, Loading, PageHeader } from '../../components/ui'
import { api } from '../../services/api'
import type { AiStatus, Settings } from '../../types/api'
import { AiPanel } from './AiPanel'

export default function SettingsPage() {
  const settings = useQuery({
    queryKey: ['settings'],
    queryFn: api.settings,
    refetchOnWindowFocus: false,
  })
  const status = useQuery({ queryKey: ['models'], queryFn: api.models, refetchInterval: 15_000 })

  return (
    <>
      <PageHeader title="Settings" />
      {settings.error && <ErrorNotice error={settings.error} />}
      {!settings.data ? (
        !settings.error && <Loading />
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <SettingsForm initial={settings.data} status={status.data} />
          <AiPanel status={status.data} error={status.error} />
        </div>
      )}
    </>
  )
}

function timezones(current: string): string[] {
  const all = Intl.supportedValuesOf('timeZone')
  // The system may use an older alias (Asia/Calcutta) that the browser list omits.
  return all.includes(current) ? all : [current, ...all]
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="text-muted">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  )
}

function SettingsForm({ initial, status }: { initial: Settings; status: AiStatus | undefined }) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState(initial)
  const [saved, setSaved] = useState(initial)
  const dirty = JSON.stringify(form) !== JSON.stringify(saved)

  const save = useMutation({
    mutationFn: () => api.saveSettings(form),
    onSuccess: async (result) => {
      setForm(result)
      setSaved(result)
      await queryClient.invalidateQueries()
    },
  })

  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    setForm((f) => ({ ...f, [key]: value }))
    save.reset()
  }

  const installed = status?.models.map((m) => m.name) ?? []

  return (
    <Card>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate()
        }}
      >
        <CardTitle>You</CardTitle>
        <Field label="Name">
          <input
            className="field"
            value={form.display_name}
            maxLength={80}
            onChange={(e) => set('display_name', e.target.value)}
          />
        </Field>
        <Field
          label="Timezone"
          hint="Schedule times stay the same on the clock if you change this."
        >
          <select
            className="field"
            value={form.timezone}
            onChange={(e) => set('timezone', e.target.value)}
          >
            {timezones(form.timezone).map((zone) => (
              <option key={zone}>{zone}</option>
            ))}
          </select>
        </Field>

        <div className="border-t border-line pt-4">
          <CardTitle>Reminders</CardTitle>
        </div>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1 accent-accent"
            checked={form.reminders_enabled}
            onChange={(e) => set('reminders_enabled', e.target.checked)}
          />
          <span>
            Pop-up reminders on this PC
            <span className="block text-xs text-muted">
              Shown by Windows while DayFlow is running, even with the browser closed.
            </span>
          </span>
        </label>
        <Field label="Remind me">
          <select
            className="field"
            value={form.reminder_minutes_before}
            disabled={!form.reminders_enabled}
            onChange={(e) => set('reminder_minutes_before', Number(e.target.value))}
          >
            <option value={0}>When it starts</option>
            {[5, 10, 15, 30].map((minutes) => (
              <option key={minutes} value={minutes}>
                {minutes} minutes before
              </option>
            ))}
          </select>
        </Field>
        <TestReminder />

        <div className="border-t border-line pt-4">
          <CardTitle>Local AI</CardTitle>
        </div>
        <Field label="Ollama address" hint="Must be on this computer.">
          <input
            className="field"
            value={form.ollama_url}
            onChange={(e) => set('ollama_url', e.target.value)}
          />
        </Field>
        <Field label="Model">
          <select
            className="field"
            value={form.model}
            onChange={(e) => set('model', e.target.value)}
          >
            {!installed.includes(form.model) && (
              <option value={form.model}>
                {form.model}
                {status?.reachable ? ' (not installed)' : ''}
              </option>
            )}
            {installed.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Context length" hint="Larger uses more memory.">
            <input
              type="number"
              className="field"
              min={1024}
              max={32768}
              step={1024}
              value={form.num_ctx}
              onChange={(e) => set('num_ctx', Number(e.target.value))}
            />
          </Field>
          <Field label="Temperature" hint="Lower is more predictable.">
            <input
              type="number"
              className="field"
              min={0}
              max={2}
              step={0.1}
              value={form.temperature}
              onChange={(e) => set('temperature', Number(e.target.value))}
            />
          </Field>
        </div>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1 accent-accent"
            checked={form.cpu_only}
            onChange={(e) => set('cpu_only', e.target.checked)}
          />
          <span>
            Run on CPU only
            <span className="block text-xs text-muted">
              Slower, but leaves your GPU free for games or streaming.
            </span>
          </span>
        </label>

        {save.error && <ErrorNotice error={save.error} />}
        <div className="flex items-center gap-3">
          <button type="submit" className="btn btn-primary" disabled={!dirty || save.isPending}>
            {save.isPending ? 'Saving…' : 'Save settings'}
          </button>
          <span role="status" className="text-sm text-muted">
            {dirty ? 'Unsaved changes' : save.isSuccess ? 'Saved' : ''}
          </span>
        </div>
      </form>
    </Card>
  )
}

function TestReminder() {
  const test = useMutation({ mutationFn: api.testReminder })
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="btn" disabled={test.isPending} onClick={() => test.mutate()}>
          Send a test pop-up
        </button>
        <span role="status" className="text-sm text-muted">
          {test.isPending ? 'Sending…' : test.isSuccess ? 'Sent to Windows.' : ''}
        </span>
      </div>
      {test.error && <ErrorNotice error={test.error} />}
    </div>
  )
}
