import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ErrorNotice, Loading } from '../../components/ui'
import { api } from '../../services/api'
import { blankRow, toRow } from '../../stores/importDraft'
import type { ActivityDraft, TemplateDetail } from '../../types/api'
import { ScheduleEditor } from './ScheduleEditor'

export function EditTab({ onSaved }: { onSaved: () => void }) {
  const active = useQuery({
    queryKey: ['activeSchedule'],
    queryFn: api.activeSchedule,
    // Always edit the latest saved version.
    gcTime: 0,
    refetchOnWindowFocus: false,
  })
  if (active.error) return <ErrorNotice error={active.error} />
  if (active.data === undefined) return <Loading />
  return <Editor key={active.data?.id ?? 'new'} schedule={active.data} onSaved={onSaved} />
}

function Editor({ schedule, onSaved }: { schedule: TemplateDetail | null; onSaved: () => void }) {
  const queryClient = useQueryClient()
  const [name, setName] = useState(schedule?.name ?? 'My schedule')
  const [rows, setRows] = useState(() =>
    schedule ? schedule.activities.map((a) => toRow(a)) : [blankRow()],
  )
  const save = useMutation({
    mutationFn: (activities: ActivityDraft[]) => api.saveSchedule(name.trim(), activities),
    onSuccess: async () => {
      onSaved()
      await queryClient.invalidateQueries()
    },
  })

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">
        {schedule
          ? 'Saving creates a new version. The current one is kept and you can switch back to it.'
          : 'Add your activities by hand, or use Import to read them from a file.'}
      </p>
      <ScheduleEditor
        name={name}
        rows={rows}
        onNameChange={setName}
        onRowsChange={setRows}
        onSubmit={(activities) => save.mutate(activities)}
        submitLabel={schedule ? 'Save as new version' : 'Save schedule'}
        submitting={save.isPending}
        submitError={save.error}
      />
    </div>
  )
}
