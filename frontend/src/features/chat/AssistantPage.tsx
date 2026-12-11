import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ErrorNotice, Loading } from '../../components/ui'
import { api, ApiError, sendChat } from '../../services/api'
import type { ChatAction, LogStatus, ScheduleItem } from '../../types/api'
import { DashboardPanel } from '../dashboard/DashboardPanel'

const EXAMPLES = ['I woke up at 11', 'I finished my workout', 'Move my walk to 8pm']

/** The message being sent, shown until the saved history includes it. */
interface Pending {
  text: string
  actions: ChatAction[] | null // null until the message has been understood
  reply: string
}

export default function AssistantPage() {
  const queryClient = useQueryClient()
  const history = useQuery({ queryKey: ['chat'], queryFn: api.chatHistory })
  const dashboard = useQuery({
    queryKey: ['dashboard'],
    queryFn: api.dashboard,
    refetchInterval: 30_000,
  })
  const ai = useQuery({ queryKey: ['models'], queryFn: api.models, refetchInterval: 30_000 })

  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<Pending | null>(null)
  const [error, setError] = useState<Error | null>(null)

  const refresh = () => queryClient.invalidateQueries()
  const changes = {
    onMutate: () => setError(null),
    onSuccess: refresh,
    onError: (e: Error) => setError(e),
  }
  const log = useMutation({ mutationFn: api.logActivity, ...changes })
  const undo = useMutation({
    mutationFn: (action: Pick<ChatAction, 'event_id' | 'kind'>) =>
      action.kind === 'plan' ? api.undoPlan(action.event_id) : api.undo(action.event_id),
    ...changes,
  })
  const busy = log.isPending || undo.isPending

  const scroller = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const box = scroller.current
    if (box) box.scrollTop = box.scrollHeight
  }, [history.data, pending])

  async function send(text: string) {
    const message = text.trim()
    if (!message || pending) return
    setError(null)
    setDraft('')
    setPending({ text: message, actions: null, reply: '' })
    try {
      await sendChat(message, {
        recorded: (actions) => {
          setPending((p) => p && { ...p, actions })
          if (actions.length) void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
        },
        token: (token) => setPending((p) => p && { ...p, reply: p.reply + token }),
      })
    } catch (e) {
      setError(e as Error)
      // Unless the server already has the message, give the text back.
      if (!(e instanceof ApiError && e.status === 502)) setDraft(message)
    }
    await refresh()
    setPending(null)
  }

  const messages = history.data ?? []
  const current = dashboard.data?.current.find(
    (i) => !i.log_status || i.log_status === 'in_progress',
  )
  const aiOff = ai.data && !(ai.data.reachable && ai.data.selected_installed)
  const logItem = (item: ScheduleItem, status: LogStatus) =>
    log.mutate({ activity_id: item.activity_id, date: item.schedule_date, status })

  return (
    <div className="grid gap-4 p-4 lg:h-screen lg:grid-cols-[minmax(0,1fr)_22rem] lg:grid-rows-1">
      <section
        aria-label="Chat"
        className="flex h-[calc(100dvh-7rem)] min-h-96 flex-col rounded-xl border border-line bg-surface md:h-[calc(100dvh-4rem)] lg:h-auto lg:min-h-0"
      >
        <h1 className="sr-only">Chat</h1>
        <div ref={scroller} className="flex-1 overflow-y-auto p-4" aria-live="polite">
          <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-3">
            {history.error && <ErrorNotice error={history.error} />}
            {history.isPending && <Loading />}
            {history.data && !messages.length && !pending && (
              <div className="m-auto py-8 text-center">
                <p className="text-xl font-semibold">Tell me how your day is going</p>
                <p className="mx-auto mt-1 max-w-sm text-sm text-muted">
                  Just say what happened and I will record it. If your day slips, I will rearrange
                  the rest of it.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {EXAMPLES.map((example) => (
                    <button
                      key={example}
                      type="button"
                      className="btn btn-small"
                      onClick={() => setDraft(example)}
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className="space-y-1.5">
                <Bubble mine={m.role === 'user'}>{m.content}</Bubble>
                <Actions actions={m.actions} disabled={busy} onUndo={undo.mutate} />
              </div>
            ))}

            {pending && (
              <div className="space-y-1.5">
                <Bubble mine>{pending.text}</Bubble>
                <Actions actions={pending.actions ?? []} disabled onUndo={undo.mutate} />
                {pending.reply ? (
                  <Bubble>{pending.reply}</Bubble>
                ) : (
                  <p role="status" className="text-sm text-muted">
                    {pending.actions === null ? 'Reading that…' : 'Writing a reply…'} The first
                    message can take a minute while the model loads.
                  </p>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="border-t border-line p-3">
          <div className="mx-auto max-w-3xl space-y-2">
            {aiOff && (
              <p className="rounded-md border border-warning/40 bg-warning/10 p-2.5 text-sm">
                <span aria-hidden className="text-warning">
                  ⚠{' '}
                </span>
                The local AI is unavailable, so typed messages will not work. The Done and Skip
                buttons still do.{' '}
                <Link to="/settings" className="text-accent hover:underline">
                  AI settings
                </Link>
              </p>
            )}
            {error && <ErrorNotice error={error} />}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn btn-small"
                disabled={!!pending}
                onClick={() => void send('What should I do now?')}
              >
                What should I do now?
              </button>
              <button
                type="button"
                className="btn btn-small"
                disabled={!!pending}
                onClick={() => void send('Rearrange my day')}
              >
                Rearrange my day
              </button>
              {current && (
                <>
                  <button
                    type="button"
                    className="btn btn-small"
                    disabled={busy}
                    onClick={() => logItem(current, 'completed')}
                  >
                    Done: {current.name}
                  </button>
                  {!current.log_status && (
                    <button
                      type="button"
                      className="btn btn-small"
                      disabled={busy}
                      onClick={() => logItem(current, 'skipped')}
                    >
                      Skip: {current.name}
                    </button>
                  )}
                </>
              )}
            </div>
            <form
              className="flex items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                void send(draft)
              }}
            >
              <textarea
                aria-label="Message"
                className="field resize-none"
                rows={2}
                maxLength={1000}
                placeholder="Tell me what you did, or ask what is next"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault()
                    void send(draft)
                  }
                }}
              />
              <button className="btn btn-primary" disabled={!draft.trim() || !!pending}>
                Send
              </button>
            </form>
          </div>
        </div>
      </section>

      <DashboardPanel
        busy={busy}
        onLog={logItem}
        onUndo={(eventId) => undo.mutate({ event_id: eventId })}
      />
    </div>
  )
}

