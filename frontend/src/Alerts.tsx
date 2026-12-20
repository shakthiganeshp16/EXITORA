import { useState, useRef, useEffect } from 'react'
import { RefreshCw, Activity } from 'lucide-react'
import { publicDemo } from './auth'
import { api, useLoad } from './api'
import { Pending, Notice, Button, Panel, Table, PageRows, fmt, date, cash, href } from './ui'
import type { MonitorHistory, Change, Signal } from './types'

const names: Record<Change, string> = {
  risk: 'Signal',
  stranded: 'Stranded units',
  pending: 'Pending units',
  arrivals: 'Estimated arrivals',
  holding: 'Holding cost',
  storage: 'Unit storage rate',
  period: 'Storage period',
  exit: 'Exit date',
  status: 'Decision',
  initial: 'First observation',
}
function display(row: Signal, key: Change) {
  if (key === 'initial') return row.risk
  if (key === 'holding' || key === 'storage')
    return cash(row[key], row.currency, key === 'storage' ? 6 : 2)
  if (key === 'exit') return date(row.exit)
  if (key === 'arrivals') return fmt(row.arrivals)
  return row[key] ?? '—'
}
const stamp = (iso: string) => new Date(iso).toLocaleString()
export default function Alerts({ id }: { id: string }) {
  const saved = useLoad(id, (s) => api.monitor(id, s))
  const [fresh, update] = useState<MonitorHistory>()
  const [busy, set] = useState(false)
  const [error, fail] = useState('')
  const [index, choose] = useState(0)
  const job = useRef<AbortController | null>(null)
  useEffect(() => () => job.current?.abort(), [])
  async function refresh() {
    if (job.current) return
    const t = (job.current = new AbortController())
    set(true)
    fail('')
    try {
      const data = await api.monitor(id, t.signal, true)
      if (!t.signal.aborted) {
        update(data)
        choose(0)
      }
    } catch (e) {
      if (!t.signal.aborted) fail((e as Error).message)
    } finally {
      job.current = null
      if (!t.signal.aborted) set(false)
    }
  }
  const data = fresh || saved.data
  if (!data) return <Pending {...saved} />
  const r = data.reports[index]
  return (
    <>
      <section className="panel insight stack">
        <div className="between">
          <div className="row">
            <span className="icon">
              <Activity />
            </span>
            <h2>Risk monitor</h2>
            <span className="badge">
              {publicDemo ? 'Synthetic report' : data.scheduled ? 'Daily schedule configured' : 'Manual refresh'}
            </span>
          </div>
          {!publicDemo && <Button onClick={refresh} disabled={busy}>
            <RefreshCw />
            {busy ? 'Recalculating…' : 'Refresh risk'}
          </Button>}
        </div>
        <p>
          {publicDemo
            ? 'This read-only baseline shows risks calculated from the synthetic inventory.'
            : 'Compare 90-day forecasts and exit decisions with the closest earlier compatible import. Upload a new dated snapshot to reflect new activity.'}
        </p>
        {data.refreshed && (
          <small role="status">
            Checked {stamp(data.refreshed)} · {data.reports.length} distinct reports
          </small>
        )}
        {error && (
          <div role="alert">
            <Notice>{error}</Notice>
          </div>
        )}
      </section>
      {!r ? (
        <Panel title="Alert history">
          <p>No checks recorded. Refresh to establish a baseline.</p>
        </Panel>
      ) : (
        <>
          <Panel
            title="Alert history"
            aside={
              data.reports.length > 1 && (
                <label>
                  Report
                  <select value={index} onChange={(e) => choose(Number(e.target.value))}>
                    {data.reports.map((report, i) => (
                      <option key={i} value={i}>
                        {stamp(report.created)}
                      </option>
                    ))}
                  </select>
                </label>
              )
            }
          >
            <p>
              {r.alerts.length} affected SKUs · Recorded {stamp(r.created)} ·{' '}
              {r.baseline
                ? 'Compared with ' + r.baseline + ' (' + date(r.baseline_date) + ')'
                : 'Initial observations · No earlier compatible dataset'}
            </p>
            {r.alerts.length ? (
              <PageRows key={r.created} rows={r.alerts}>
                {(rows) => (
                  <Table heads={['SKU', 'Changes', 'Signal', 'Analysis']}>
                    {rows.map((a) => (
                      <tr key={a.sku}>
                        <td>{a.sku}</td>
                        <td>
                          {a.changes.map((k) => (
                            <div key={k}>
                              {names[k]} · {a.before && <>{display(a.before, k)} → </>}
                              {display(a.current, k)}
                            </div>
                          ))}
                        </td>
                        <td>
                          <span className="badge" data-risk={a.current.risk}>
                            {a.current.risk}
                          </span>
                        </td>
                        <td>
                          <a href={href('optimizer', id, a.sku)}>Review exit →</a>
                        </td>
                      </tr>
                    ))}
                  </Table>
                )}
              </PageRows>
            ) : (
              <p>No new conditions to flag.</p>
            )}
          </Panel>
          <details className="panel">
            <summary>Recalculated decisions · {r.signals.length} SKUs</summary>
            <PageRows key={r.created} rows={r.signals}>
              {(rows) => (
                <Table
                  heads={[
                    'SKU',
                    'Signal',
                    'Pending',
                    'Expected arrivals',
                    'Holding',
                    'Recommended exit',
                  ]}
                >
                  {rows.map((s) => (
                    <tr key={s.sku}>
                      <td>
                        <a href={href('returns', id, s.sku)}>{s.sku}</a>
                      </td>
                      <td>{s.risk}</td>
                      <td>{fmt(s.pending)}</td>
                      <td>{fmt(s.arrivals)}</td>
                      <td>{cash(s.holding, s.currency)}</td>
                      <td>{date(s.exit)}</td>
                    </tr>
                  ))}
                </Table>
              )}
            </PageRows>
            <small>
              Estimated arrivals include pending units. Holding applies through the recommended date. A
              dash means unavailable.
            </small>
          </details>
        </>
      )}
    </>
  )
}
