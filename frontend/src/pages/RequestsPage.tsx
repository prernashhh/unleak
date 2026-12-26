import { ChevronLeft, ChevronRight, Inbox, RefreshCw } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router-dom'

import { categoryLabels, ConsoleDenied, pageSize, useRequests, type Summary } from '@/api/requests'
import { EmptyState, ErrorState, LoadingState } from '@/components/EmptyState'
import { InspectionTime, Outcome } from '@/components/Inspection'
import { RequestPanel } from '@/components/RequestPanel'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const filters = [
  { key: 'decision', label: 'Decision', options: new Map(Object.entries({
    allow: 'Allow', redact: 'Redact', block: 'Block', error: 'Failed', incomplete: 'Incomplete',
  })) },
  { key: 'category', label: 'Category', options: categoryLabels },
  { key: 'source', label: 'Source', options: new Map([['gateway', 'Gateway'], ['playground', 'Playground']]) },
]

const control = 'block mt-1 h-11 w-full min-w-0 rounded-xl border border-line bg-white px-3 text-sm font-medium text-dark-ink'

function dateParam(value: string | null) {
  if (!value || !/^\d{4}-\d\d-\d\d$/.test(value) || !Number.isFinite(Date.parse(value))) return ''
  return value
}

function RequestTable({ rows, search }: { rows: Summary[]; search: string }) {
  return (
    <table className="w-full text-left text-sm" aria-label="Inspection history">
      <thead className="hidden border-b border-line text-xs text-muted md:table-header-group">
        <tr>{['Request', 'Received', 'Source', 'Decision', 'HTTP', 'Latency', ''].map(label =>
          <th key={label} scope="col" className="px-3 py-4 font-semibold">{label}</th>)}</tr>
      </thead>
      <tbody className="divide-y divide-line">
        {rows.map(row => (
          <tr key={row.request_id} className="group relative grid grid-cols-2 items-center gap-2 px-3 py-4 transition-colors hover:bg-chalk focus-within:bg-chalk md:table-row md:[&>td]:px-3 md:[&>td]:py-4">
            <td>
              <Link to={`/requests/${row.request_id}${search}`} state={{ fromList: true }}
                aria-label={`Inspect request ${row.request_id}`}
                className="font-mono text-sm font-semibold text-forest after:absolute after:inset-0 group-hover:underline">
                {row.request_id.slice(0, 8)}
              </Link>
            </td>
            <td className="text-muted max-md:text-right"><InspectionTime date={row.created_at} /></td>
            <td className="capitalize">{row.source}</td>
            <td className="max-md:text-right"><Outcome inspection={row} /></td>
            <td className="text-muted tabular-nums">
              {!row.incomplete && <><span className="md:hidden">HTTP </span>{row.status_code}</>}
            </td>
            <td className="tabular-nums max-md:text-right">{row.incomplete ? '—' : row.latency_ms.toLocaleString() + ' ms'}</td>
            <td className="hidden md:table-cell"><ChevronRight className="size-4 text-muted" aria-hidden /></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function RequestsPage() {
  const { requestId } = useParams()
  const [search, setSearch] = useSearchParams()
  const pageNumber = Number(search.get('page'))
  const page = Number.isInteger(pageNumber) && pageNumber > 0 && pageNumber <= 2147483647 ? pageNumber : 1
  const params = new URLSearchParams({ page: String(page) })
  const selected = new URLSearchParams()
  for (const { key, options } of filters) {
    const value = search.get(key)
    if (value && options.has(value)) {
      selected.set(key, value)
      params.set(key, value)
    }
  }
  const from = dateParam(search.get('from'))
  const to = dateParam(search.get('to'))
  if (from) {
    selected.set('from', from)
    params.set('start', new Date(from + 'T00:00:00').toISOString())
  }
  if (to) {
    selected.set('to', to)
    const end = new Date(to + 'T00:00:00')
    end.setDate(end.getDate() + 1)
    params.set('end', end.toISOString())
  }
  const filtered = selected.size > 0
  const valid = !from || !to || from <= to
  const query = useRequests(params, valid)
  const pages = Math.ceil((query.data?.total ?? 0) / pageSize)
  if (page > 1) selected.set('page', String(page))
  const suffix = selected.size ? '?' + selected.toString() : ''

  function change(key: string, value: string) {
    const next = new URLSearchParams(selected)
    next.delete('page')
    if (value) next.set(key, value)
    else next.delete(key)
    setSearch(next)
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-4xl font-bold">Requests</h1>
          <p className="mt-1 text-sm text-muted">Gateway and Playground inspections · Metadata only</p>
        </div>
        <Button variant="outline" aria-label="Refresh requests" disabled={query.isFetching || !valid}
          onClick={() => void query.refetch()} className="size-11 shrink-0 p-0">
          <RefreshCw className={cn('size-4', query.isFetching && 'animate-spin')} aria-hidden />
        </Button>
      </div>
      <div className="grid grid-cols-2 items-end gap-3 text-xs font-semibold text-muted sm:grid-cols-3 lg:grid-cols-[repeat(5,minmax(0,1fr))_auto]">
        {filters.map(({ key, label, options }) => (
          <label key={key} className="min-w-0">{label}
            <select className={control} value={selected.get(key) ?? ''} onChange={e => change(key, e.target.value)}>
              <option value="">All</option>
              {[...options].map(([value, text]) => <option key={value} value={value}>{text}</option>)}
            </select>
          </label>
        ))}
        <label className="min-w-0">From
          <input type="date" className={cn(control, 'px-1 sm:px-3')} value={from} onChange={e => change('from', e.target.value)} />
        </label>
        <label className="min-w-0">Through
          <input type="date" className={cn(control, 'px-1 sm:px-3')} value={to} onChange={e => change('to', e.target.value)} />
        </label>
        <Button variant="ghost" disabled={!filtered} onClick={() => setSearch({})}>Clear filters</Button>
      </div>
      {!valid ? <p role="alert">Choose an end date on or after the start date.</p>
        : query.isError ? <ErrorState denied={query.error instanceof ConsoleDenied} onRetry={() => void query.refetch()} />
        : query.isPending ? <LoadingState label="Loading inspections…" />
        : !query.data.items.length ? (
          <EmptyState icon={Inbox} title={page > 1 ? 'No more requests' : filtered ? 'No matching requests' : 'No requests yet'}
            description={filtered ? 'Try a wider date range or clear the filters.' : 'Inspections appear here as the gateway and Playground receive requests.'}
            action={page > 1 && <Button onClick={() => change('page', '')}>First page</Button>} />
        ) : (
          <div className="surface px-2 sm:px-4">
            <RequestTable rows={query.data.items} search={suffix} />
            <nav aria-label="Request pages" className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-2 py-4 text-sm">
              <span className="text-muted" aria-live="polite">{(page - 1) * pageSize + 1}–{(page - 1) * pageSize + query.data.items.length} of {query.data.total.toLocaleString()}</span>
              <div className="flex items-center gap-2">
                <Button variant="ghost" aria-label="Previous page" className="size-11 p-0" disabled={page === 1}
                  onClick={() => change('page', String(page - 1))}><ChevronLeft className="size-4" /></Button>
                <span>{page} / {pages}</span>
                <Button variant="ghost" aria-label="Next page" className="size-11 p-0" disabled={page >= pages}
                  onClick={() => change('page', String(page + 1))}><ChevronRight className="size-4" /></Button>
              </div>
            </nav>
          </div>
        )}
      {requestId && <RequestPanel id={requestId} search={suffix} />}
    </div>
  )
}
