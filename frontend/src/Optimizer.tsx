import { useState } from 'react'
import { api, useLoad } from './api'
import { Recovery } from './Charts'
import type { Breakdown, Level } from './types'
import {
  Bands,
  Panel,
  Pending,
  Action,
  Kpis,
  Stats,
  Table,
  Notice,
  href,
  cash,
  fmt,
  date,
  type Context,
} from './ui'
export function Costs({ row: r, currency: c }: { row: Breakdown; currency: string }) {
  const money = (n: string | null) => cash(n, c)
  return (
    <Panel
      title="Cost & recovery breakdown"
      aside={
        <small>
          {date(r.exit_date)} · {c}
        </small>
      }
    >
      <div className="columns">
        <Stats
          rows={[
            ['Resale', money(r.resale_recovery)],
            ['Liquidation', money(r.liquidation_recovery)],
            ['Holding incl. storage', money(r.holding_cost)],
            ['Processing', money(r.processing_cost)],
            ['Closure', money(r.closure_cost)],
            ['Removal', money(r.removal_cost)],
            ['Disposal', money(r.disposal_cost)],
          ]}
        />
        <Stats
          rows={[
            ['Cash cost', money(r.cash_cost)],
            ['Net recovery', money(r.net_recovery)],
            ['Pending arrivals after exit', fmt(r.pending_after)],
            ['New arrivals after exit', fmt(r.new_after)],
            ['Potential late exposure', money(r.late_acquisition_exposure)],
            ['Already stranded exposure', money(r.existing_acquisition_exposure)],
          ]}
        />
      </div>
      <small>
        Acquisition exposure is separate from cash costs. A dash indicates an unavailable or excluded
        rate.
      </small>
    </Panel>
  )
}
export function Strategies({ rows, currency: c }: { rows: [string, Breakdown][]; currency: string }) {
  return (
    <Panel title="Strategy comparison">
      <Table
        heads={[
          'Strategy',
          'Exit date',
          'Holding',
          'Processing',
          'Late units',
          'Cash cost',
          'Net recovery',
        ]}
      >
        {rows.map(([name, r]) => (
          <tr key={name}>
            <td>{name}</td>
            <td>{date(r.exit_date)}</td>
            <td>{cash(r.holding_cost, c)}</td>
            <td>{cash(r.processing_cost, c)}</td>
            <td>{fmt(r.late_units)}</td>
            <td>{cash(r.cash_cost, c)}</td>
            <td className="font-semibold">{cash(r.net_recovery, c)}</td>
          </tr>
        ))}
      </Table>
    </Panel>
  )
}
export default function Optimizer({ path, item, meta }: Context) {
  const [level, set] = useState<Level>('base')
  const result = useLoad(path, (s) => Promise.all([api.decision(path, s), api.curve(path, s)]))
  if (!result.data) return <Pending {...result} />
  const [d, curve] = result.data
  const c = d.currency,
    v = d.comparisons?.[level],
    r = v?.recommended || d.closed_exposure?.[level]
  return (
    <>
      <div className="panel insight between">
        <div>
          <span className="eyebrow">Base recommendation</span>
          <h2 className="my-2">
            {d.recommended_date
              ? 'Close listing on ' + date(d.recommended_date)
              : 'No new exit recommendation'}
          </h2>
          <p>{d.explanation}</p>
        </div>
        {v && <Action to={href('simulator', meta.dataset_id, d.sku)}>Test assumptions</Action>}
      </div>
      {v && (
        <div className="split">
          <Panel title="Financial recovery vs. exit date">
            <small>Base scenario · {c} · 91 candidate dates</small>
            <Recovery curve={curve} currency={c} mark={d.recommended_date} />
          </Panel>
          <Panel title="Recovery assumptions">
            <Stats
              rows={[
                ['Resale / arrival', cash(d.resale_per_unit, c, 6)],
                ['Condition mix', d.resale_source || '—'],
                ['Liquidation / unit', cash(item.costs?.liquidation, c, 6)],
                ['Storage / unit / ' + item.costs?.storage_period, cash(item.costs?.storage, c, 6)],
              ]}
            />
            <small>{d.policy.join(' ')}</small>
          </Panel>
        </div>
      )}
      {r && (
        <>
          <div className="between">
            <h2>Return scenario</h2>
            <Bands level={level} set={set} />
          </div>
          <Kpis
            rows={[
              ['Net recovery', cash(r.net_recovery, c)],
              ['Holding', cash(r.holding_cost, c)],
              ['Late arrivals', fmt(r.late_units), 'Estimated units'],
              ['Gain vs. immediate', cash(v?.gain_vs_immediate, c)],
            ]}
          />
          {v && (
            <>
              <p>
                Scenario optimum · {date(v.scenario_best_date)}. Comparisons keep the base recommendation
                fixed.
              </p>
              <Strategies
                currency={c}
                rows={[
                  ['Immediate', v.immediate],
                  ['Recommended', v.recommended],
                  ['Delayed', v.delayed],
                ]}
              />
            </>
          )}
          <Costs row={r} currency={c} />
        </>
      )}
      {d.warnings.length > 0 && <Notice>{d.warnings.join(' ')}</Notice>}
    </>
  )
}
