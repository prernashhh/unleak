import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUpRight, Inbox, ScanLine, ShieldCheck, Timer } from 'lucide-react'
import { useState, type CSSProperties } from 'react'
import { Link } from 'react-router-dom'

import { useActivity, useOverview } from '@/api/overview'
import { ConsoleDenied, requestOptions } from '@/api/requests'
import { EmptyState, ErrorState, LoadingState } from '@/components/EmptyState'
import { DetectionCategories, InspectionTime, Outcome } from '@/components/Inspection'
import { Button } from '@/components/ui/button'
import { providerActivity, requestName } from '@/lib/labels'
import { RefreshButton } from '@/components/ui/refresh-button'

function Metrics({ data }: { data: NonNullable<ReturnType<typeof useOverview>['data']> }) {
  const { total, average, failed, allow, redact, block } = data
  const metrics = [
    { label: 'Gateway requests', icon: ScanLine, value: total.toLocaleString() },
    { label: 'Interventions', icon: ShieldCheck, value: (block + redact).toLocaleString() },
    { label: 'Average latency', icon: Timer, value: average === null ? 'No data' :
      average.toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ms' },
  ]
  return (
    <div className="border-y border-line">
      <dl className="divide-y divide-line py-3 sm:grid sm:grid-cols-3 sm:divide-x sm:divide-y-0 sm:py-7">
        {metrics.map(({ label, icon: Icon, value }) => (
          <div key={label} className="flex flex-wrap items-center justify-between gap-2 py-3 sm:block sm:px-5 sm:py-0 sm:first:pl-0 sm:last:pr-0 lg:px-9 xl:px-4">
            <dt className="flex items-center gap-2 text-sm font-medium text-muted">
              <Icon aria-hidden className="size-4" />{label}
            </dt>
            <dd className="font-display text-2xl font-bold tracking-tight tabular-nums sm:mt-1">
              {value}
            </dd>
          </div>
        ))}
      </dl>
      <dl className="grid grid-cols-2 gap-3 border-t border-line py-5 sm:flex sm:flex-wrap sm:gap-x-8">
        {([['Allowed', allow], ['Redacted', redact], ['Blocked', block], ['Failed', failed]] as const).map(([state, count]) => (
          <div key={state} className="flex flex-wrap items-center gap-2">
            <dt className="text-sm text-muted">{state}</dt>
            <dd className="font-semibold tabular-nums">{count?.toLocaleString() ?? 'Unavailable'}</dd>
          </div>
        ))}
      </dl>
      <p className="pb-4 text-xs text-muted">
        {data.completed !== null && <span className="block">
          Completed (allowed or redacted) · {data.completed.toLocaleString()} · Incomplete · {data.incomplete.toLocaleString()}
        </span>}
        {data.groqReplies !== null && data.groqReplies > 0 && <span className="block font-semibold">
          Groq replies received · {data.groqReplies.toLocaleString()}
        </span>}
        {failed === null ? 'Full breakdown unavailable. Refresh to retry.' : 'Includes failed gateway requests. Excludes Playground and incomplete runs.'}
      </p>
    </div>
  )
}

function ActivityRow({ id, index }: { id: string; index: number }) {
  const detail = useQuery(requestOptions(id))
  if (detail.isError) return (
    <li className="flex flex-wrap items-center justify-between gap-2 p-5 text-sm">
      Inspection details unavailable
      <Button size="sm" onClick={() => void detail.refetch()}>Retry</Button>
    </li>
  )
  if (detail.isPending) return <li className="p-5 text-sm text-muted">Loading inspection…</li>
  const row = detail.data
  return (
    <li className="item-enter" style={{ '--i': index } as CSSProperties}>
      <Link to={`/requests/${id}`} state={{ fromOverview: true }}
        className="group grid grid-cols-[1fr_auto] items-center gap-3 rounded-xl px-4 py-4 text-sm transition-colors hover:bg-subtle focus-visible:-outline-offset-4 md:grid-cols-[13rem_7rem_1fr_auto_auto]">
        <span>
          <span className="block font-semibold">{requestName(row.request_number)}</span>
          <span className="block font-medium"><InspectionTime date={row.created_at} /></span>
          <span className="text-xs text-muted">{providerActivity(row)}{!row.incomplete && ` · HTTP ${row.status_code}`}</span>
        </span>
        <span className="justify-self-end md:justify-self-start"><Outcome inspection={row} /></span>
        <DetectionCategories inspection={row} />
        <span className="justify-self-end tabular-nums">{!row.incomplete && row.latency_ms.toLocaleString() + ' ms'}</span>
        <ArrowUpRight aria-hidden className="hidden size-4 transition-transform group-hover:-translate-y-0.5 md:block" />
      </Link>
    </li>
  )
}

export function OverviewDashboard() {
  const cache = useQueryClient()
  const [days, setDays] = useState(0)
  const overview = useOverview()
  const activity = useActivity(days)
  const refresh = () => {
    void cache.invalidateQueries({ queryKey: ['request-detail'] })
    void overview.refetch()
    void activity.refetch()
  }
  const busy = overview.isFetching || activity.isFetching
  // One layout for every state, so the refresh control keeps its spin state.
  const bothFailed = overview.isError && activity.isError
  return (
    <div className="grid items-start gap-9 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <section aria-labelledby="overview-title" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="overview-title" className="text-xl font-bold">Gateway traffic <span className="ml-2 text-sm font-normal tracking-normal text-muted">All time</span></h2>
          <RefreshButton variant="ghost" onClick={refresh} busy={busy} aria-label="Refresh gateway overview and recent activity">
            Refresh
          </RefreshButton>
        </div>
        {overview.isError ? <ErrorState onRetry={refresh} denied={overview.error instanceof ConsoleDenied} />
          : overview.isPending ? <LoadingState label="Loading gateway totals…" />
          : <Metrics data={overview.data} />}
      </section>
      {!bothFailed && <section className="space-y-4" aria-labelledby="activity-title">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="activity-title" className="text-xl font-bold">Recent gateway requests</h2>
          <select aria-label="Recent activity date range" className="min-h-11 cursor-pointer rounded-full border border-control bg-surface px-4 text-sm font-semibold"
            value={days} onChange={event => setDays(Number(event.target.value))}>
            <option value="0">All time</option>
            <option value="1">Last 24 hours</option>
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
          </select>
        </div>
        {activity.isError ? <ErrorState onRetry={() => void activity.refetch()} denied={activity.error instanceof ConsoleDenied} />
          : activity.isPending ? <LoadingState label="Loading gateway activity…" />
          : activity.data.length ? (
            <ul className="divide-y divide-line border-y border-line">
              {activity.data.map((row, index) => <ActivityRow key={row.request_id} id={row.request_id} index={index} />)}
            </ul>
          ) : (
            <EmptyState icon={Inbox} title={days ? 'No activity in this period' : 'No gateway requests yet'}
              description={days ? 'Choose a wider date range to see older inspections.' : 'Send a request using Quickstart.'}
              action={days ? <Button onClick={() => setDays(0)}>Show all time</Button> : undefined} />
          )}
      </section>}
    </div>
  )
}
