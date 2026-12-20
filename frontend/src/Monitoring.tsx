import { useState } from 'react'
import { BellOff } from 'lucide-react'
import { Panel, Kpis, Table, Choice, PageRows, Risk, href, fmt, words, risk, type Context } from './ui'
export default function Monitoring({ items, meta }: Context) {
  const [signal, set] = useState('All signals')
  const groups = ['Stranded', 'Pending', 'Review']
  const rows = items
    .filter((i) => groups.includes(risk(i)) && (signal === 'All signals' || risk(i) === signal))
    .sort((a, b) => groups.indexOf(risk(a)) - groups.indexOf(risk(b)))
  return (
    <>
      <div className="panel between">
        <div className="row">
          <BellOff color="#64748b" />
          <h2>Continuous monitoring is off</h2>
        </div>
        <span className="badge">Snapshot only</span>
        <p>
          Scheduled checks, notifications and alert history are unavailable. Signals reflect the selected
          dataset’s reference date.
        </p>
      </div>
      <Kpis
        rows={groups.map((g) => [g, items.filter((i) => risk(i) === g).length, 'SKUs · primary signal'])}
      />
      <Panel
        title="Inventory signals"
        aside={
          <Choice
            label="Filter signals"
            options={['All signals', ...groups]}
            value={signal}
            onChange={set}
          />
        }
      >
        <p>
          Each product appears once, prioritized by stranded stock, then pending returns, then data
          limitations.
        </p>
        <PageRows rows={rows} key={signal}>
          {(page) => (
            <Table heads={['Product', 'Signal', 'Stranded', 'Pending', 'Data limitations', 'Inspect']}>
              {page.map((i) => (
                <tr key={i.product.sku}>
                  <td>
                    <a href={href('inventory', meta.dataset_id, i.product.sku)}>{i.product.name}</a>
                    <br />
                    <small>{i.product.sku}</small>
                  </td>
                  <td>
                    <Risk item={i} />
                  </td>
                  <td>{fmt(i.metrics.stranded)}</td>
                  <td>{fmt(i.metrics.awaiting_receipt)}</td>
                  <td>{Object.keys(i.metrics.indicators).map(words).join(', ') || '—'}</td>
                  <td>
                    <a href={href('returns', meta.dataset_id, i.product.sku)}>Analyze →</a>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </PageRows>
      </Panel>
    </>
  )
}
