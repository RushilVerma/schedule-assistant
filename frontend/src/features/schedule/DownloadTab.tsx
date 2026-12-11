import { useQuery } from '@tanstack/react-query'
import { Card, CardTitle, ErrorNotice, Loading } from '../../components/ui'
import { api } from '../../services/api'

export function DownloadTab() {
  const info = useQuery({ queryKey: ['export'], queryFn: api.exportInfo })

  return (
    <div className="grid items-start gap-4 md:grid-cols-2">
      <Card>
        <CardTitle>Everything, as Excel</CardTitle>
        <ul className="mb-4 space-y-1 text-sm">
          <li>
            <strong>Schedule</strong>: your full schedule
          </li>
          <li>
            <strong>Today</strong>: what is done, skipped and still to come
          </li>
          <li>
            <strong>History</strong>: everything you have recorded
          </li>
          <li>
            <strong>Chat</strong>: your messages and the replies
          </li>
        </ul>
        <a href="/api/v1/export/excel" download className="btn btn-primary">
          Download Excel
        </a>
      </Card>

      <Card>
        <CardTitle>The file you imported</CardTitle>
        {info.error ? (
          <ErrorNotice error={info.error} />
        ) : !info.data ? (
          <Loading />
        ) : info.data.original_file ? (
          <>
            <p className="mb-4 text-sm break-words">
              {info.data.original_file}, exactly as you uploaded it.
            </p>
            <a href="/api/v1/export/original" download className="btn">
              Download original
            </a>
          </>
        ) : (
          <p className="text-sm text-muted">You have not imported a file yet.</p>
        )}
      </Card>
    </div>
  )
}