function Bubble({ mine = false, children }: { mine?: boolean; children: ReactNode }) {
  return (
    <div className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
      <p
        className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-sm break-words whitespace-pre-wrap ${mine ? 'bg-accent-strong text-white' : 'bg-raised'}`}
      >
        <span className="sr-only">{mine ? 'You: ' : 'DayFlow: '}</span>
        {children}
      </p>
    </div>
  )
}

/** What a message caused to be recorded, each with a way to take it back. */
function Actions({
  actions,
  disabled,
  onUndo,
}: {
  actions: ChatAction[]
  disabled: boolean
  onUndo: (action: ChatAction) => void
}) {
  if (!actions.length) return null
  return (
    <ul className="flex flex-col items-end gap-1">
      {actions.map((action) => (
        <li
          key={`${action.kind ?? 'record'}-${action.event_id}`}
          className="flex items-center gap-3 rounded-md border border-line px-2.5 py-1 text-xs"
        >
          {action.undone ? (
            <>
              <span className="text-muted line-through">{action.summary}</span>
              <span className="text-muted">Undone</span>
            </>
          ) : (
            <>
              <span>
                <span aria-hidden className="text-good">
                  ✓{' '}
                </span>
                {action.kind === 'plan' ? 'Rearranged' : 'Recorded'} · {action.summary}
              </span>
              <button
                type="button"
                className="text-accent hover:underline disabled:opacity-50"
                disabled={disabled}
                aria-label={`Undo ${action.summary}`}
                onClick={() => onUndo(action)}
              >
                Undo
              </button>
            </>
          )}
        </li>
      ))}
    </ul>
  )
}
