import { useState } from 'react'
import { api, useLoad } from './api'
import { Timeline } from './Charts'
import { levels, type Level } from './types'
import {
  Pending,
  Action,
  Panel,
  Bands,
  Kpis,
  Table,
  Stats,
  Notice,
  fmt,
  date,
  href,
  words,
  type Context,
} from './ui'
export default function Returns({ meta, item, path }: Context) {
  const [level, set] = useState<Level>('base')
  const result = useLoad(path, (s) => api.forecast(path, s))
  if (!result.data) return <Pending {...result} />
  const f = result.data,
    sku = item.product.sku,
    e = f.evidence[sku],
    v = f.scenarios[level]
  return (
    <>
      <Kpis
        rows={[
          ['Observed requests', fmt(f.observed_requested), fmt(item.metrics.units_sold) + ' sold'],
          ['Pending requests', fmt(f.pending), 'Awaiting receipt'],
          ['Additional requests', fmt(v.requests?.expected), level + ' · estimated units'],
          ['Physical arrivals', fmt(v.total_receipts?.expected), 'Includes pending and forecast tail'],
        ]}
      />
      <div className="split">
        <Panel title="Return exposure" aside={<Bands level={level} set={set} />}>
          <p>Cumulative forecast · units by day</p>
          {v.total_receipts && v.requests ? (
            <Timeline
              rows={f.dates.map((day, i) => ({
                day,
                Arrivals: v.total_receipts?.cumulative[i],
                Requests: v.requests?.cumulative[i],
              }))}
              series={[
                ['Arrivals', '#059669'],
                ['Requests', '#6366f1'],
              ]}
            />
          ) : (
            <Notice>
              Insufficient evidence to estimate both curves. Missing values are unavailable.
            </Notice>
          )}
          <small>
            Requests exclude those already filed. Physical arrivals include pending units.{' '}
            {fmt(v.total_receipts?.tail)} estimated arrivals after day 90.
          </small>
        </Panel>
        <Panel title="Historical evidence">
          <Stats
            rows={[
              ['Forecast status', words(f.status)],
              ['Request evidence', e ? e.requests.source + ' · ' + e.requests.quality : '—'],
              ['Receipt evidence', e ? e.receipts.source + ' · ' + e.receipts.quality : '—'],
              ['Prior receipt events in pool', fmt(e?.receipts.events)],
              ['Received, unresolved', fmt(item.metrics.awaiting_resolution)],
            ]}
          />
          <Action to={href('optimizer', meta.dataset_id, sku)}>Optimize exit</Action>
        </Panel>
      </div>
      <Panel title="Sales cohort analysis">
        <Table heads={['Cohort', 'Deadline', 'Requested', 'Eligible', 'Low', 'Base', 'High']}>
          {f.cohorts.map((c) => (
            <tr key={c.cohort_id}>
              <td>{c.cohort_id}</td>
              <td>{date(c.deadline)}</td>
              <td>{c.observed_requested}</td>
              <td>{c.eligible}</td>
              {levels.map((l) => (
                <td key={l}>{fmt(c.requests[l]?.expected)}</td>
              ))}
            </tr>
          ))}
        </Table>
        <small>
          {f.cohorts.length
            ? 'Scenario columns show expected additional requests.'
            : 'No sales cohorts available.'}
        </small>
      </Panel>
      <Panel title="Forecast assumptions & limitations">
        <p>
          {f.method} · {f.assumptions.join(' ')}
        </p>
      </Panel>
    </>
  )
}
