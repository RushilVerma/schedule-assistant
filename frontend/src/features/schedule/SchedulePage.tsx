import { useSearchParams } from 'react-router-dom'
import { PageHeader } from '../../components/ui'
import { DownloadTab } from './DownloadTab'
import { EditTab } from './EditTab'
import { ImportTab } from './ImportTab'
import { TimelineTab } from './TimelineTab'

const TABS = [
  { id: 'timeline', label: 'Timeline' },
  { id: 'edit', label: 'Edit' },
  { id: 'import', label: 'Import' },
  { id: 'download', label: 'Download' },
]

export default function SchedulePage() {
  const [params, setParams] = useSearchParams()
  const requested = params.get('tab')
  const tab = TABS.some((t) => t.id === requested) ? requested! : 'timeline'
  const showTimeline = () => setParams({})

  return (
    <>
      <PageHeader title="Schedule">
        <div role="tablist" className="flex gap-1 rounded-lg border border-line bg-surface p-1">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setParams(t.id === 'timeline' ? {} : { tab: t.id })}
              className={`rounded-md px-3 py-1.5 text-sm ${tab === t.id ? 'bg-raised font-medium' : 'text-muted hover:text-ink'}`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </PageHeader>
      <div role="tabpanel">
        {tab === 'timeline' && <TimelineTab />}
        {tab === 'edit' && <EditTab onSaved={showTimeline} />}
        {tab === 'import' && <ImportTab onSaved={showTimeline} />}
        {tab === 'download' && <DownloadTab />}
      </div>
    </>
  )
}
