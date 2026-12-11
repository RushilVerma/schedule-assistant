import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Card, CardTitle, ErrorNotice, Loading, Warnings } from '../../components/ui'
import { testModel } from '../../services/api'
import type { AiStatus, GpuEntry } from '../../types/api'

export function AiPanel({ status, error }: { status: AiStatus | undefined; error: Error | null }) {
  if (error) return <ErrorNotice error={error} />
  if (!status) return <Loading />

  return (
    <div className="space-y-4">
      <Card>
        <CardTitle>Status</CardTitle>
        <p className="flex items-center gap-2">
          <span aria-hidden className={status.reachable ? 'text-good' : 'text-warning'}>
            {status.reachable ? '●' : '○'}
          </span>
          {status.reachable ? `Ollama ${status.version} is running` : 'Ollama is not running'}
        </p>
        {status.models.length > 0 && (
          <ul className="mt-3 space-y-1 text-sm">
            {status.models.map((model) => (
              <li key={model.name} className="flex justify-between gap-3">
                <span>{model.name}</span>
                <span className="text-muted">
                  {(model.size_bytes / 1e9).toFixed(1)} GB
                  {model.processor ? ` · loaded, ${model.processor}` : ' · not loaded'}
                </span>
              </li>
            ))}
          </ul>
        )}
        {status.warnings.length > 0 && (
          <div className="mt-3">
            <Warnings messages={status.warnings} />
          </div>
        )}
      </Card>

      <Card>
        <CardTitle>Graphics card</CardTitle>
        {status.gpus.length ? (
          status.gpus.map((gpu, i) => <Gpu key={i} gpu={gpu} />)
        ) : (
          <p className="text-sm text-muted">No NVIDIA GPU information available.</p>
        )}
      </Card>

      <ModelTest ready={status.reachable && status.selected_installed} model={status.selected_model} />
    </div>
  )
}

function Gpu({ gpu }: { gpu: GpuEntry }) {
  const used = Math.min(1, gpu.memory_used_mb / Math.max(1, gpu.memory_total_mb))
  const gb = (mb: number) => (mb / 1024).toFixed(1)
  return (
    <div className="text-sm">
      <p>{gpu.name}</p>
      <div
        role="meter"
        aria-label="GPU memory in use"
        aria-valuemin={0}
        aria-valuemax={gpu.memory_total_mb}
        aria-valuenow={gpu.memory_used_mb}
        className="mt-2 h-2 overflow-hidden rounded-full bg-accent-track"
      >
        <div
          className={`h-full rounded-full ${used > 0.9 ? 'bg-warning' : 'bg-accent'}`}
          style={{ width: `${used * 100}%` }}
        />
      </div>
      <p className="mt-1 text-muted">
        {gb(gpu.memory_used_mb)} of {gb(gpu.memory_total_mb)} GB in use · {gb(gpu.memory_free_mb)} GB
        free
      </p>
    </div>
  )
}

function ModelTest({ ready, model }: { ready: boolean; model: string }) {
  const [reply, setReply] = useState('')
  const queryClient = useQueryClient()
  const test = useMutation({
    mutationFn: () => {
      setReply('')
      return testModel((text) => setReply((r) => r + text))
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['models'] }),
  })
  const result = test.data

  return (
    <Card>
      <CardTitle>Model test</CardTitle>
      <p className="mb-3 text-sm text-muted">
        Asks {model} for one sentence and measures its speed. This loads the model, which uses GPU
        memory for a few minutes.
      </p>
      <button className="btn" disabled={!ready || test.isPending} onClick={() => test.mutate()}>
        {test.isPending ? 'Running…' : 'Run test'}
      </button>
      {!ready && <p className="mt-2 text-sm text-muted">Needs Ollama running with this model.</p>}
      <div aria-live="polite">
        {reply && <p className="mt-3 rounded-md border border-line bg-page p-3 text-sm">{reply}</p>}
      </div>
      {test.error && (
        <div className="mt-3">
          <ErrorNotice error={test.error} />
        </div>
      )}
      {result && (
        <dl className="mt-3 grid grid-cols-2 gap-y-1 text-sm">
          <dt className="text-muted">First word after</dt>
          <dd>
            {result.first_token_ms === null ? '–' : `${(result.first_token_ms / 1000).toFixed(1)} s`}
          </dd>
          <dt className="text-muted">Speed</dt>
          <dd>{result.tokens_per_second ? `${result.tokens_per_second} tokens/s` : '–'}</dd>
          <dt className="text-muted">Total time</dt>
          <dd>{(result.total_ms / 1000).toFixed(1)} s</dd>
          <dt className="text-muted">Ran on</dt>
          <dd>{result.processor ?? '–'}</dd>
        </dl>
      )}
    </Card>
  )
}
