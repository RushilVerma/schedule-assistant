import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Card, ErrorNotice, Warnings } from '../../components/ui'
import { api } from '../../services/api'
import { useImportDraft } from '../../stores/importDraft'
import type { ActivityDraft } from '../../types/api'
import { ScheduleEditor } from './ScheduleEditor'

export function ImportTab({ onSaved }: { onSaved: () => void }) {
  const { draft, load, update, clear } = useImportDraft()
  const queryClient = useQueryClient()
  const [dragging, setDragging] = useState(false)

  const upload = useMutation({ mutationFn: api.importFile, onSuccess: load })

  const approve = useMutation({
    mutationFn: (activities: ActivityDraft[]) =>
      api.confirmImport(draft!.documentId, draft!.name.trim(), activities),
    onSuccess: async () => {
      clear()
      await queryClient.invalidateQueries()
      onSaved()
    },
  })

  const discard = useMutation({
    mutationFn: () => api.discardImport(draft!.documentId),
    // Clear the screen even if the server already forgot this import.
    onSettled: () => {
      clear()
      upload.reset()
      approve.reset()
    },
  })

  if (!draft) {
    return (
      <div className="space-y-4">
        <label
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragging(false)
            const file = e.dataTransfer.files[0]
            if (file && !upload.isPending) upload.mutate(file)
          }}
          className={`flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed p-10 text-center focus-within:border-accent ${dragging ? 'border-accent bg-accent/10' : 'border-line-strong bg-surface'}`}
        >
          <span className="text-lg font-medium">
            {upload.isPending ? 'Reading your file…' : 'Drop a schedule here, or click to choose'}
          </span>
          <span className="text-sm text-muted">PDF, Excel (.xlsx) or CSV, up to 5 MB</span>
          <input
            type="file"
            accept=".pdf,.xlsx,.csv"
            className="sr-only"
            disabled={upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) upload.mutate(file)
              e.target.value = ''
            }}
          />
        </label>
        {upload.error && <ErrorNotice error={upload.error} />}
        <Card className="text-sm text-muted">
          <p className="mb-2 text-ink">Layouts that work</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>A table with columns such as Activity, Start, End (Category, Priority, Days optional)</li>
            <li>A weekly grid: a Time column and one column per weekday</li>
            <li>In a PDF, plain lines such as “07:00 Wake up” or “Gym 07:15 - 08:30”</li>
          </ul>
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <Card>
        <p className="font-medium">Preview of {draft.filename}</p>
        <p className="text-sm text-muted">
          Nothing is saved until you approve. Categories, priority and flexibility are guessed from
          names when the file does not give them, so check them.
        </p>
      </Card>
      <Warnings messages={draft.fileNotes} />
      <ScheduleEditor
        name={draft.name}
        rows={draft.rows}
        onNameChange={(name) => update({ name })}
        onRowsChange={(rows) => update({ rows })}
        onSubmit={(activities) => approve.mutate(activities)}
        submitLabel="Approve and save"
        submitting={approve.isPending}
        submitError={approve.error}
        secondaryAction={
          <button type="button" className="btn" onClick={() => discard.mutate()}>
            Discard
          </button>
        }
      />
    </div>
  )
}
