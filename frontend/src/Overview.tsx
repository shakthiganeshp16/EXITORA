import { useLoad, api } from './api'
import { Exposure, Bars } from './Charts'
import {
  Panel,
  Action,
  Pending,
  Kpis,
  Stats,
  Table,
  fmt,
  cash,
  date,
  href,
  Risk,
  risk,
  type Context,
} from './ui'
import { PieChart, Pie, ResponsiveContainer, Tooltip } from 'recharts'
export default function Overview({ meta, items }: Context) {
  const id = meta.dataset_id
  const result = useLoad(id, (s) => api.portfolio(id, s))
  if (!result.data) return <Pending {...result} />
  const { inventory: m, optimization: o, forecast: f } = result.data
  const t = o.totals?.base,
    c = m.currency
  const best = o.listings
    .filter((l) => l.recommended_date)
    .sort((a, b) => Number(b.base_net_gain) - Number(a.base_net_gain))
    .slice(0, 6)
  const colors = ['#dc2626', '#d97706', '#6366f1', '#059669']
  const groups = ['Stranded', 'Pending', 'Review', 'No open signal'].map((name, i) => ({
    name,
    value: items.filter((x) => risk(x) === name).length,
    fill: colors[i],
  }))
  return (
    <>
      {best.length > 0 && (
        <section className="panel insight between">
          <div className="stack gap-1">
            <span className="eyebrow">Largest modeled gain · {best[0].sku}</span>
            <h2>
              {best[0].name} · Exit {date(best[0].recommended_date)}
            </h2>
            <p>{best[0].explanation}</p>
          </div>
          <Action to={href('optimizer', id, best[0].sku)}>Review exit</Action>
        </section>
      )}
      <Kpis
        rows={[
          ['Total SKUs', fmt(m.unique_skus), m.active + ' active · ' + m.closed + ' closed'],
          [
            'Return exposure',
            fmt(f.scenarios.base.total_receipts?.expected),
            f.pending + ' pending · expected arrivals incl. tail',
          ],
          [
            'Inventory at risk',
            cash(m.stranded_acquisition_value, c),
            fmt(m.stranded) + ' stranded units · acquisition value',
          ],
          ['Estimated net recovery', cash(t?.recommended_net, c), o.optimized + ' modeled SKUs · ' + c],
        ]}
      />
      <div className="split">
        <Panel title="Portfolio return exposure">
          <p>Cumulative units · Base forecast · 90 days</p>
          <Exposure forecast={f} />
          <small>Arrivals include pending requests. The two curves overlap and must not be added.</small>
        </Panel>
        <Panel title="Financial recovery comparison">
          <p>Net recovery · {c} · Base</p>
          {t ? (
            <>
              <Bars
                rows={[
                  ['Now', t.immediate_net],
                  ['Optimal', t.recommended_net],
                  ['Delayed', t.delayed_net],
                ]}
                currency={c}
              />
              <small>Gain over immediate exit · {cash(t.net_gain, c)}</small>
            </>
          ) : (
            <p>No eligible recommendations.</p>
          )}
        </Panel>
      </div>
      <div className="split">
        <Panel
          title="Recommended exit opportunities"
          aside={<a href={href('inventory', id)}>All inventory →</a>}
        >
          <Table heads={['Product', 'Signal', 'Exit date', 'Net gain']}>
            {best.map((l) => (
              <tr key={l.sku}>
                <td>
                  <a href={href('optimizer', id, l.sku)}>{l.name}</a>
                  <br />
                  <small>{l.sku}</small>
                </td>
                <td>
                  <Risk item={items.find((i) => i.product.sku === l.sku)!} />
                </td>
                <td>{date(l.recommended_date)}</td>
                <td>{cash(l.base_net_gain, c)}</td>
              </tr>
            ))}
          </Table>
          <small>
            Ordered by base net gain over immediate closure.{' '}
            {Object.keys(o.listings.filter((l) => !l.recommended_date)).length} excluded. Exposure is not
            realized loss.
          </small>
        </Panel>
        <Panel title="Inventory risk distribution">
          <ResponsiveContainer width="100%" height={154} minWidth={1}>
            <PieChart>
              <Pie
                data={groups}
                dataKey="value"
                innerRadius={51}
                outerRadius={73}
                isAnimationActive={false}
              />
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
          <Stats
            rows={groups.map((g) => [
              g.name,
              <span>
                <span style={{ color: g.fill }}>●</span> {g.value} SKUs
              </span>,
            ])}
          />
          <small>First matching signal per SKU. Review indicates a data limitation.</small>
        </Panel>
      </div>
    </>
  )
}
